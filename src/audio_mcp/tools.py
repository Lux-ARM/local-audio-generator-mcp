"""Outils MCP du serveur Local Audio - tous utilisables sans charger de modèle."""
from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .config import Config
from .jobs import JobManager, available_ram_mib
from .models import ModelRegistry

ENGINE_DEFINITIONS: dict[str, dict[str, Any]] = {
    "ace_step": {
        "description": "ACE-Step 1.5 (Python de référence ou DiT INT8 préquantifié) via env-music.",
        "capabilities": ["music", "instrumental", "vocal"],
        "required": ["python", "repo", "checkpoints"],
        "optional": ["int8_checkpoint"],
    },
    "stable_audio": {
        "description": "Stable Audio Open Small (SFX, ambiances, musiques courtes <= 11,89 s).",
        "capabilities": ["sfx", "ambience", "short_music"],
        "required": ["python", "tools_repo", "model_dir"],
        "optional": [],
    },
}

ENGINE_PACKAGES = {
    "ace_step": ["torch", "transformers", "torchao", "soundfile"],
    "stable_audio": ["torch", "transformers", "soundfile"],
}


class ToolContext:
    """Dépendances partagées par les outils."""

    def __init__(self, config: Config, registry: ModelRegistry | None, jobs: JobManager):
        self.config = config
        self.registry = registry
        self.jobs = jobs
        self.started = time.time()
        self.adapters: dict[str, Any] = {}


# --------------------------------------------------------------------- outils
def health_check(ctx: ToolContext, args: dict) -> dict:
    return {
        "status": "ok", "server": "local-audio-mcp", "version": __version__,
        "uptime_s": round(time.time() - ctx.started, 1),
        "root": str(ctx.config.root), "config_source": ctx.config.source,
        "ram_available_mib": available_ram_mib(),
        "models_registered": len(ctx.registry.entries) if ctx.registry else 0,
        "jobs_known": len(ctx.jobs.jobs),
        "transports": ["stdio", "http"],
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def list_engines(ctx: ToolContext, args: dict) -> dict:
    engines = []
    for engine, spec in ENGINE_DEFINITIONS.items():
        paths = {key: ctx.config.engine_path(engine, key) for key in spec["required"] + spec["optional"]}
        configured = all(value is not None for value in paths.values() if value is not None) and any(paths.values())
        ready = all(paths[key] is not None and paths[key].exists() for key in spec["required"])
        engines.append({
            "id": engine, "description": spec["description"],
            "capabilities": spec["capabilities"], "configured": bool(configured), "ready": bool(ready),
        })
    return {"engines": engines}


def check_engine_status(ctx: ToolContext, args: dict) -> dict:
    engine = args["engine"]
    if engine not in ENGINE_DEFINITIONS:
        raise ValueError(f"moteur inconnu : {engine}")
    spec = ENGINE_DEFINITIONS[engine]
    paths = {}
    for key in spec["required"] + spec["optional"]:
        path = ctx.config.engine_path(engine, key)
        paths[key] = {
            "path": str(path) if path else None,
            "exists": bool(path and path.exists()),
            "required": key in spec["required"],
        }
    required_ok = all(paths[key]["exists"] for key in spec["required"])
    optional_ok = [key for key in spec["optional"] if paths[key]["exists"]]
    any_exists = any(entry["exists"] for entry in paths.values())
    any_configured = any(entry["path"] for entry in paths.values())
    if required_ok:
        state = "ready"
    elif any_exists:
        state = "partial"
    elif any_configured:
        state = "missing"
    else:
        state = "unconfigured"
    return {"engine": engine, "state": state, "paths": paths, "optional_present": optional_ok}


def check_dependencies(ctx: ToolContext, args: dict) -> dict:
    engines = [args["engine"]] if args.get("engine") else list(ENGINE_DEFINITIONS)
    report = {}
    for engine in engines:
        python = ctx.config.engine_path(engine, "python")
        packages = ENGINE_PACKAGES.get(engine, [])
        entry: dict[str, Any] = {"python": str(python) if python else None, "packages": {}}
        if python is None or not python.exists():
            entry["error"] = "interpréteur Python du moteur non configuré ou absent"
            report[engine] = entry
            continue
        probe = (
            "import importlib.metadata as md, json\n"
            "ds = {d.metadata['Name'].lower(): d.version for d in md.distributions()}\n"
            f"print(json.dumps({{k: ds.get(k) for k in {packages!r}}}))\n"
        )
        try:
            out = subprocess.run([str(python), "-c", probe], capture_output=True, text=True, timeout=120)
            entry["packages"] = json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else {}
            entry["returncode"] = out.returncode
            if out.returncode != 0:
                entry["error"] = (out.stderr or "").strip()[-400:]
            entry["all_present"] = all(entry["packages"].values())
        except subprocess.TimeoutExpired:
            entry["error"] = "délai dépassé lors du contrôle des dépendances"
        if engine == "stable_audio":
            repo = ctx.config.engine_path(engine, "tools_repo")
            entry["stable_audio_tools"] = _probe_stable_audio_tools(python, repo)
        report[engine] = entry
    return {"engines": report}


def _probe_stable_audio_tools(python: Path, repo: Path | None) -> dict:
    if repo is None:
        return {"importable": False, "error": "tools_repo non configuré"}
    probe = (
        "import sys, json\n"
        f"sys.path.insert(0, r'{repo}')\n"
        "try:\n"
        "    import stable_audio_tools\n"
        "    print(json.dumps({'importable': True, 'path': stable_audio_tools.__file__}))\n"
        "except Exception as exc:\n"
        "    print(json.dumps({'importable': False, 'error': f'{type(exc).__name__}: {exc}'}))\n"
    )
    try:
        out = subprocess.run([str(python), "-c", probe], capture_output=True, text=True, timeout=180)
        return json.loads(out.stdout.strip().splitlines()[-1]) if out.stdout.strip() else {"importable": False, "error": out.stderr[-300:]}
    except subprocess.TimeoutExpired:
        return {"importable": False, "error": "délai dépassé"}


def list_models(ctx: ToolContext, args: dict) -> dict:
    if ctx.registry is None:
        return {"models": [], "error": "registre absent"}
    return {"models": ctx.registry.list()}


def get_model_info(ctx: ToolContext, args: dict) -> dict:
    if ctx.registry is None:
        raise ValueError("registre absent")
    return ctx.registry.info(args["model_id"])


def check_model_status(ctx: ToolContext, args: dict) -> dict:
    if ctx.registry is None:
        raise ValueError("registre absent")
    if args.get("model_id"):
        return ctx.registry.check(args["model_id"])
    return {"models": [ctx.registry.check(entry["id"]) for entry in ctx.registry.entries]}


def get_storage_info(ctx: ToolContext, args: dict) -> dict:
    roots = {}
    for name, path in ctx.config.storage.items():
        entry: dict[str, Any] = {"path": str(path), "exists": path.exists()}
        if path.exists():
            usage = shutil.disk_usage(str(path))
            entry.update({
                "size_gib": round(_dir_size(path) / 1024**3, 3),
                "disk_free_gib": round(usage.free / 1024**3, 2),
                "disk_total_gib": round(usage.total / 1024**3, 2),
            })
        roots[name] = entry
    return {"root": str(ctx.config.root), "storage": roots}


def _dir_size(path: Path) -> int:
    total = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            for item in current.iterdir():
                if item.is_symlink() or (hasattr(item, "is_junction") and item.is_junction()):
                    continue
                if item.is_dir():
                    stack.append(item)
                elif item.is_file():
                    total += item.stat().st_size
        except OSError:
            continue
    return total


# ------------------------------------------------------------------ registre
ToolSpec = dict[str, Any]


def _spec(name: str, description: str, handler: Callable, properties: dict | None = None,
          required: list[str] | None = None) -> ToolSpec:
    return {
        "name": name, "description": description, "handler": handler,
        "inputSchema": {"type": "object", "properties": properties or {}, "required": required or []},
    }


def build_tools(ctx: ToolContext) -> dict[str, ToolSpec]:
    specs = [
        _spec("health_check", "État du serveur : version, uptime, RAM disponible, racine configurée.", health_check),
        _spec("list_engines", "Liste les moteurs audio configurés et leur disponibilité.", list_engines),
        _spec("check_engine_status", "Vérifie les chemins d'un moteur (runtime, dépôt, poids).", check_engine_status,
              {"engine": {"type": "string", "enum": sorted(ENGINE_DEFINITIONS)}}, ["engine"]),
        _spec("check_dependencies", "Vérifie les paquets Python et l'import de stable_audio_tools.", check_dependencies,
              {"engine": {"type": "string", "enum": sorted(ENGINE_DEFINITIONS)}}),
        _spec("list_models", "Liste les modèles du registre avec leur état local.", list_models),
        _spec("get_model_info", "Détails d'un modèle du registre.", get_model_info,
              {"model_id": {"type": "string"}}, ["model_id"]),
        _spec("check_model_status", "Présence et tailles réelles des fichiers d'un (ou tous les) modèle(s).", check_model_status,
              {"model_id": {"type": "string"}}),
        _spec("get_storage_info", "Tailles des racines de stockage et espace disque libre.", get_storage_info),
    ]
    from .adapters import generation_tools  # import local : évite le cycle tools <-> adapters
    from .stt import stt_tools
    from .recommend import recommend_tools
    specs += list(generation_tools(ctx).values())
    specs += list(stt_tools(ctx).values())
    specs += list(recommend_tools(ctx).values())
    return {spec["name"]: spec for spec in specs}
