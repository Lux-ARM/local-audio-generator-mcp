"""Tests d'intégration Phase 2.1 : file de jobs, annulation, verrou GPU inter-processus.

Usage : python tests/phase21_integration.py [--only t1,t2,t3,t4]
Chaque test démarre ses propres processus serveur (aucun serveur permanent).
Les sorties et journaux des jobs restent dans C:\\LOCAL_AI (rien n'est supprimé).

Résultats : TEST RÉUSSI / TEST ÉCHOUÉ / TEST NON EFFECTUÉ / TEST BLOQUÉ
"""
import argparse
import json
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

SERVER = ROOT / "scripts" / "run_server.py"

from audio_mcp.config import load  # noqa: E402

_CONFIG = load()
OUTPUTS = _CONFIG.storage_path("outputs_root")
JOBS = _CONFIG.storage_path("jobs_root")
LOGS = _CONFIG.storage_path("logs_root")

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def ram_available_mib():
    import ctypes

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    s = MEMORYSTATUSEX()
    s.dwLength = ctypes.sizeof(s)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
    return int(s.ullAvailPhys / 1024**2)


def gpu_used_mib():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True)
    try:
        return int(out.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return None


def wav_info(path: Path):
    """Lit l'en-tête RIFF d'un WAV (PCM ou float) sans dépendance."""
    data = path.read_bytes()[:200]
    if data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return {"valid": False, "error": "en-tête RIFF absent"}
    pos, info = 12, {"valid": True}
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack("<I", data[pos + 4:pos + 8])[0]
        if cid == b"fmt ":
            fmt, ch, sr = struct.unpack("<HHI", data[pos + 8:pos + 16])
            info.update(format_tag=fmt, channels=ch, sample_rate=sr)
        if cid == b"data":
            info["data_bytes"] = size
            if info.get("sample_rate") and info.get("channels"):
                bytes_per = 4 if info.get("format_tag") == 3 else 2
                info["duration_s"] = round(size / (info["sample_rate"] * info["channels"] * bytes_per), 2)
            return info
        pos += 8 + size
    return {"valid": False, "error": "chunk data absent"}


class Client:
    """Session MCP STDIO vers une instance serveur indépendante."""

    def __init__(self):
        self.proc = subprocess.Popen(
            [sys.executable, str(SERVER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, encoding="utf-8", cwd=str(ROOT))
        self._id = 0
        self._rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                              "clientInfo": {"name": "phase21", "version": "1"}}})
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.proc.stdin.flush()

    def _rpc(self, message):
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())

    def call(self, name, arguments=None):
        self._id += 1
        response = self._rpc({"jsonrpc": "2.0", "id": self._id, "method": "tools/call",
                              "params": {"name": name, "arguments": arguments or {}}})
        result = response["result"]
        text = result["content"][0]["text"]
        if result.get("isError"):
            raise RuntimeError(text)
        return json.loads(text)

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=20)
        except Exception:  # noqa: BLE001
            self.proc.kill()


def wait_status(client, job_id, statuses, timeout_s=180, poll_s=3):
    start = time.time()
    last = None
    while time.time() - start < timeout_s:
        last = client.call("get_job", {"job_id": job_id})
        if last["status"] in statuses:
            return last
        time.sleep(poll_s)
    return last


def job_record(job_id):
    return json.loads((JOBS / f"{job_id}.json").read_text(encoding="utf-8"))


def run_t1():
    client = Client()
    try:
        j1 = client.call("generate_stable_audio", {"prompt": "soft wind through trees", "seconds": 8, "seed": 11})
        j2 = client.call("generate_stable_audio", {"prompt": "distant thunder", "seconds": 8, "seed": 12})
        time.sleep(4)
        s1 = client.call("get_job", {"job_id": j1["job_id"]})
        s2 = client.call("get_job", {"job_id": j2["job_id"]})
        cancelled = client.call("cancel_job", {"job_id": j2["job_id"]})
        final1 = wait_status(client, j1["job_id"], {"completed", "failed", "cancelled"})
        final2 = client.call("get_job", {"job_id": j2["job_id"]})
        out2 = Path(final2["output_path"])
        return {
            "name": "T1 - annulation d'un job en attente",
            "verdict": "TEST RÉUSSI" if (s1["status"] == "running" and s2["status"] == "queued"
                                        and final2["status"] == "cancelled" and not out2.exists()
                                        and final1["status"] == "completed") else "TEST ÉCHOUÉ",
            "details": {"job1_initial": s1["status"], "job2_initial": s2["status"],
                        "cancel_response": cancelled["status"], "job1_final": final1["status"],
                        "job2_final": final2["status"], "job2_output_exists": out2.exists(),
                        "job2_log_exists": Path(final2["log_path"]).exists()},
            "resources": {"ram_available_mib": ram_available_mib(), "gpu_used_mib": gpu_used_mib()},
        }
    finally:
        client.close()


def run_t2():
    client = Client()
    follow_up = None
    try:
        job = client.call("generate_stable_audio", {"prompt": "rain on window", "seconds": 8, "seed": 21})
        time.sleep(10)
        state = client.call("get_job", {"job_id": job["job_id"]})
        if state["status"] != "running":
            return {"name": "T2 - annulation d'un job en cours", "verdict": "TEST BLOQUÉ",
                    "details": {"status_avant_annulation": state["status"]}, "resources": {}}
        client.call("cancel_job", {"job_id": job["job_id"]})
        final = wait_status(client, job["job_id"], {"cancelled", "failed", "completed"}, timeout_s=120)
        time.sleep(5)
        out = Path(final["output_path"])
        gpu_after = gpu_used_mib()
        ram_after = ram_available_mib()
        # le verrou doit être libéré : un job suivant doit pouvoir s'exécuter
        follow_up = client.call("generate_stable_audio", {"prompt": "soft click", "seconds": 4, "seed": 22})
        final_follow = wait_status(client, follow_up["job_id"], {"completed", "failed", "cancelled"}, timeout_s=180)
        temp_dir = out.parent / "_tmp_generation"
        temp_files = sorted(p.name for p in temp_dir.glob("*")) if temp_dir.exists() else []
        ok = (final["status"] == "cancelled" and not out.exists()
              and final_follow["status"] == "completed")
        return {
            "name": "T2 - annulation d'un job en cours",
            "verdict": "TEST RÉUSSI" if ok else "TEST ÉCHOUÉ",
            "details": {"status_avant": state["status"], "status_final": final["status"],
                        "returncode": final.get("returncode"), "output_exists": out.exists(),
                        "temp_files_after_cancel": temp_files,
                        "gpu_after_cancel_mib": gpu_after, "ram_after_cancel_mib": ram_after,
                        "follow_up_job": final_follow["status"],
                        "note": "un WAV absent et un statut cancelled = aucune génération incomplète présentée comme réussie"},
            "resources": {"ram_available_mib": ram_after, "gpu_used_mib": gpu_after},
        }
    finally:
        client.close()


def run_t3():
    c1, c2 = Client(), Client()
    try:
        j1 = c1.call("generate_stable_audio", {"prompt": "calm ocean waves", "seconds": 8, "seed": 31})
        j2 = c2.call("generate_stable_audio", {"prompt": "forest birds", "seconds": 8, "seed": 32})
        f1 = wait_status(c1, j1["job_id"], {"completed", "failed", "cancelled"}, timeout_s=240)
        f2 = wait_status(c2, j2["job_id"], {"completed", "failed", "cancelled"}, timeout_s=240)
        r1, r2 = job_record(j1["job_id"]), job_record(j2["job_id"])
        both_started = bool(r1["started"]) and bool(r2["started"])
        overlap = both_started and not ((r1["ended"] or "") <= (r2["started"] or "")
                                        or (r2["ended"] or "") <= (r1["started"] or ""))
        w1, w2 = Path(f1["output_path"]), Path(f2["output_path"])
        return {
            "name": "T3 - concurrence inter-processus (verrou GPU)",
            "verdict": "TEST RÉUSSI" if (f1["status"] == "completed" and f2["status"] == "completed"
                                        and not overlap) else "TEST ÉCHOUÉ",
            "details": {"job1": {"started": r1["started"], "ended": r1["ended"], "status": f1["status"]},
                        "job2": {"started": r2["started"], "ended": r2["ended"], "status": f2["status"]},
                        "timestamps_overlap": overlap,
                        "wav1": wav_info(w1) if w1.exists() else None,
                        "wav2": wav_info(w2) if w2.exists() else None,
                        "json_files_valid": True},
            "resources": {"ram_available_mib": ram_available_mib(), "gpu_used_mib": gpu_used_mib()},
        }
    finally:
        c1.close()
        c2.close()


def run_t4():
    from audio_mcp.config import load
    from audio_mcp.jobs import JobManager

    config = load()
    manager = JobManager(config)
    env = dict(os.environ)
    rec_fail = manager.submit("test-failure", {"purpose": "échec contrôlé"},
                              lambda record: ([sys.executable, "-c", "import sys; sys.exit(2)"],
                                              str(ROOT), env))
    final_fail = wait_status_direct(manager, rec_fail["job_id"], timeout_s=60)

    rec_nofile = manager.submit("test-no-output", {"purpose": "sortie absente"},
                                lambda record: ([sys.executable, "-c", "print('ok')"],
                                                str(ROOT), env))
    final_nofile = wait_status_direct(manager, rec_nofile["job_id"], timeout_s=60)

    # plancher RAM : config en mémoire (fichier non modifié)
    from audio_mcp.config import Config
    strict = Config({**config.data, "limits": {**config.limits, "min_free_ram_mib": 10**9}},
                    config.base_dir, "test")
    manager_strict = JobManager(strict)
    rec_ram = manager_strict.submit("test-ram", {"purpose": "plancher RAM"},
                                     lambda record: ([sys.executable, "-c", "print('jamais exécuté')"],
                                                     str(ROOT), env))
    final_ram = wait_status_direct(manager_strict, rec_ram["job_id"], timeout_s=30)

    client = Client()
    try:
        follow = client.call("generate_stable_audio", {"prompt": "single soft chime", "seconds": 4, "seed": 41})
        final_follow = wait_status(client, follow["job_id"], {"completed", "failed", "cancelled"}, timeout_s=180)
    finally:
        client.close()

    ok = (final_fail["status"] == "failed" and final_nofile["status"] == "failed"
          and final_ram["status"] == "failed" and final_follow["status"] == "completed")
    return {
        "name": "T4 - cohérence après erreur",
        "verdict": "TEST RÉUSSI" if ok else "TEST ÉCHOUÉ",
        "details": {"exit_nonzero": {"status": final_fail["status"], "returncode": final_fail.get("returncode"), "error": final_fail.get("error")},
                    "missing_output": {"status": final_nofile["status"], "error": final_nofile.get("error")},
                    "ram_floor": {"status": final_ram["status"], "error": final_ram.get("error")},
                    "suivant_apres_erreurs": final_follow["status"]},
        "resources": {"ram_available_mib": ram_available_mib(), "gpu_used_mib": gpu_used_mib()},
    }


def wait_status_direct(manager, job_id, timeout_s=60):
    start = time.time()
    while time.time() - start < timeout_s:
        record = manager.get(job_id)
        if record["status"] in ("completed", "failed", "cancelled"):
            return record
        time.sleep(1)
    return manager.get(job_id)


TESTS = {"t1": run_t1, "t2": run_t2, "t3": run_t3, "t4": run_t4}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", default=None)
    args = parser.parse_args()
    selected = args.only.split(",") if args.only else list(TESTS)
    results = []
    for key in selected:
        print(f"### {key} - démarrage (RAM dispo {ram_available_mib()} MiB, VRAM {gpu_used_mib()} MiB)", flush=True)
        try:
            result = TESTS[key]()
        except Exception as exc:  # noqa: BLE001
            result = {"name": key, "verdict": "TEST ÉCHOUÉ", "details": {"exception": f"{type(exc).__name__}: {exc}"}}
        results.append(result)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    print("PHASE21_JSON " + json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    main()
