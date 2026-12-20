"""Outils STT du serveur : transcription audio et média, validation des chemins.

Les moteurs tournent en sous-processus dans leurs environnements dédiés :
aucun import de torch/transformers/cactus dans le processus serveur.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Callable

from .config import Config, ConfigError
from .models import RegistryError
from .tools import ToolContext

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}

#: Ordre documenté de sélection automatique (précision mesurée décroissante).
AUTO_ORDER = ("parakeet", "qwen3_asr", "whisper", "whistle")

STT_ENGINES = {
    "parakeet": {
        "runner": ("parakeet", "runner_generate.py"),
        "config_engine": "stt_parakeet", "model_id": "parakeet-tdt-0.6b-v3-q8_0",
        "backend": "transcribe.cpp (Vulkan)", "timestamps": True,
    },
    "qwen3_asr": {
        "runner": ("qwen_asr", "runner_generate.py"),
        "config_engine": "stt_qwen3_asr", "model_id": "qwen3-asr-0.6b",
        "backend": "transformers (CPU/CUDA)", "timestamps": False,
    },
    "whisper": {
        "runner": ("whisper", "runner_generate.py"),
        "config_engine": "stt_whisper", "model_id": "whisper-small",
        "backend": "CTranslate2 (CPU INT8)", "timestamps": True,
    },
    "whistle": {
        "runner": ("whistle", "runner_generate.py"),
        "config_engine": "stt_whistle", "model_id": "whistle",
        "backend": "Cactus (CPU)", "timestamps": False,
    },
}


def _runner(config: Config, engine_dir: str, filename: str) -> Path:
    return config.base_dir / "adapters" / engine_dir / filename


def _model_root(ctx: ToolContext, model_id: str) -> Path | None:
    if ctx.registry is None:
        return None
    try:
        path = ctx.registry.local_path(ctx.registry.get(model_id))
    except RegistryError:
        return None
    return path if path.exists() else None


def _hf_cache_for(ctx: ToolContext, model_id: str) -> Path | None:
    root = _model_root(ctx, model_id)
    if root is None or len(root.parents) < 3:
        return None
    hub = root.parents[2] if root.is_dir() else root.parent
    return hub.parent if hub.name.lower() == "hub" else None


def _engine_env(ctx: ToolContext, model_id: str) -> dict:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    cache = _hf_cache_for(ctx, model_id)
    if cache is not None:
        env["HF_HOME"] = str(cache)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    return env


def engine_available(ctx: ToolContext, engine: str) -> bool:
    spec = STT_ENGINES[engine]
    python = ctx.config.engine_path(spec["config_engine"], "python")
    return bool(python and python.exists() and _model_root(ctx, spec["model_id"]))


def select_engine(ctx: ToolContext, requested: str) -> str:
    if requested and requested != "auto":
        if requested not in STT_ENGINES:
            raise ValueError(f"moteur STT inconnu : {requested} (auto, {', '.join(STT_ENGINES)})")
        return requested
    for engine in AUTO_ORDER:
        if engine_available(ctx, engine):
            return engine
    raise ValueError("aucun moteur STT disponible : configurer un environnement et un modèle")


def resolve_input(ctx: ToolContext, raw: str, allowed_ext: set[str]) -> Path:
    """Chemin absolu dans une racine autorisée, extension supportée, fichier existant."""
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise ValueError(f"chemin absolu requis : {raw}")
    resolved = path.resolve()
    roots = [root.resolve() for root in ctx.config.input_roots]
    if not any(resolved == root or root in resolved.parents for root in roots):
        raise ValueError(f"chemin hors des racines autorisées : {resolved}")
    if resolved.suffix.lower() not in allowed_ext:
        raise ValueError(f"extension non supportée : {resolved.suffix} (supportées : {sorted(allowed_ext)})")
    if not resolved.is_file():
        raise ValueError(f"fichier introuvable : {resolved}")
    return resolved


def prepare_stt(ctx: ToolContext, record: dict, params: dict) -> tuple[list[str], str, dict]:
    spec = STT_ENGINES[params["engine"]]
    python = ctx.config.engine_path(spec["config_engine"], "python", required=True)
    if python is None or not python.exists():
        raise ConfigError(f"interpréteur absent pour engines.{spec['config_engine']}.python")
    model_root = _model_root(ctx, spec["model_id"])
    if model_root is None:
        raise ConfigError(f"modèle absent : {spec['model_id']}")
    runner = _runner(ctx.config, *spec["runner"])
    if not runner.exists():
        raise ConfigError(f"runner absent : {runner}")

    json_out = Path(record["output_path"]).with_name("transcript.json")
    txt_out = json_out.with_name("transcript.txt")
    record["output_path"] = str(json_out)
    command = [
        str(python), str(runner), "--input", params["input"],
        "--language", params["language"],
        "--json-out", str(json_out), "--txt-out", str(txt_out),
    ]
    if params["engine"] in ("qwen3_asr", "whisper"):
        command += ["--model", str(model_root)]
    if params["engine"] == "parakeet":
        command += ["--model", str(Path(model_root) / "parakeet-tdt-0.6b-v3-Q8_0.gguf")]
        if params["timestamps"]:
            command += ["--timestamps"]
    return command, str(ctx.config.base_dir), _engine_env(ctx, spec["model_id"])


def prepare_media(ctx: ToolContext, record: dict, params: dict) -> tuple[list[str], str, dict]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ConfigError("ffmpeg introuvable : requis pour l'extraction vidéo")
    pipeline = ctx.config.base_dir / "adapters" / "media_pipeline.py"
    if not pipeline.exists():
        raise ConfigError(f"pipeline média absent : {pipeline}")

    staging = dict(record)
    staging["output_path"] = str(Path(record["output_path"]).with_name("transcript.json"))
    engine_command, _cwd, env = prepare_stt(ctx, staging, {**params, "input": "{INPUT}"})
    record["output_path"] = staging["output_path"]
    temp_wav = Path(record["output_path"]).with_name("_media_extract.wav")
    command = [
        sys_executable(), str(pipeline),
        "--ffmpeg", ffmpeg, "--source", params["input"],
        "--temp-wav", str(temp_wav),
        "--engine-cmd", json.dumps(engine_command),
        "--txt-out", str(Path(record["output_path"]).with_name("transcript.txt")),
    ]
    return command, str(ctx.config.base_dir), env


def sys_executable() -> str:
    import sys
    return sys.executable


def _submit(ctx: ToolContext, params: dict, prepare: Callable) -> dict:
    job = ctx.jobs.submit("stt:" + params["engine"], params, lambda record: prepare(ctx, record, params))
    return {
        "job_id": job["job_id"], "status": job["status"], "engine": params["engine"],
        "backend": STT_ENGINES[params["engine"]]["backend"],
        "output_path": job["output_path"],
        "note": "résultat complet via get_job ; texte brut dans transcript.txt, métadonnées dans transcript.json",
    }


def transcribe_audio(ctx: ToolContext, args: dict) -> dict:
    path = resolve_input(ctx, args["path"], AUDIO_EXTENSIONS)
    engine = select_engine(ctx, args.get("engine", "auto"))
    params = {"engine": engine, "input": str(path),
              "language": args.get("language", "auto") or "auto",
              "timestamps": bool(args.get("timestamps", False))}
    if params["timestamps"] and not STT_ENGINES[engine]["timestamps"]:
        raise ValueError(f"timestamps non fournis par {engine} ; moteurs qui les fournissent : whisper")
    return _submit(ctx, params, prepare_stt)


def transcribe_media(ctx: ToolContext, args: dict) -> dict:
    path = resolve_input(ctx, args["path"], AUDIO_EXTENSIONS | VIDEO_EXTENSIONS)
    engine = select_engine(ctx, args.get("engine", "auto"))
    params = {"engine": engine, "input": str(path),
              "language": args.get("language", "auto") or "auto",
              "timestamps": bool(args.get("timestamps", False))}
    if params["timestamps"] and not STT_ENGINES[engine]["timestamps"]:
        raise ValueError(f"timestamps non fournis par {engine} ; moteurs qui les fournissent : whisper")
    if path.suffix.lower() in VIDEO_EXTENSIONS:
        params["media"] = "video"
        return _submit(ctx, params, prepare_media)
    params["media"] = "audio"
    return _submit(ctx, params, prepare_stt)


def stt_tools(ctx: ToolContext) -> dict[str, dict]:
    def spec(name, description, handler, properties, required):
        return {"name": name, "description": description, "handler": handler,
                "inputSchema": {"type": "object", "properties": properties, "required": required}}

    return {
        "transcribe_audio": spec(
            "transcribe_audio",
            "Transcrit un fichier audio local en job asynchrone (texte brut intact, "
            "aucune correction LLM). Sélection automatique du moteur si engine=auto.",
            transcribe_audio,
            {
                "path": {"type": "string", "description": "chemin absolu dans une racine autorisée"},
                "engine": {"type": "string", "enum": ["auto", *STT_ENGINES], "default": "auto"},
                "language": {"type": "string", "default": "auto"},
                "timestamps": {"type": "boolean", "default": False},
            },
            ["path"],
        ),
        "transcribe_media": spec(
            "transcribe_media",
            "Transcrit un fichier audio ou vidéo local (extraction FFmpeg des vidéos, "
            "fichier source jamais supprimé).",
            transcribe_media,
            {
                "path": {"type": "string"},
                "engine": {"type": "string", "enum": ["auto", *STT_ENGINES], "default": "auto"},
                "language": {"type": "string", "default": "auto"},
                "timestamps": {"type": "boolean", "default": False},
            },
            ["path"],
        ),
    }
