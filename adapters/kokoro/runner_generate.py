"""Synthèse Kokoro-82M - exécuté par envs\\tts-kokoro\\Scripts\\python.exe.

La langue du pipeline est déduite du préfixe du profil vocal (a=en-US, b=en-GB,
f=fr, e=es, h=hi, i=it, j=ja, p=pt-BR, z=zh) : langue du texte = langue du profil.
"""
import argparse
import json
import time

import numpy as np
import soundfile as sf

from kokoro import KPipeline


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", required=True)
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--text", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    lang_code = args.voice[0]
    started = time.time()
    pipeline = KPipeline(lang_code=lang_code)
    load_s = round(time.time() - started, 2)

    t0 = time.time()
    chunks = [audio for _g, _p, audio in pipeline(args.text, voice=args.voice, speed=args.speed)]
    wav = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)
    generation_s = round(time.time() - t0, 2)

    sf.write(args.out, wav, 24000)
    duration = len(wav) / 24000
    print("RESULT_JSON " + json.dumps({
        "engine": "kokoro", "voice": args.voice, "lang_code": lang_code, "speed": args.speed,
        "load_s": load_s, "generation_s": generation_s,
        "duration_s": round(duration, 2),
        "rtf": round(generation_s / duration, 3) if duration else None,
        "sample_rate": 24000, "out": args.out,
        "non_finite": int((~np.isfinite(wav)).sum()),
        "peak": round(float(np.max(np.abs(wav))), 4),
        "rms_dbfs": round(float(20 * np.log10(np.sqrt(np.mean(wav ** 2)) + 1e-12)), 1),
    }))


if __name__ == "__main__":
    main()
