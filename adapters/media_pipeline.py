"""Pipeline média : extraction audio FFmpeg puis transcription, exécuté dans le job.

Usage (construit par le serveur) :
    python media_pipeline.py --ffmpeg <exe> --source <video> --temp-wav <wav>
                             --engine-cmd '<json list>' --txt-out <txt>
Le WAV temporaire n'est supprimé qu'après usage ; le fichier source n'est jamais touché.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ffmpeg", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--temp-wav", required=True)
    parser.add_argument("--engine-cmd", required=True)
    parser.add_argument("--txt-out", required=True)
    args = parser.parse_args()

    source = Path(args.source)
    if not source.is_file():
        print(f"source introuvable : {source}", file=sys.stderr)
        return 2
    temp = Path(args.temp_wav)
    temp.parent.mkdir(parents=True, exist_ok=True)

    extraction = subprocess.run(
        [args.ffmpeg, "-y", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000", str(temp)],
        capture_output=True, text=True,
    )
    if extraction.returncode != 0 or not temp.is_file():
        print("extraction FFmpeg échouée :\n" + (extraction.stderr or "")[-1200:], file=sys.stderr)
        return 3

    command = [part.replace("{INPUT}", str(temp)) for part in json.loads(args.engine_cmd)]
    try:
        returncode = subprocess.run(command).returncode
    finally:
        # ne supprime que le fichier temporaire identifié de ce job
        temp.unlink(missing_ok=True)
    if returncode == 0 and not Path(args.txt_out).is_file():
        print("transcription absente après exécution du moteur", file=sys.stderr)
        return 4
    return returncode


if __name__ == "__main__":
    sys.exit(main())
