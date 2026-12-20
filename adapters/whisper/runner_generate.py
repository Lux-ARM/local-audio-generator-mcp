"""Transcription Whisper - exécuté par envs\\stt-faster-whisper\\Scripts\\python.exe (CPU INT8)."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf

from faster_whisper import WhisperModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--language", default="auto")
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--txt-out", required=True)
    args = parser.parse_args()

    started = time.time()
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    load_s = round(time.time() - started, 1)

    data, sr = sf.read(args.input, dtype="float32", always_2d=True)
    audio = data.mean(axis=1).astype(np.float32)
    if sr != 16000:
        audio = np.interp(np.linspace(0, len(audio), int(len(audio) * 16000 / sr), endpoint=False),
                          np.arange(len(audio)), audio).astype(np.float32)
        sr = 16000
    language = args.language if args.language in ("fr", "en") else None

    t0 = time.time()
    segments, info = model.transcribe(audio, language=language, beam_size=5)
    segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segments]
    inference_s = round(time.time() - t0, 2)
    text = " ".join(s["text"] for s in segs).strip()
    duration = round(len(audio) / sr, 2)

    payload = {
        "engine": "whisper", "model": args.model, "backend": "CPU INT8 (CTranslate2)",
        "input": args.input, "language_requested": args.language,
        "language_detected": getattr(info, "language", None),
        "text": text, "segments": segs, "timestamps": bool(segs),
        "audio_duration_s": duration, "load_s": load_s, "inference_s": inference_s,
        "rtf": round(inference_s / duration, 3) if duration else None,
    }
    Path(args.json_out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.txt_out).write_text(text, encoding="utf-8")
    print("RESULT_JSON " + json.dumps({k: v for k, v in payload.items() if k not in ("text", "segments")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
