"""Transcription Parakeet v3 - exécuté par adapters\\parakeet\\env\\Scripts\\python.exe.

Runtime transcribe.cpp (MIT) via le paquet PyPI `transcribe-cpp`, backend Vulkan
sur la RTX 4050. Poids GGUF Q8_0 (CC-BY-4.0) fournis par --model.
"""
import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import soundfile as sf

import transcribe_cpp as tc


def pick_vulkan_device():
    try:
        devices = tc.backends()
    except Exception:  # noqa: BLE001
        return None
    for device in devices:
        if device.kind == "vulkan" and "NVIDIA" in (device.description or ""):
            return device
    return next((d for d in devices if d.kind == "vulkan"), None)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--language", default="auto")
    parser.add_argument("--timestamps", action="store_true")
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--txt-out", required=True)
    args = parser.parse_args()

    data, sr = sf.read(args.input, dtype="float32", always_2d=True)
    audio = data.mean(axis=1)
    if sr != 16000:
        audio = np.interp(np.linspace(0, len(audio), int(len(audio) * 16000 / sr), endpoint=False),
                          np.arange(len(audio)), audio).astype(np.float32)
        sr = 16000

    device = pick_vulkan_device()
    started = time.time()
    result = tc.transcribe(
        args.model, audio, device=device,
        language=None if args.language == "auto" else args.language,
        timestamps="word" if args.timestamps else "auto",
    )
    inference_s = round(time.time() - started, 2)
    duration = round(len(audio) / sr, 2)

    payload = {
        "engine": "parakeet", "model": args.model, "backend": "transcribe.cpp (Vulkan)" if device else "transcribe.cpp (CPU)",
        "device": f"{device.name}: {device.description}" if device else "CPU",
        "input": args.input, "language_requested": args.language,
        "language_detected": result.language or None,
        "text": result.text or "", "timestamp_kind": str(result.timestamp_kind),
        "segments": [asdict(s) for s in (result.segments or [])],
        "words": [asdict(w) for w in (result.words or [])],
        "timings": asdict(result.timings) if hasattr(result.timings, "__dataclass_fields__") else str(result.timings),
        "audio_duration_s": duration, "inference_s": inference_s,
        "rtf": round(inference_s / duration, 3) if duration else None,
    }
    Path(args.json_out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.txt_out).write_text(payload["text"], encoding="utf-8")
    print("RESULT_JSON " + json.dumps({k: v for k, v in payload.items() if k not in ("text", "segments", "words")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
