"""Matrice des tests réels MCP (Phase 6.6) : STT et TTS restants.

Chaque cas passe par la file de jobs du serveur (un seul job GPU à la fois).
Usage : python tests/phase66_engine_matrix.py
"""
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))

from phase21_integration import Client  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

CAMPAIGN = Path(os.environ["AUDIO_CAMPAIGN_DIR"]) if os.environ.get("AUDIO_CAMPAIGN_DIR") else None
if CAMPAIGN is None or not CAMPAIGN.exists():
    raise SystemExit("AUDIO_CAMPAIGN_DIR non défini : ce test nécessite les échantillons FLEURS de la campagne locale")
FR_CLIP = next((CAMPAIGN / "datasets" / "fleurs" / "fr_fr" / "test" / "test").glob("*.wav"))
EN_CLIP = next((CAMPAIGN / "datasets" / "fleurs" / "en_us" / "test" / "test").glob("*.wav"))

CASES = [
    {"id": "qwen-fr", "tool": "transcribe_audio", "args": {"path": str(FR_CLIP), "engine": "qwen3_asr", "language": "fr"}},
    {"id": "qwen-en", "tool": "transcribe_audio", "args": {"path": str(EN_CLIP), "engine": "qwen3_asr", "language": "en"}},
    {"id": "whistle-fr", "tool": "transcribe_audio", "args": {"path": str(FR_CLIP), "engine": "whistle", "language": "fr"}},
    {"id": "kokoro-en", "tool": "synthesize_speech", "args": {"text": "The morning train arrives at the quiet station.", "engine": "kokoro", "voice": "af_heart"}},
    {"id": "reverb-fr-female", "tool": "synthesize_speech", "args": {"text": "Le train du matin arrive à la gare tranquille.", "engine": "reverb", "voice": "fr_female_standard", "language": "fr"}},
    {"id": "reverb-fr-male", "tool": "synthesize_speech", "args": {"text": "Un petit robot apprend à peindre avec des couleurs chaudes.", "engine": "reverb", "voice": "fr_male_standard", "language": "fr"}},
    {"id": "reverb-en-narrator", "tool": "synthesize_speech", "args": {"text": "The museum opens at nine on Tuesday.", "engine": "reverb", "voice": "en_female_narrator", "language": "en"}},
    {"id": "reverb-en-whisper", "tool": "synthesize_speech", "args": {"text": "Please close the window before the rain starts.", "engine": "reverb", "voice": "en_female_whisper", "language": "en"}},
]


def wait_job(client, job_id, timeout_s):
    start = time.time()
    while time.time() - start < timeout_s:
        record = client.call("get_job", {"job_id": job_id})
        if record["status"] in ("completed", "failed", "cancelled"):
            return record
        time.sleep(5)
    return client.call("get_job", {"job_id": job_id})


def runner_result(log_path: Path):
    try:
        for line in reversed(log_path.read_text(encoding="utf-8", errors="replace").splitlines()):
            if line.startswith("RESULT_JSON "):
                return json.loads(line[len("RESULT_JSON "):])
    except OSError:
        return None
    return None


def main():
    client = Client()
    results = []
    try:
        for case in CASES:
            entry = {"id": case["id"], "tool": case["tool"]}
            try:
                job = client.call(case["tool"], case["args"])
                final = wait_job(client, job["job_id"], timeout_s=1800)
                entry.update({"job_id": job["job_id"], "status": final["status"], "error": final.get("error")})
                output = Path(final["output_path"])
                entry["output"] = str(output)
                entry["output_bytes"] = output.stat().st_size if output.exists() else 0
                entry["runner"] = runner_result(Path(final["log_path"]))
            except Exception as exc:  # noqa: BLE001
                entry["status"] = "error"
                entry["error"] = f"{type(exc).__name__}: {exc}"[:400]
            results.append(entry)
            print(json.dumps({k: v for k, v in entry.items() if k != "runner"}, ensure_ascii=False), flush=True)
            if entry.get("runner"):
                runner = entry["runner"]
                print("   runner:", json.dumps({k: runner.get(k) for k in ("engine", "voice", "backend", "language_detected", "duration_s", "rtf", "load_s")}, ensure_ascii=False), flush=True)
    finally:
        client.close()
    (ROOT / "tests" / "phase66_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PHASE66_JSON " + json.dumps([{k: r.get(k) for k in ("id", "status")} for r in results], ensure_ascii=False))


if __name__ == "__main__":
    main()
