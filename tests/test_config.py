"""Tests de configuration et de registre : résolution des chemins, portabilité."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from audio_mcp.config import DEFAULT_STORAGE, ENV_ROOT, Config, load  # noqa: E402
from audio_mcp.models import ModelRegistry  # noqa: E402


class ConfigTest(unittest.TestCase):
    def test_default_root_derived_from_code_location(self):
        saved = os.environ.pop(ENV_ROOT, None)
        try:
            config = load()
            self.assertEqual(config.root, ROOT.parents[1].resolve())
            for key in DEFAULT_STORAGE:
                self.assertIn(key, config.storage)
        finally:
            if saved is not None:
                os.environ[ENV_ROOT] = saved

    def test_environment_override(self):
        os.environ[ENV_ROOT] = r"C:\AUDIT_TMP_ROOT"
        try:
            config = load()
            self.assertEqual(str(config.root).lower(), r"c:\audit_tmp_root".lower())
            self.assertEqual(config.storage_path("outputs_root"),
                             Path(r"C:\AUDIT_TMP_ROOT\outputs\audio"))
        finally:
            del os.environ[ENV_ROOT]

    def test_unconfigured_engine_path_raises(self):
        config = Config({"storage": dict(DEFAULT_STORAGE)}, ROOT, "test")
        with self.assertRaises(Exception):
            config.engine_path("ace_step", "python", required=True)
        self.assertIsNone(config.engine_path("ace_step", "python"))

    def test_validate_reports_paths(self):
        report = load().validate()
        self.assertIn("storage.outputs_root", report)
        self.assertIn("exists", report["storage.outputs_root"])


@unittest.skipUnless((ROOT / "models" / "registry.json").exists(),
                     "registre local absent (clone public sans configuration)")
class RegistryTest(unittest.TestCase):
    def test_registry_schema_and_entries(self):
        registry = ModelRegistry(load())
        self.assertGreaterEqual(len(registry.entries), 5)
        required = ("id", "name", "description", "engine", "version", "capabilities",
                    "source", "files", "license", "dependencies", "local_path", "status")
        for entry in registry.entries:
            for field in required:
                self.assertIn(field, entry, f"{entry.get('id')} : champ {field} manquant")
            self.assertIn("download_url", entry)

    def test_registry_check_real_state(self):
        registry = ModelRegistry(load())
        state = registry.check("stable-audio-open-small")
        if not state["root_exists"]:
            self.skipTest("modèle absent sur cette machine")
        self.assertEqual(state["state"], "present")

    def test_unknown_model(self):
        registry = ModelRegistry(load())
        with self.assertRaises(Exception):
            registry.get("modele-inexistant")


if __name__ == "__main__":
    unittest.main()
