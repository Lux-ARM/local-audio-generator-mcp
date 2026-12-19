"""Analyse technique d'un WAV (exécuté par env-music python : soundfile + numpy).

Usage : python phase23_analyze_wav.py <fichier.wav>
Imprime un JSON de mesures (aucune écriture).
"""
import json
import sys

import numpy as np
import soundfile as sf


def main():
    path = sys.argv[1]
    data, sr = sf.read(path, dtype="float64", always_2d=True)
    mono = data.mean(axis=1)
    finite = np.isfinite(data)
    win = int(sr * 0.5)
    quiet = np.abs(mono) < 1e-3
    runs, cur = [], 0
    for q in quiet:
        cur = cur + 1 if q else 0
        if cur == win:
            runs.append(cur)
        elif cur > win:
            runs[-1] += 1
    step = sr * 10
    result = {
        "path": path,
        "duration_s": round(len(mono) / sr, 3),
        "sample_rate": int(sr),
        "channels": int(data.shape[1]),
        "frames": int(data.shape[0]),
        "non_finite_samples": int((~finite).sum()),
        "peak_dbfs": round(float(20 * np.log10(np.max(np.abs(data)) + 1e-12)), 2),
        "rms_dbfs": round(float(20 * np.log10(np.sqrt(np.mean(mono ** 2)) + 1e-12)), 2),
        "clipped_samples": int(np.sum(np.abs(data) >= 1.0 - 1e-6)),
        "max_step": round(float(np.max(np.abs(np.diff(mono)))), 4),
        "silence_runs_ge_0.5s": len(runs),
        "longest_silence_s": round(max(runs) / sr, 2) if runs else 0.0,
        "windows_10s_rms_dbfs": [
            round(float(20 * np.log10(np.sqrt(np.mean(mono[s:s + step] ** 2)) + 1e-12)), 1)
            for s in range(0, len(mono) - sr * 5, step)
        ],
    }
    print(json.dumps(result))


if __name__ == "__main__":
    main()
