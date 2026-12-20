"""Registre déclaratif des modèles audio et vérification de leur présence."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import Config


class RegistryError(RuntimeError):
    """Registre absent ou entrée inconnue."""


class ModelRegistry:
    """Charge ``models/registry.json`` et vérifie l'état local des modèles."""

    def __init__(self, config: Config, registry_file: Path | None = None):
        self.config = config
        self.registry_file = registry_file or config.base_dir / "models" / "registry.json"
        if not self.registry_file.exists():
            raise RegistryError(f"registre introuvable : {self.registry_file}")
        with open(self.registry_file, encoding="utf-8-sig") as handle:
            data = json.load(handle)
        self.entries: list[dict[str, Any]] = data.get("models", [])
        self.by_id = {entry["id"]: entry for entry in self.entries}

    def list(self) -> list[dict[str, Any]]:
        return [self.summary(entry) for entry in self.entries]

    def get(self, model_id: str) -> dict[str, Any]:
        if model_id not in self.by_id:
            raise RegistryError(f"modèle inconnu : {model_id}")
        return self.by_id[model_id]

    def info(self, model_id: str) -> dict[str, Any]:
        entry = self.get(model_id)
        return {**entry, "local_state": self.check(model_id)}

    def summary(self, entry: dict[str, Any]) -> dict[str, Any]:
        state = self.check(entry["id"])
        return {
            "id": entry["id"], "name": entry["name"], "engine": entry["engine"],
            "capabilities": entry.get("capabilities", []),
            "license": entry.get("license"),
            "expected_size": sum(f.get("size", 0) for f in entry.get("files", [])),
            "local_path": str(self.local_path(entry)),
            "state": state["state"],
        }

    def local_path(self, entry: dict[str, Any]) -> Path:
        return self.config.resolve_path(entry["local_path"])

    def check(self, model_id: str) -> dict[str, Any]:
        entry = self.get(model_id)
        root = self.local_path(entry)
        files = []
        for item in entry.get("files", []):
            path = root / item["name"]
            actual = path.stat().st_size if path.is_file() else None
            expected = item.get("size")
            files.append({
                "name": item["name"], "path": str(path),
                "expected": expected, "actual": actual,
                "ok": actual is not None and (expected is None or actual == expected),
            })
        ok_count = sum(1 for f in files if f["ok"])
        if not files:
            state = "present" if root.exists() else "missing"
        else:
            state = "present" if ok_count == len(files) else ("partial" if ok_count else "missing")
        return {
            "model_id": model_id, "root": str(root), "root_exists": root.exists(),
            "state": state, "files_ok": ok_count, "files_total": len(files), "files": files,
            "expected_bytes": sum(f["expected"] or 0 for f in files),
            "actual_bytes": sum(f["actual"] or 0 for f in files),
        }
