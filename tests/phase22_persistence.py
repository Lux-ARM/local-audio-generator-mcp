"""Tests Phase 2.2 : persistance et récupération après redémarrage du serveur MCP.

Usage : python tests/phase22_persistence.py
Aucun fichier supprimé ; jobs de test identifiables ; arrêt propre (EOF STDIO).
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from phase21_integration import (  # noqa: E402
    JOBS, Client, gpu_used_mib, ram_available_mib, wav_info, wait_status,
)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

results = []


def meta_complete(record):
    required = ("job_id", "engine", "parameters", "created", "status", "output_path", "log_path")
    missing = [field for field in required if field not in record]
    return missing


def t1_completed_job():
    client = Client()
    try:
        job = client.call("generate_stable_audio",
                          {"prompt": "persistence test soft tone", "seconds": 8, "seed": 51})
        final = wait_status(client, job["job_id"], {"completed", "failed", "cancelled"}, timeout_s=240)
        size_before = Path(final["output_path"]).stat().st_size if Path(final["output_path"]).exists() else 0
    finally:
        client.close()  # arrêt propre : EOF sur stdin
    time.sleep(2)

    client = Client()  # redémarrage
    try:
        record = client.call("get_job", {"job_id": job["job_id"]})
        out = Path(record["output_path"])
        info = wav_info(out) if out.exists() else None
        ok = (record["status"] == "completed" and out.exists()
              and out.stat().st_size == size_before and info and info.get("valid"))
        return {
            "name": "T1 - persistance d'un job terminé", "verdict": "TEST RÉUSSI" if ok else "TEST ÉCHOUÉ",
            "details": {"job_id": job["job_id"], "status_avant": final["status"],
                        "status_apres_redemarrage": record["status"],
                        "wav_existe": out.exists(), "taille_avant": size_before,
                        "taille_apres": out.stat().st_size if out.exists() else 0,
                        "wav_valide": bool(info and info.get("valid")), "meta_manquants": meta_complete(record)},
        }
    finally:
        client.close()


def t2_failed_job():
    from audio_mcp.config import load
    from audio_mcp.jobs import JobManager

    manager = JobManager(load())
    record = manager.submit("test-failure", {"purpose": "persistance d'un échec contrôlé"},
                            lambda rec: ([sys.executable, "-c", "import sys; sys.exit(2)"],
                                         str(ROOT), dict(os.environ)))
    start = time.time()
    while time.time() - start < 60 and manager.get(record["job_id"])["status"] not in ("failed", "completed", "cancelled"):
        time.sleep(1)
    failed = manager.get(record["job_id"])

    client = Client()
    try:
        after = client.call("get_job", {"job_id": record["job_id"]})
        ok = after["status"] == "failed" and after.get("error") == failed.get("error")
        return {
            "name": "T2 - persistance d'un job échoué", "verdict": "TEST RÉUSSI" if ok else "TEST ÉCHOUÉ",
            "details": {"job_id": record["job_id"], "status_avant": failed["status"],
                        "status_apres": after["status"], "erreur_avant": failed.get("error"),
                        "erreur_apres": after.get("error"), "meta_manquants": meta_complete(after)},
        }
    finally:
        client.close()


def t3_interrupted_job():
    client = Client()
    job = client.call("generate_stable_audio",
                      {"prompt": "interrupted persistence test", "seconds": 8, "seed": 61})
    started = wait_status(client, job["job_id"], {"running"}, timeout_s=90)
    time.sleep(3)
    client.close()  # arrêt propre du serveur pendant l'exécution

    gpu_after_stop = gpu_used_mib()
    waited = 0
    while gpu_used_mib() and gpu_used_mib() > 500 and waited < 240:
        time.sleep(5)
        waited += 5
    gpu_idle = gpu_used_mib()

    client = Client()
    try:
        record = client.call("get_job", {"job_id": job["job_id"]})
        out = Path(record["output_path"])
        follow = client.call("generate_stable_audio", {"prompt": "after recovery", "seconds": 4, "seed": 62})
        follow_final = wait_status(client, follow["job_id"], {"completed", "failed", "cancelled"}, timeout_s=240)
        ok = record["status"] in ("failed", "interrupted") and record["status"] != "completed" \
            and follow_final["status"] == "completed"
        return {
            "name": "T3 - récupération d'un job interrompu", "verdict": "TEST RÉUSSI" if ok else "TEST ÉCHOUÉ",
            "details": {"job_id": job["job_id"], "status_au_moment_de_l_arret": started["status"],
                        "status_apres_redemarrage": record["status"], "erreur": record.get("error"),
                        "wav_existe_apres": out.exists(),
                        "wav_taille": out.stat().st_size if out.exists() else 0,
                        "gpu_apres_arret_mib": gpu_after_stop, "gpu_au_repos_apres_attente_mib": gpu_idle,
                        "attente_s": waited, "job_suivant": follow_final["status"],
                        "meta_manquants": meta_complete(record)},
        }
    finally:
        client.close()


def t5_file_coherence():
    jobs_dir = JOBS
    problems, warnings, checked = [], [], 0
    for path in sorted(jobs_dir.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            problems.append({"job": path.name, "problem": "JSON invalide"})
            continue
        checked += 1
        out = Path(record["output_path"]) if record.get("output_path") else None
        if record["status"] == "completed":
            if not out or not out.exists():
                problems.append({"job": record["job_id"], "problem": "completed sans WAV"})
            else:
                info = wav_info(out)
                if not info.get("valid"):
                    problems.append({"job": record["job_id"], "problem": "WAV invalide", "info": info})
        elif out and out.exists():
            # pas une réussite affichée : le statut fait foi, mais le fichier résiduel est signalé
            warnings.append({"job": record["job_id"], "status": record["status"],
                             "warning": "WAV résiduel présent pour un job non réussi (non référencé comme succès)"})
    return {
        "name": "T5 - cohérence des fichiers", "verdict": "TEST RÉUSSI" if not problems else "TEST ÉCHOUÉ",
        "details": {"jobs_vérifiés": checked, "problèmes": problems, "avertissements": warnings},
    }


def main():
    for test in (t1_completed_job, t2_failed_job, t3_interrupted_job, t5_file_coherence):
        print(f"### {test.__name__} (RAM {ram_available_mib()} MiB, VRAM {gpu_used_mib()} MiB)", flush=True)
        try:
            result = test()
        except Exception as exc:  # noqa: BLE001
            result = {"name": test.__name__, "verdict": "TEST ÉCHOUÉ",
                      "details": {"exception": f"{type(exc).__name__}: {exc}"}}
        results.append(result)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    print("PHASE22_JSON " + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
