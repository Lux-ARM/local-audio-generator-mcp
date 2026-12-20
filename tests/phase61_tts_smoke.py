"""Test réel des outils TTS du MCP (Phase 6.1) : catalogue, refus, synthèse Kokoro."""
import json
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


def main():
    client = Client()
    results = {}
    try:
        catalogue = client.call("list_tts_voices", {})
        results["catalogue"] = {
            "total": len(catalogue["voices"]),
            "par_moteur": {name: info["count"] for name, info in catalogue["engines"].items()},
            "langues_kokoro": sorted({v["language"] for v in catalogue["voices"] if v["engine"] == "kokoro"}),
            "ff_siwis": any(v["voice_id"] == "ff_siwis" for v in catalogue["voices"]),
            "whisper_preset": any(v["voice_type"] == "whisper_preset" for v in catalogue["voices"]),
        }
        french = client.call("list_tts_voices", {"engine": "kokoro", "language": "fr"})
        results["filtre_fr_kokoro"] = [v["voice_id"] for v in french["voices"]]

        # refus explicite d'un contrôle non supporté
        try:
            client.call("synthesize_speech", {"text": "bonjour", "engine": "kokoro", "style": "heureux"})
            results["refus_style"] = "INATTENDU: accepté"
        except RuntimeError as exc:
            results["refus_style"] = str(exc)[:220]

        # refus Qwen expérimental
        try:
            client.call("synthesize_speech", {"text": "bonjour", "engine": "qwen3_tts"})
            results["refus_qwen"] = "INATTENDU: accepté"
        except RuntimeError as exc:
            results["refus_qwen"] = str(exc)[:160]

        # synthèse réelle Kokoro
        job = client.call("synthesize_speech", {"text": "Le train du matin arrive à la gare tranquille.",
                                                "engine": "kokoro", "voice": "ff_siwis", "speed": 1.0})
        final = job
        start = time.time()
        while time.time() - start < 240:
            final = client.call("get_job", {"job_id": job["job_id"]})
            if final["status"] in ("completed", "failed", "cancelled"):
                break
            time.sleep(3)
        output = Path(final["output_path"])
        results["synthese_kokoro"] = {
            "job_id": final["job_id"], "status": final["status"],
            "output": str(output), "bytes": output.stat().st_size if output.exists() else 0,
            "error": final.get("error"),
        }
        log = Path(final["log_path"])
        if log.exists():
            text = log.read_text(encoding="utf-8", errors="replace")
            line = [l for l in text.splitlines() if l.startswith("RESULT_JSON ")]
            results["synthese_kokoro"]["runner"] = json.loads(line[-1][len("RESULT_JSON "):]) if line else text[-300:]
    finally:
        client.close()
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
