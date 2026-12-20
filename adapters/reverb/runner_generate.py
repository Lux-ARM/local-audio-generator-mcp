"""Synthèse Reverb-TTS - exécuté par envs\\tts-reverb\\Scripts\\python.exe.

Poids CC BY-NC 4.0 (usage non commercial, pas de redistribution) ;
code Apache-2.0. Les profils vocaux sont lus dans le snapshot local.
"""
import argparse
import json
import time

import numpy as np
import soundfile as sf

from reverb_tts import TTS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--voice", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--language", default="en")
    parser.add_argument("--variant", default="int8")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    started = time.time()
    tts = TTS.from_pretrained(args.model_dir, variant=args.variant)
    load_s = round(time.time() - started, 1)
    voice = tts.preset_voice(args.voice)

    t0 = time.time()
    audio = np.asarray(tts.generate(args.text, voice, language=args.language))
    generation_s = round(time.time() - t0, 2)

    sf.write(args.out, audio, tts.sample_rate)
    duration = len(audio) / tts.sample_rate
    print("RESULT_JSON " + json.dumps({
        "engine": "reverb", "voice": args.voice, "language": args.language,
        "variant": args.variant, "load_s": load_s, "generation_s": generation_s,
        "duration_s": round(duration, 2),
        "rtf": round(generation_s / duration, 3) if duration else None,
        "sample_rate": tts.sample_rate, "out": args.out,
        "non_finite": int((~np.isfinite(audio)).sum()),
        "peak": round(float(np.max(np.abs(audio))), 4),
        "rms_dbfs": round(float(20 * np.log10(np.sqrt(np.mean(audio ** 2)) + 1e-12)), 1),
    }))


if __name__ == "__main__":
    main()
