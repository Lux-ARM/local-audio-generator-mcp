"""Transcription Qwen3-ASR - exécuté par envs\\stt-qwen3-asr\\Scripts\\python.exe."""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

from qwen_asr import Qwen3ASRModel


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--language", default="auto")
    parser.add_argument("--json-out", required=True)
    parser.add_argument("--txt-out", required=True)
    args = parser.parse_args()

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    started = time.time()
    model = Qwen3ASRModel.from_pretrained(
        args.model, dtype=torch.bfloat16 if device != "cpu" else torch.float32,
        device_map=device, max_inference_batch_size=1, max_new_tokens=256)
    load_s = round(time.time() - started, 1)

    data, sr = sf.read(args.input, dtype="float32", always_2d=True)
    audio = data.mean(axis=1)
    language = {"fr": "French", "en": "English"}.get(args.language)

    t0 = time.time()
    result = model.transcribe(audio=(np.asarray(audio), sr), language=language)[0]
    inference_s = round(time.time() - t0, 2)
    duration = round(len(audio) / sr, 2)

    payload = {
        "engine": "qwen3_asr", "model": args.model, "backend": device,
        "input": args.input, "language_requested": args.language,
        "language_detected": getattr(result, "language", None),
        "text": result.text or "", "segments": None, "timestamps": False,
        "audio_duration_s": duration, "load_s": load_s, "inference_s": inference_s,
        "rtf": round(inference_s / duration, 3) if duration else None,
    }
    Path(args.json_out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.txt_out).write_text(payload["text"], encoding="utf-8")
    print("RESULT_JSON " + json.dumps({k: v for k, v in payload.items() if k != "text"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
