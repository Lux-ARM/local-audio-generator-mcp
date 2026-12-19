"""Génère un WAV avec ACE-Step - exécuté par env-music\\Scripts\\python.exe.

Modes :
  python : chargement BF16 de référence + quantification INT8 au runtime (comportement actuel)
  int8   : chargement direct du checkpoint INT8 préquantifié (aucun quantize_)

Le code du serveur n'est pas modifié ; ce runner ne fait qu'appeler le pipeline
ACE-Step officiel dans son environnement.
"""
import argparse
import json
import os
import sys
import time

import torch

from accelerate import init_empty_weights
from transformers import AutoConfig, AutoModel

from acestep.handler import AceStepHandler
from acestep.inference import GenerationConfig, GenerationParams, generate_music


def rss_mib():
    import ctypes
    from ctypes import wintypes

    class PMC(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    counters = PMC()
    counters.cb = ctypes.sizeof(counters)
    kernel32 = ctypes.windll.kernel32
    psapi = ctypes.windll.psapi
    kernel32.GetCurrentProcess.restype = ctypes.c_void_p
    psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(PMC), wintypes.DWORD]
    psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
    return {
        "working_set_mib": round(counters.WorkingSetSize / 1024**2, 1),
        "peak_working_set_mib": round(counters.PeakWorkingSetSize / 1024**2, 1),
        "private_bytes_mib": round(counters.PrivateUsage / 1024**2, 1),
    }


def vram():
    if not torch.cuda.is_available():
        return {"cuda": False}
    return {
        "cuda": True,
        "max_allocated_mib": round(torch.cuda.max_memory_allocated() / 1024**2, 1),
        "max_reserved_mib": round(torch.cuda.max_memory_reserved() / 1024**2, 1),
    }


class LabHandler(AceStepHandler):
    """Handler sans écriture de code et sans téléchargement ; chargeur INT8 optionnel."""

    use_int8 = False
    int8_checkpoint = None

    def _sync_model_code_if_needed(self, config_path, checkpoint_path):
        return None

    def _ensure_models_present(self, *, checkpoint_path, config_path, prefer_source, vae_variant=None):
        from acestep.model_downloader import check_model_exists
        if not check_model_exists(config_path, checkpoint_path):
            return f"ERROR: DiT manquant {config_path}", False
        return None

    def _load_main_model_from_checkpoint(self, *, model_checkpoint_path, device,
                                         use_flash_attention, compile_model, quantization):
        if not self.use_int8:
            return super()._load_main_model_from_checkpoint(
                model_checkpoint_path=model_checkpoint_path, device=device,
                use_flash_attention=use_flash_attention,
                compile_model=compile_model, quantization=quantization)

        config = AutoConfig.from_pretrained(model_checkpoint_path, trust_remote_code=True)
        with init_empty_weights():
            model = AutoModel.from_config(config, trust_remote_code=True, attn_implementation="sdpa")
        checkpoint = torch.load(self.int8_checkpoint, map_location="cpu", weights_only=False)
        missing, unexpected = model.load_state_dict(checkpoint["state_dict"], assign=True, strict=False)
        self.model = model
        self.model.config._attn_implementation = "sdpa"
        self.config = self.model.config
        self._sync_alignment_config()
        self._apply_cuda_bool_argsort_workaround()
        for module in self.model.modules():
            for name, buf in list(module.named_buffers(recurse=False)):
                if buf.is_floating_point() and buf.dtype != self.dtype:
                    module._buffers[name] = buf.to(self.dtype)
            for name, param in list(module.named_parameters(recurse=False)):
                if type(param).__name__ == "Tensor" and param.is_floating_point() and param.dtype != self.dtype:
                    param.data = param.data.to(self.dtype)
        if not self.offload_to_cpu or not self.offload_dit_to_cpu:
            self.model = self.model.to(device)
        else:
            self.model = self.model.to("cpu")
        self.model.eval()
        self.pq_stats = {
            "missing_keys": len(missing), "unexpected_keys": len(unexpected),
            "quantized_params": sum(1 for p in self.model.parameters() if type(p).__name__ != "Tensor"),
            "quantize_applied": False,
        }
        silence_latent_path = os.path.join(model_checkpoint_path, "silence_latent.pt")
        self.silence_latent = torch.load(silence_latent_path, weights_only=True).transpose(1, 2)
        silence_latent_device = "cpu" if self.offload_to_cpu and self.offload_dit_to_cpu else device
        self.silence_latent = self.silence_latent.to(silence_latent_device).to(self.dtype)
        return "sdpa"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["python", "int8"], default="int8")
    parser.add_argument("--checkpoints", required=True)
    parser.add_argument("--int8-checkpoint", default=None)
    parser.add_argument("--out", required=True)
    parser.add_argument("--caption", required=True)
    parser.add_argument("--lyrics", default="")
    parser.add_argument("--instrumental", action="store_true")
    parser.add_argument("--duration", type=float, default=30.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--steps", type=int, default=8)
    parser.add_argument("--guidance", type=float, default=7.0)
    parser.add_argument("--shift", type=float, default=3.0)
    parser.add_argument("--vocal-language", default="en")
    args = parser.parse_args()

    os.environ["ACESTEP_CHECKPOINTS_DIR"] = args.checkpoints
    if args.mode == "int8" and not args.int8_checkpoint:
        raise SystemExit("REFUS: --int8-checkpoint requis en mode int8")

    handler = LabHandler()
    handler.use_int8 = args.mode == "int8"
    handler.int8_checkpoint = args.int8_checkpoint

    torch.cuda.reset_peak_memory_stats()
    started = time.time()
    message, ok = handler.initialize_service(
        project_root=None, config_path="acestep-v15-turbo", device="cuda",
        use_flash_attention=False, compile_model=False,
        offload_to_cpu=True, offload_dit_to_cpu=True,
        quantization=None if args.mode == "int8" else "int8_weight_only",
        use_mlx_dit=False,
    )
    load_s = round(time.time() - started, 1)
    if not ok:
        raise SystemExit(f"ERREUR initialize_service: {message}")

    params = GenerationParams(
        caption=args.caption, lyrics=args.lyrics, instrumental=args.instrumental,
        vocal_language=args.vocal_language, duration=args.duration,
        inference_steps=args.steps, guidance_scale=args.guidance, shift=args.shift,
        seed=args.seed, thinking=False,
    )
    config = GenerationConfig(batch_size=1, audio_format="wav", use_random_seed=False)
    out_dir = os.path.dirname(os.path.abspath(args.out))
    os.makedirs(out_dir, exist_ok=True)
    tmp_dir = os.path.join(out_dir, "_tmp_generation")
    os.makedirs(tmp_dir, exist_ok=True)

    started = time.time()
    gen = generate_music(handler, None, params, config, save_dir=tmp_dir)
    generation_s = round(time.time() - started, 2)
    if not gen.success:
        raise SystemExit(f"ERREUR generate_music: {getattr(gen, 'error', '?')}")

    produced = gen.audios[0]["path"]
    os.replace(produced, args.out)
    import soundfile as sf
    info = sf.info(args.out)
    print("RESULT_JSON " + json.dumps({
        "engine": "ace_step", "mode": args.mode, "load_s": load_s, "generation_s": generation_s,
        "out": args.out, "duration_s": round(info.frames / info.samplerate, 3),
        "sample_rate": info.samplerate, "channels": info.channels,
        "seed": args.seed, "requested_duration": args.duration,
        "pq_stats": getattr(handler, "pq_stats", None),
        "vram_peak": vram(), "rss": rss_mib(),
    }))


if __name__ == "__main__":
    main()
