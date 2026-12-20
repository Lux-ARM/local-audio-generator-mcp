"""Configuration centrale du serveur Local Audio MCP.

Ordre de résolution : défauts dérivés de l'emplacement du code -> fichier
JSON de configuration -> variables d'environnement documentées.
Aucun chemin propre à une machine n'est codé dans ce module : les chemins des
moteurs viennent du fichier de configuration ou de l'environnement.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

ENV_CONFIG = "AUDIO_MCP_CONFIG"
ENV_ROOT = "AUDIO_MCP_ROOT"

#: Variables d'environnement documentées (cf. docs/CONFIGURATION.md).
ENV_OVERRIDES = {
    "AUDIO_MCP_MODELS_ROOT": ("storage", "models_root"),
    "AUDIO_MCP_OUTPUTS_ROOT": ("storage", "outputs_root"),
    "AUDIO_MCP_JOBS_ROOT": ("storage", "jobs_root"),
    "AUDIO_MCP_LOGS_ROOT": ("storage", "logs_root"),
    "AUDIO_MCP_DOWNLOADS_ROOT": ("storage", "downloads_root"),
    "AUDIO_MCP_ACE_PYTHON": ("engines", "ace_step", "python"),
    "AUDIO_MCP_ACE_REPO": ("engines", "ace_step", "repo"),
    "AUDIO_MCP_ACE_CHECKPOINTS": ("engines", "ace_step", "checkpoints"),
    "AUDIO_MCP_ACE_INT8_CKPT": ("engines", "ace_step", "int8_checkpoint"),
    "AUDIO_MCP_SAOS_PYTHON": ("engines", "stable_audio", "python"),
    "AUDIO_MCP_SAOS_REPO": ("engines", "stable_audio", "tools_repo"),
    "AUDIO_MCP_SAOS_MODEL": ("engines", "stable_audio", "model_dir"),
    "AUDIO_MCP_SAOS_HF_CACHE": ("engines", "stable_audio", "hf_cache"),
    "AUDIO_MCP_KOKORO_PYTHON": ("engines", "kokoro_tts", "python"),
    "AUDIO_MCP_REVERB_PYTHON": ("engines", "reverb_tts", "python"),
    "AUDIO_MCP_STT_QWEN_PYTHON": ("engines", "stt_qwen3_asr", "python"),
    "AUDIO_MCP_STT_WHISPER_PYTHON": ("engines", "stt_whisper", "python"),
    "AUDIO_MCP_STT_WHISTLE_PYTHON": ("engines", "stt_whistle", "python"),
    "AUDIO_MCP_STT_PARAKEET_PYTHON": ("engines", "stt_parakeet", "python"),
}

DEFAULT_STORAGE = {
    "models_root": "models",
    "outputs_root": "outputs/audio",
    "jobs_root": "jobs",
    "logs_root": "logs",
    "downloads_root": "downloads",
}


class ConfigError(RuntimeError):
    """Configuration invalide ou chemin introuvable."""


def server_dir() -> Path:
    """Répertoire racine du projet audio-mcp (déduit de l'emplacement du code)."""
    return Path(__file__).resolve().parents[2]


def _deep_set(data: dict, keys: tuple[str, ...], value: Any) -> None:
    node = data
    for key in keys[:-1]:
        node = node.setdefault(key, {})
    node[keys[-1]] = value


class Config:
    """Configuration validée du serveur."""

    def __init__(self, data: dict, base_dir: Path, source: str):
        self.data = data
        self.base_dir = base_dir
        self.source = source
        root = data.get("root")
        self.root = Path(root).expanduser().resolve() if root else base_dir.parents[1].resolve()
        self.storage = {
            name: self.resolve_path(value)
            for name, value in data.get("storage", DEFAULT_STORAGE).items()
        }
        self.engines: dict[str, dict[str, str]] = data.get("engines", {})
        self.limits: dict[str, Any] = data.get("limits", {})
        self.input_roots: list[Path] = [
            self.resolve_path(value)
            for value in data.get("input_roots", ["outputs/audio", "downloads"])
        ]

    def resolve_path(self, value: str) -> Path:
        """Résout une valeur : variables d'environnement puis racine si relatif."""
        text = os.path.expandvars(str(value))
        path = Path(text)
        if not path.is_absolute():
            path = self.root / path
        return path

    def storage_path(self, name: str) -> Path:
        if name not in self.storage:
            raise ConfigError(f"stockage non configuré : {name}")
        return self.storage[name]

    def engine_path(self, engine: str, key: str, required: bool = False) -> Path | None:
        value = self.engines.get(engine, {}).get(key)
        if value in (None, ""):
            if required:
                raise ConfigError(f"chemin non configuré : engines.{engine}.{key}")
            return None
        return self.resolve_path(value)

    def validate(self) -> dict[str, dict[str, Any]]:
        """Vérifie l'existence de chaque chemin configuré (sans rien créer)."""
        report: dict[str, dict[str, Any]] = {}
        for name, path in self.storage.items():
            report[f"storage.{name}"] = {"path": str(path), "exists": path.exists()}
        for engine, values in self.engines.items():
            for key, value in values.items():
                path = self.resolve_path(value)
                report[f"engines.{engine}.{key}"] = {"path": str(path), "exists": path.exists()}
        return report


def load(base_dir: Path | None = None) -> Config:
    """Charge la configuration (défauts + fichier + environnement)."""
    base = (base_dir or server_dir()).resolve()
    data: dict[str, Any] = {"storage": dict(DEFAULT_STORAGE)}
    config_file = Path(os.environ.get(ENV_CONFIG) or base / "config" / "audio-mcp.json")
    source = "defaults"
    if config_file.exists():
        with open(config_file, encoding="utf-8-sig") as handle:
            loaded = json.load(handle)
        for key, value in loaded.items():
            if isinstance(value, dict) and isinstance(data.get(key), dict):
                data[key].update(value)
            else:
                data[key] = value
        source = str(config_file)
    if os.environ.get(ENV_ROOT):
        data["root"] = os.environ[ENV_ROOT]
    for env_name, keys in ENV_OVERRIDES.items():
        if os.environ.get(env_name):
            _deep_set(data, keys, os.environ[env_name])
    return Config(data, base, source)
