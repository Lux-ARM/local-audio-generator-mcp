"""Adaptateurs des moteurs audio : construction des commandes et outils de génération.

Chaque moteur tourne dans son propre environnement Python (jamais fusionné) :
- ACE-Step  : env-music, avec le dépôt ACE-Step ajouté à PYTHONPATH du seul processus enfant ;
- Stable Audio : env-sfx, avec le checkout stable-audio-tools inséré dans sys.path
  par le runner (aucun PYTHONPATH global).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

from .config import Config, ConfigError
from .jobs import JobManager
from .models import RegistryError
from . import tts as tts_catalog
from .tools import ToolContext

#: Limite native mesurée de Stable Audio Open Small : 524 288 trames à 44 100 Hz.
MAX_STABLE_AUDIO_SECONDS = 11.89

ACE_MODES = ("int8", "python")


def _runner(config: Config, engine: str, filename: str) -> Path:
    return config.base_dir / "adapters" / engine / filename


def _require(config: Config, engine: str, key: str) -> Path:
    path = config.engine_path(engine, key, required=True)
    assert path is not None
    if not path.exists():
        raise ConfigError(f"chemin introuvable pour engines.{engine}.{key} : {path}")
    return path


def _base_env() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


# ------------------------------------------------------------------ commandes
def prepare_ace_step(config: Config, record: dict, params: dict) -> tuple[list[str], str, dict]:
    python = _require(config, "ace_step", "python")
    repo = _require(config, "ace_step", "repo")
    checkpoints = _require(config, "ace_step", "checkpoints")
    runner = _runner(config, "ace_step", "runner_generate.py")
    if not runner.exists():
        raise ConfigError(f"runner absent : {runner}")
    command = [
        str(python), str(runner), "--mode", params["mode"],
        "--checkpoints", str(checkpoints), "--out", record["output_path"],
        "--caption", params["caption"], "--duration", str(params["duration"]),
        "--seed", str(params["seed"]), "--steps", str(params["steps"]),
        "--guidance", str(params["guidance"]), "--shift", str(params["shift"]),
    ]
    if params["mode"] == "int8":
        command += ["--int8-checkpoint", str(_require(config, "ace_step", "int8_checkpoint"))]
    if params["instrumental"]:
        command += ["--instrumental"]
    else:
        command += ["--lyrics", params["lyrics"], "--vocal-language", params["vocal_language"]]
    env = _base_env()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(repo) + (os.pathsep + existing if existing else "")
    return command, str(config.base_dir), env


def prepare_stable_audio(config: Config, record: dict, params: dict) -> tuple[list[str], str, dict]:
    python = _require(config, "stable_audio", "python")
    tools_repo = _require(config, "stable_audio", "tools_repo")
    model_dir = _require(config, "stable_audio", "model_dir")
    runner = _runner(config, "stable_audio", "runner_generate.py")
    if not runner.exists():
        raise ConfigError(f"runner absent : {runner}")
    command = [
        str(python), str(runner),
        "--model-dir", str(model_dir), "--tools-repo", str(tools_repo),
        "--out", record["output_path"], "--prompt", params["prompt"],
        "--seconds", str(params["seconds"]), "--steps", str(params["steps"]),
        "--cfg", str(params["cfg"]), "--seed", str(params["seed"]),
    ]
    env = _base_env()
    # Le cache HF local contient déjà t5-base : forcer le mode hors-ligne
    # interdit tout téléchargement pendant la génération.
    hf_cache = config.engine_path("stable_audio", "hf_cache")
    if hf_cache is not None:
        env["HF_HOME"] = str(hf_cache)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    return command, str(config.base_dir), env


# --------------------------------------------------------------------- outils
def generate_ace_step(ctx: ToolContext, args: dict) -> dict:
    mode = args.get("mode", "int8")
    if mode not in ACE_MODES:
        raise ValueError(f"mode invalide : {mode} (attendu : {', '.join(ACE_MODES)})")
    duration = float(args.get("duration", 30.0))
    if not 10.0 <= duration <= 600.0:
        raise ValueError(f"durée {duration} s hors plage supportée [10, 600] s")
    instrumental = bool(args.get("instrumental", False))
    lyrics = args.get("lyrics", "") or ""
    if not instrumental and not lyrics.strip():
        raise ValueError("lyrics requis si instrumental=false")
    params = {
        "mode": mode, "caption": args["caption"], "lyrics": lyrics,
        "instrumental": instrumental, "duration": duration,
        "seed": int(args.get("seed", 42)), "steps": int(args.get("steps", 8)),
        "guidance": float(args.get("guidance", 7.0)), "shift": float(args.get("shift", 3.0)),
        "vocal_language": args.get("vocal_language", "en"),
    }
    # vérification préalable des dépendances du mode (échec explicite, sans job)
    _require(ctx.config, "ace_step", "python")
    _require(ctx.config, "ace_step", "repo")
    _require(ctx.config, "ace_step", "checkpoints")
    if mode == "int8":
        _require(ctx.config, "ace_step", "int8_checkpoint")
    return ctx.jobs.submit("ace_step", params, lambda record: prepare_ace_step(ctx.config, record, params))


def generate_stable_audio(ctx: ToolContext, args: dict) -> dict:
    seconds = float(args.get("seconds", 8.0))
    if seconds <= 0 or seconds > MAX_STABLE_AUDIO_SECONDS:
        raise ValueError(
            f"durée {seconds} s hors limite : Stable Audio Open Small produit au maximum "
            f"{MAX_STABLE_AUDIO_SECONDS} s (524288 trames à 44100 Hz)")
    params = {
        "prompt": args["prompt"], "seconds": seconds,
        "steps": int(args.get("steps", 8)), "cfg": float(args.get("cfg", 1.0)),
        "seed": int(args.get("seed", 42)),
    }
    _require(ctx.config, "stable_audio", "python")
    _require(ctx.config, "stable_audio", "tools_repo")
    _require(ctx.config, "stable_audio", "model_dir")
    return ctx.jobs.submit("stable_audio", params, lambda record: prepare_stable_audio(ctx.config, record, params))


def _hf_cache_for(ctx: ToolContext, model_id: str):
    """Déduit HF_HOME du chemin local du modèle (…/hub/models--X/snapshots/rév)."""
    if ctx.registry is None:
        return None
    try:
        entry = ctx.registry.get(model_id)
    except RegistryError:
        return None
    local = ctx.registry.local_path(entry)
    hub = local.parents[2] if len(local.parents) > 2 else None
    return hub.parent if hub is not None and hub.name.lower() == "hub" else None


def _tts_env(ctx: ToolContext, model_id: str) -> dict:
    env = _base_env()
    cache = _hf_cache_for(ctx, model_id)
    if cache is not None:
        env["HF_HOME"] = str(cache)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
    return env


def prepare_kokoro(config: Config, record: dict, params: dict) -> tuple[list[str], str, dict]:
    python = _require(config, "kokoro_tts", "python")
    runner = _runner(config, "kokoro", "runner_generate.py")
    if not runner.exists():
        raise ConfigError(f"runner absent : {runner}")
    command = [str(python), str(runner), "--voice", params["voice"],
               "--speed", str(params["speed"]), "--text", params["text"],
               "--out", record["output_path"]]
    return command, str(config.base_dir), params["env"]


def prepare_reverb(config: Config, record: dict, params: dict) -> tuple[list[str], str, dict]:
    python = _require(config, "reverb_tts", "python")
    runner = _runner(config, "reverb", "runner_generate.py")
    if not runner.exists():
        raise ConfigError(f"runner absent : {runner}")
    command = [str(python), str(runner), "--model-dir", params["model_dir"],
               "--voice", params["voice"], "--text", params["text"],
               "--language", params["language"], "--variant", "int8",
               "--out", record["output_path"]]
    return command, str(config.base_dir), params["env"]


def list_tts_voices(ctx: ToolContext, args: dict) -> dict:
    return tts_catalog.list_voices(ctx, engine=args.get("engine"), language=args.get("language"),
                                   voice_type=args.get("voice_type"))


def synthesize_speech(ctx: ToolContext, args: dict) -> dict:
    engine = args["engine"]
    text = (args.get("text") or "").strip()
    if not text:
        raise ValueError("texte vide")
    if len(text) > 2000:
        raise ValueError(f"texte trop long : {len(text)} caractères (max 2000)")

    requested = {key: args.get(key) for key in ("speed", "style", "whisper") if args.get(key) is not None}
    accepted, refused = tts_catalog.validate_controls(engine, requested)
    if refused:
        raise ValueError(json.dumps({
            "message": "contrôles non supportés : rien n'a été ignoré silencieusement",
            "refused": refused,
        }, ensure_ascii=False))

    if engine == "qwen3_tts":
        raise ValueError("Qwen3-TTS reste expérimental (RTF 16-32) : utiliser kokoro ou reverb pour l'instant")
    if engine not in ("kokoro", "reverb"):
        raise ValueError(f"moteur TTS inconnu : {engine} (kokoro, reverb, qwen3_tts)")

    catalogue = {v["voice_id"]: v for v in tts_catalog.all_voices(ctx) if v["engine"] == engine}
    voice = args.get("voice") or ("af_heart" if engine == "kokoro" else "en_female_narrator")
    if voice not in catalogue:
        raise ValueError(f"voix inconnue {voice!r} pour {engine} ; exemples : {sorted(catalogue)[:8]}")
    entry = catalogue[voice]

    language = args.get("language") or entry["language"].split("-")[0]
    params = {"engine": engine, "voice": voice, "text": text, "language": language,
              "speed": float(accepted.get("speed", 1.0))}
    if engine == "kokoro":
        params["env"] = _tts_env(ctx, "kokoro-82m")
        prepare = lambda record: prepare_kokoro(ctx.config, record, params)  # noqa: E731
    else:
        if ctx.registry is None:
            raise ValueError("registre absent : Reverb-TTS introuvable")
        model_dir = ctx.registry.local_path(ctx.registry.get("reverb-tts"))
        if not model_dir.exists():
            raise ValueError(f"modèle Reverb-TTS absent : {model_dir}")
        params["model_dir"] = str(model_dir)
        params["env"] = _tts_env(ctx, "reverb-tts")
        prepare = lambda record: prepare_reverb(ctx.config, record, params)  # noqa: E731
    return ctx.jobs.submit(engine, params, prepare)


def get_job(ctx: ToolContext, args: dict) -> dict:
    record = ctx.jobs.get(args["job_id"])
    if record is None:
        raise ValueError(f"job inconnu : {args['job_id']}")
    return record


def list_jobs(ctx: ToolContext, args: dict) -> dict:
    return {"jobs": ctx.jobs.list(limit=int(args.get("limit", 50)))}


def cancel_job(ctx: ToolContext, args: dict) -> dict:
    try:
        return ctx.jobs.cancel(args["job_id"])
    except KeyError as exc:
        raise ValueError(str(exc)) from exc


def generation_tools(ctx: ToolContext) -> dict[str, dict]:
    """Spécifications des outils de génération et de suivi de jobs."""

    def spec(name: str, description: str, handler: Callable, properties: dict,
             required: list[str] | None = None) -> dict:
        return {"name": name, "description": description, "handler": handler,
                "inputSchema": {"type": "object", "properties": properties, "required": required or []}}

    return {
        "generate_ace_step": spec(
            "generate_ace_step",
            "Lance une génération ACE-Step (instrumentale ou vocale) en job asynchrone. "
            "Mode int8 = checkpoint préquantifié ; mode python = installation de référence.",
            generate_ace_step,
            {
                "caption": {"type": "string", "description": "description musicale"},
                "lyrics": {"type": "string", "description": "paroles (si instrumental=false)"},
                "instrumental": {"type": "boolean", "default": False},
                "duration": {"type": "number", "minimum": 10, "maximum": 600, "default": 30},
                "seed": {"type": "integer", "default": 42},
                "steps": {"type": "integer", "default": 8},
                "guidance": {"type": "number", "default": 7.0},
                "shift": {"type": "number", "default": 3.0},
                "vocal_language": {"type": "string", "default": "en"},
                "mode": {"type": "string", "enum": list(ACE_MODES), "default": "int8"},
            },
            ["caption"],
        ),
        "generate_stable_audio": spec(
            "generate_stable_audio",
            f"Lance une génération Stable Audio Open Small (SFX/ambiance/musique courte, "
            f"max {MAX_STABLE_AUDIO_SECONDS} s) en job asynchrone.",
            generate_stable_audio,
            {
                "prompt": {"type": "string"},
                "seconds": {"type": "number", "minimum": 0.1, "maximum": MAX_STABLE_AUDIO_SECONDS, "default": 8.0},
                "steps": {"type": "integer", "default": 8},
                "cfg": {"type": "number", "default": 1.0},
                "seed": {"type": "integer", "default": 42},
            },
            ["prompt"],
        ),
        "get_job": spec("get_job", "État et métadonnées d'un job.", get_job,
                        {"job_id": {"type": "string"}}, ["job_id"]),
        "list_jobs": spec("list_jobs", "Derniers jobs (toutes productions consultables).", list_jobs,
                          {"limit": {"type": "integer", "default": 50}}),
        "cancel_job": spec("cancel_job", "Annule un job en file ou en cours.", cancel_job,
                           {"job_id": {"type": "string"}}, ["job_id"]),
        "list_tts_voices": spec(
            "list_tts_voices",
            "Catalogue vocal TTS découvert localement (Kokoro, Reverb, Qwen3-TTS) avec "
            "contrôles réellement supportés, langues testées et licences.",
            list_tts_voices,
            {"engine": {"type": "string", "enum": ["kokoro", "reverb", "qwen3_tts"]},
             "language": {"type": "string"},
             "voice_type": {"type": "string"}},
            [],
        ),
        "synthesize_speech": spec(
            "synthesize_speech",
            "Lance une synthèse vocale en job asynchrone. Les contrôles non supportés "
            "sont refusés explicitement (jamais ignorés).",
            synthesize_speech,
            {
                "text": {"type": "string", "maxLength": 2000},
                "engine": {"type": "string", "enum": ["kokoro", "reverb", "qwen3_tts"]},
                "voice": {"type": "string"},
                "language": {"type": "string"},
                "speed": {"type": "number", "minimum": 0.5, "maximum": 2.0},
            },
            ["text", "engine"],
        ),
    }
