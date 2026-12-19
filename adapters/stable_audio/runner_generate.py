"""Génère un WAV avec Stable Audio Open Small - exécuté par env-sfx\\Scripts\\python.exe.

Mécanisme d'import : le checkout stable-audio-tools est inséré explicitement
dans sys.path par ce script. Aucune modification globale de PYTHONPATH.

Sortie : toujours sample_size trames (11,89 s à 44,1 kHz) ; --seconds ne fait
que conditionner le modèle.
"""
import argparse
import json
import os
import sys
import time

import torch


def vram():
    if not torch.cuda.is_available():
        return {"cuda": False}
    return {
        "cuda": True,
        "allocated_mib": round(torch.cuda.memory_allocated() / 1024**2, 1),
        "reserved_mib": round(torch.cuda.memory_reserved() / 1024**2, 1),
        "max_allocated_mib": round(torch.cuda.max_memory_allocated() / 1024**2, 1),
        "max_reserved_mib": round(torch.cuda.max_memory_reserved() / 1024**2, 1),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--tools-repo", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--seconds", type=float, default=8.0)
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--cfg", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    sys.path.insert(0, args.tools_repo)  # import isolé, pas de PYTHONPATH global
    from stable_audio_tools.models.factory import create_model_from_config
    from stable_audio_tools.models.utils import load_ckpt_state_dict
    from stable_audio_tools.inference.generation import generate_diffusion_cond
    import soundfile as sf

    started = time.time()
    with open(os.path.join(args.model_dir, "model_config.json"), encoding="utf-8") as handle:
        model_config = json.load(handle)
    sample_rate = int(model_config["sample_rate"])
    sample_size = int(model_config["sample_size"])
    max_seconds = sample_size / sample_rate
    if args.seconds > max_seconds + 1e-6:
        raise SystemExit(f"REFUS: {args.seconds} s dépasse la limite native {max_seconds:.2f} s")

    model = create_model_from_config(model_config)
    model.load_state_dict(load_ckpt_state_dict(os.path.join(args.model_dir, "model.safetensors")))
    model.eval()
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = model.to(device)
    load_s = round(time.time() - started, 2)

    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    conditioning = [{"prompt": args.prompt, "seconds_total": args.seconds}]
    started = time.time()
    audio = generate_diffusion_cond(
        model, steps=args.steps, cfg_scale=args.cfg, conditioning=conditioning,
        sample_size=sample_size, sampler_type="pingpong", device=device, seed=args.seed,
    )
    gen_s = round(time.time() - started, 2)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    sf.write(args.out, audio.squeeze(0).cpu().transpose(0, 1).numpy(), sample_rate)
    print("RESULT_JSON " + json.dumps({
        "engine": "stable_audio", "device": device, "load_s": load_s, "generation_s": gen_s,
        "sample_rate": sample_rate, "sample_size": sample_size,
        "max_seconds_native": round(max_seconds, 3),
        "requested_seconds": args.seconds, "steps": args.steps, "cfg": args.cfg, "seed": args.seed,
        "out": args.out, "vram_peak": vram(),
    }))


if __name__ == "__main__":
    main()
