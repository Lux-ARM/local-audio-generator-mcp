r"""Phase 2.3 : stabilité de l'adaptateur ACE-Step INT8 sur six générations.

Usage : python tests/phase23_ace_stability.py
Une seule instance serveur, jobs strictement séquentiels, ressources vérifiées avant chaque job.
Résultats : tests\phase23_results.json (conservés) ; les six WAV restent dans C:\LOCAL_AI\outputs\audio.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from phase21_integration import Client, gpu_used_mib, ram_available_mib, wait_status  # noqa: E402
from audio_mcp.config import load  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

ENV_MUSIC = load().engine_path("ace_step", "python")
ANALYZER = ROOT / "tests" / "phase23_analyze_wav.py"
RESULTS = ROOT / "tests" / "phase23_results.json"
MIN_RAM_MIB = 600

CASES = [
    {"id": "I30", "mode": "instrumental", "seconds": 30, "seed": 71,
     "caption": "Soft ambient instrumental music with warm felt piano and gentle pads, calm intimate atmosphere",
     "lyrics": "", "language": "en"},
    {"id": "I60", "mode": "instrumental", "seconds": 60, "seed": 72,
     "caption": "Slow cinematic orchestral instrumental music, soft strings, piano, atmospheric synthesizers, gradual harmonic progression",
     "lyrics": "", "language": "en"},
    {"id": "I90", "mode": "instrumental", "seconds": 90, "seed": 73,
     "caption": "Minimalist ambient instrumental music, electric piano, synthetic textures, soft bass, progressive evolution",
     "lyrics": "", "language": "en"},
    {"id": "V30", "mode": "vocal", "seconds": 30, "seed": 81,
     "caption": "Gentle soft song with natural solo voice and light piano accompaniment",
     "lyrics": "[Verse]\nLa nuit s'eveille et tout est calme\nUne lumiere danse au loin\n[Chorus]\nReste un peu, la musique est la\nLe monde attend, rien ne s'efface",
     "language": "fr"},
    {"id": "V60", "mode": "vocal", "seconds": 60, "seed": 82,
     "caption": "Melodic pop song with solo voice, acoustic and electronic instruments, verse and chorus",
     "lyrics": "[Verse]\nOn marche sur les toits d'une ville endormie\nLes mots comme des etoiles eclairent nos nuits\n[Chorus]\nLeve les yeux, le ciel repond\nChaque chanson dessine un pont\nOn garde au coeur ce feu fragile\nLe temps s'arrete et tout vacille\n[Verse]\nLes rues murmurent nos prenoms perdus\nUn piano s'eleve et rien ne se tait plus\n[Chorus]\nLeve les yeux, le ciel repond\nChaque chanson dessine un pont",
     "language": "fr"},
    {"id": "V90", "mode": "vocal", "seconds": 90, "seed": 83,
     "caption": "Cinematic music with expressive voice and light orchestral accompaniment, emotional progression with refrain",
     "lyrics": "[Verse]\nSous les projecteurs d'un ciel sans bord\nLes cordes respirent et le temps s'endort\n[Chorus]\nCours vers la lumiere, elle est en toi\nLa voix qui s'eleve ne tremble pas\n[Verse]\nChaque ombre raconte un ancien refrain\nLes tambours se taisent, le coeur prend la main\n[Chorus]\nCours vers la lumiere, elle est en toi\nLa voix qui s'eleve ne tremble pas\n[Bridge]\nEt si le monde s'arrete un instant\nOn chantera plus fort qu'avant\n[Chorus]\nCours vers la lumiere, elle est en toi\nLa voix qui s'eleve ne tremble pas",
     "language": "fr"},
]


def parse_runner_result(log_path: Path):
    try:
        for line in reversed(log_path.read_text(encoding="utf-8", errors="replace").splitlines()):
            if line.startswith("RESULT_JSON "):
                return json.loads(line[len("RESULT_JSON "):])
    except OSError:
        return None
    return None


def analyze(path: Path):
    out = subprocess.run([str(ENV_MUSIC), str(ANALYZER), str(path)],
                         capture_output=True, text=True, timeout=300)
    if out.returncode != 0:
        return {"error": (out.stderr or "")[-400:]}
    return json.loads(out.stdout.strip().splitlines()[-1])


def main():
    client = Client()
    entries = []
    try:
        for case in CASES:
            ram_before = ram_available_mib()
            vram_before = gpu_used_mib()
            entry = {"id": case["id"], "mode": case["mode"], "requested_s": case["seconds"],
                     "seed": case["seed"], "caption": case["caption"],
                     "has_lyrics": bool(case["lyrics"]),
                     "ram_before_mib": ram_before, "vram_before_mib": vram_before}
            if ram_before < MIN_RAM_MIB:
                entry.update(verdict="TEST BLOQUÉ", reason=f"RAM disponible {ram_before} MiB < {MIN_RAM_MIB}")
                entries.append(entry)
                print(json.dumps(entry, ensure_ascii=False), flush=True)
                break
            print(f"### {case['id']} - soumission (RAM {ram_before} MiB)", flush=True)
            job = client.call("generate_ace_step", {
                "caption": case["caption"], "lyrics": case["lyrics"],
                "instrumental": case["mode"] == "instrumental",
                "duration": case["seconds"], "seed": case["seed"],
                "vocal_language": case["language"], "mode": "int8",
            })
            entry["job_id"] = job["job_id"]
            ram_min, vram_max = ram_before, vram_before or 0
            start = time.time()
            final = job
            while time.time() - start < 900:
                final = client.call("get_job", {"job_id": job["job_id"]})
                ram_min = min(ram_min, ram_available_mib())
                vram_now = gpu_used_mib()
                if vram_now:
                    vram_max = max(vram_max, vram_now)
                if final["status"] in ("completed", "failed", "cancelled"):
                    break
                time.sleep(3)
            entry["status"] = final["status"]
            entry["ram_min_mib"] = ram_min
            entry["vram_max_smi_mib"] = vram_max
            entry["job_seconds"] = round(time.time() - start, 1)
            entry["error"] = final.get("error")
            runner = parse_runner_result(Path(final["log_path"]))
            entry["runner"] = runner
            wav_path = Path(final["output_path"])
            entry["wav_exists"] = wav_path.exists()
            entry["wav_bytes"] = wav_path.stat().st_size if wav_path.exists() else 0
            entry["wav_analysis"] = analyze(wav_path) if wav_path.exists() else None
            idle = 0
            for _ in range(24):
                if (gpu_used_mib() or 0) < 500:
                    idle = 1
                    break
                time.sleep(5)
            entry["gpu_idle_after"] = bool(idle)
            ok = (entry["status"] == "completed" and entry["wav_exists"]
                  and entry["wav_analysis"] and entry["wav_analysis"].get("non_finite_samples") == 0
                  and abs(entry["wav_analysis"].get("duration_s", 0) - case["seconds"]) <= 3)
            entry["verdict"] = "TEST RÉUSSI" if ok else "TEST ÉCHOUÉ"
            entries.append(entry)
            print(json.dumps(entry, ensure_ascii=False), flush=True)
            with open(RESULTS, "w", encoding="utf-8") as handle:
                json.dump(entries, handle, ensure_ascii=False, indent=2)
    finally:
        client.close()
    print("PHASE23_JSON " + json.dumps(entries, ensure_ascii=False))


if __name__ == "__main__":
    main()
