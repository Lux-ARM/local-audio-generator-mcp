"""Tests de protocole MCP (STDIO et Streamable HTTP) et des outils de diagnostic."""
import json
import subprocess
import sys
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "scripts" / "run_server.py"
sys.path.insert(0, str(ROOT / "src"))

from audio_mcp.config import load as _load_config  # noqa: E402

_LOCAL_CONFIG = _load_config()
LOCAL_REGISTRY = (ROOT / "models" / "registry.json").exists()
_ACE_PYTHON = _LOCAL_CONFIG.engine_path("ace_step", "python")
ACE_READY = _ACE_PYTHON is not None and _ACE_PYTHON.exists()
DIAGNOSTIC_TOOLS = (
    "health_check", "list_engines", "check_engine_status", "check_dependencies",
    "list_models", "get_model_info", "check_model_status", "get_storage_info",
)
GENERATION_TOOLS = ("generate_ace_step", "generate_stable_audio", "get_job", "list_jobs", "cancel_job",
                    "list_tts_voices", "synthesize_speech", "transcribe_audio", "transcribe_media",
                    "recommend_audio_model")


def rpc(process, message):
    process.stdin.write(json.dumps(message) + "\n")
    process.stdin.flush()
    return json.loads(process.stdout.readline())


def call_tool(process, msg_id, name, arguments=None):
    response = rpc(process, {"jsonrpc": "2.0", "id": msg_id, "method": "tools/call",
                            "params": {"name": name, "arguments": arguments or {}}})
    result = response["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        return True, text
    return False, json.loads(text)


class StdioProtocolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proc = subprocess.Popen(
            [sys.executable, str(SERVER)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", cwd=str(ROOT),
        )
        init = rpc(cls.proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                              "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                         "clientInfo": {"name": "unit-test", "version": "1"}}})
        assert init["result"]["serverInfo"]["name"] == "local-audio-mcp", init
        cls.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        cls.proc.stdin.flush()

    @classmethod
    def tearDownClass(cls):
        cls.proc.stdin.close()
        cls.proc.wait(timeout=20)

    def test_01_initialize_metadata(self):
        self.assertEqual(self.proc.poll(), None)

    def test_02_tools_list(self):
        response = rpc(self.proc, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [tool["name"] for tool in response["result"]["tools"]]
        for expected in DIAGNOSTIC_TOOLS + GENERATION_TOOLS:
            self.assertIn(expected, names)
        for tool in response["result"]["tools"]:
            self.assertIn("inputSchema", tool)

    def test_02b_generation_validation_without_job(self):
        # durée hors limites -> erreur explicite, aucun job créé
        is_error, message = call_tool(self.proc, 21, "generate_stable_audio",
                                      {"prompt": "rain", "seconds": 30})
        self.assertTrue(is_error)
        self.assertIn("11.89", message)
        is_error, message = call_tool(self.proc, 22, "generate_ace_step",
                                      {"caption": "piano", "duration": 5})
        self.assertTrue(is_error)
        # job inconnu -> erreur explicite
        is_error, message = call_tool(self.proc, 23, "get_job", {"job_id": "inexistant"})
        self.assertTrue(is_error)

    def test_03_health_check(self):
        is_error, payload = call_tool(self.proc, 3, "health_check")
        self.assertFalse(is_error)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("version", payload)

    def test_04_list_engines(self):
        is_error, payload = call_tool(self.proc, 4, "list_engines")
        self.assertFalse(is_error)
        ids = {engine["id"] for engine in payload["engines"]}
        self.assertEqual(ids, {"ace_step", "stable_audio"})

    def test_05_engine_status(self):
        is_error, payload = call_tool(self.proc, 5, "check_engine_status", {"engine": "ace_step"})
        self.assertFalse(is_error)
        self.assertIn(payload["state"], ("ready", "partial", "missing", "unconfigured"))

    @unittest.skipUnless(LOCAL_REGISTRY, "registre local absent (clone public sans configuration)")
    def test_06_models(self):
        is_error, payload = call_tool(self.proc, 6, "list_models")
        self.assertFalse(is_error)
        self.assertGreaterEqual(len(payload["models"]), 5)
        ids = {model["id"] for model in payload["models"]}
        self.assertIn("stable-audio-open-small", ids)

    @unittest.skipUnless(LOCAL_REGISTRY, "registre local absent (clone public sans configuration)")
    def test_07_model_info_and_status(self):
        is_error, payload = call_tool(self.proc, 7, "get_model_info", {"model_id": "stable-audio-open-small"})
        self.assertFalse(is_error)
        self.assertEqual(payload["id"], "stable-audio-open-small")
        is_error, payload = call_tool(self.proc, 8, "check_model_status", {"model_id": "stable-audio-open-small"})
        self.assertFalse(is_error)
        self.assertEqual(payload["state"], "present")

    def test_08_missing_model_error(self):
        is_error, payload = call_tool(self.proc, 9, "get_model_info", {"model_id": "modele-inexistant"})
        self.assertTrue(is_error)

    def test_09_storage_info(self):
        is_error, payload = call_tool(self.proc, 10, "get_storage_info")
        self.assertFalse(is_error)
        self.assertIn("outputs_root", payload["storage"])

    @unittest.skipUnless(ACE_READY, "environnement ACE-Step non configuré sur cette machine")
    def test_10_dependencies(self):
        is_error, payload = call_tool(self.proc, 11, "check_dependencies", {"engine": "ace_step"})
        self.assertFalse(is_error)
        self.assertIn("ace_step", payload["engines"])
        self.assertIn("torch", payload["engines"]["ace_step"]["packages"])


class HttpTransportTest(unittest.TestCase):
    """Démarre un serveur HTTP temporaire et vérifie initialize + tools/list."""

    @classmethod
    def setUpClass(cls):
        cls.port = 18765
        cls.proc = subprocess.Popen(
            [sys.executable, str(SERVER), "--transport", "http", "--port", str(cls.port)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, cwd=str(ROOT),
        )
        import time
        time.sleep(4)

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=15)

    def _post(self, message):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/mcp",
            data=json.dumps(message).encode(), headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode())

    def test_http_initialize_and_tools(self):
        init = self._post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                           "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                      "clientInfo": {"name": "http-test", "version": "1"}}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "local-audio-mcp")
        tools = self._post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [tool["name"] for tool in tools["result"]["tools"]]
        self.assertIn("health_check", names)

    def test_http_get_not_supported(self):
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}/mcp", method="GET")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request, timeout=20)
        self.assertEqual(caught.exception.code, 405)


if __name__ == "__main__":
    unittest.main()
