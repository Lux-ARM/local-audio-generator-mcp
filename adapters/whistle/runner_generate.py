"""Transcription Whistle - exécuté par envs\\stt-whistle\\Scripts\\python.exe (CPU)."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

import cactus


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--language", default="auto")
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--txt-out", required=True)
    args = parser.parse_args()

    data, sr = sf.read(args.input, dtype="float32", always_2d=True)
    audio = data.mean(axis=1)
    if sr != 16000:
        audio = np.interp(np.linspace(0, len(audio), int(len(audio) * 16000 / sr), endpoint=False),
                          np.arange(len(audio)), audio).astype(np.float32)
        sr = 16000
    temp = Path(args.json_out).parent / "_whistle_input.wav"
    sf.write(str(temp), audio, 16000, subtype="PCM_16")

    started = time.time()
    result = cactus.transcribe(str(temp))
    inference_s = round(time.time() - started, 2)
    temp.unlink(missing_ok=True)

    text = result.get("text", "") if isinstance(result, dict) else str(result)
    payload = {
        "engine": "whistle", "model": "Cactus-Compute/whistle", "backend": "CPU (Cactus)",
        "input": args.input, "language_requested": args.language,
        "language_detected": result.get("language") if isinstance(result, dict) else None,
        "text": text, "segments": None, "timestamps": False,
        "exposed_fields": sorted(result.keys()) if isinstance(result, dict) else None,
        "ttft_ms": result.get("ttft_ms") if isinstance(result, dict) else None,
        "decode_tps": result.get("decode_tps") if isinstance(result, dict) else None,
        "audio_duration_s": round(len(audio) / sr, 2), "inference_s": inference_s,
        "rtf": round(inference_s / (len(audio) / sr), 3) if len(audio) else None,
    }
    Path(args.json_out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.txt_out).write_text(text, encoding="utf-8")
    print("RESULT_JSON " + json.dumps({k: v for k, v in payload.items() if k != "text"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
