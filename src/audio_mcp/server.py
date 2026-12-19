"""Noyau du serveur MCP Local Audio : protocole JSON-RPC et transports.

Implémentation sans dépendance du sous-ensemble MCP utilisé :
initialize, ping, tools/list, tools/call, notifications.
Transports : STDIO (défaut) et Streamable HTTP (mode sans état, réponses JSON).
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import __version__
from .config import Config
from .jobs import JobManager
from .models import ModelRegistry, RegistryError
from .tools import ToolContext, build_tools

PROTOCOL_VERSION = "2025-06-18"
SUPPORTED_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

INSTRUCTIONS = (
    "Serveur MCP audio local : diagnostic des moteurs ACE-Step et Stable Audio, "
    "registre des modèles, jobs de génération. Fonctionne sans aucun modèle chargé."
)


class JsonRpcError(Exception):
    def __init__(self, code: int, message: str):
        self.code = code
        super().__init__(message)


class AudioMcpServer:
    """Dispatch JSON-RPC indépendant du transport."""

    def __init__(self, config: Config):
        self.config = config
        registry = None
        try:
            registry = ModelRegistry(config)
        except RegistryError:
            registry = None
        self.jobs = JobManager(config)
        self.ctx = ToolContext(config, registry, self.jobs)
        self.tools = build_tools(self.ctx)

    # ------------------------------------------------------------- protocole
    def dispatch(self, message: dict[str, Any]) -> dict[str, Any] | None:
        method = message.get("method")
        msg_id = message.get("id")
        has_id = "id" in message
        try:
            if method == "initialize":
                requested = (message.get("params") or {}).get("protocolVersion")
                version = requested if requested in SUPPORTED_VERSIONS else PROTOCOL_VERSION
                return self._result(msg_id, {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "local-audio-mcp", "version": __version__},
                    "instructions": INSTRUCTIONS,
                })
            if method in ("notifications/initialized", "notifications/cancelled"):
                return None
            if method == "ping":
                return self._result(msg_id, {})
            if method == "tools/list":
                return self._result(msg_id, {"tools": [
                    {"name": spec["name"], "description": spec["description"],
                     "inputSchema": spec["inputSchema"]}
                    for spec in self.tools.values()
                ]})
            if method == "tools/call":
                params = message.get("params") or {}
                name = params.get("name")
                arguments = params.get("arguments") or {}
                if name not in self.tools:
                    raise JsonRpcError(-32602, f"outil inconnu : {name}")
                try:
                    result = self.tools[name]["handler"](self.ctx, arguments)
                    text = json.dumps(result, ensure_ascii=False, indent=2)
                    return self._result(msg_id, {"content": [{"type": "text", "text": text}], "isError": False})
                except (ValueError, KeyError, RegistryError) as exc:
                    return self._result(msg_id, {"content": [
                        {"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
                except Exception as exc:  # noqa: BLE001 - erreur interne renvoyée au client
                    return self._result(msg_id, {"content": [
                        {"type": "text", "text": f"Internal error: {type(exc).__name__}: {exc}"}], "isError": True})
            if method == "resources/list":
                return self._result(msg_id, {"resources": []})
            if method == "prompts/list":
                return self._result(msg_id, {"prompts": []})
            if not has_id:
                return None
            raise JsonRpcError(-32601, f"méthode inconnue : {method}")
        except JsonRpcError as exc:
            return self._error(msg_id, exc.code, str(exc))

    @staticmethod
    def _result(msg_id: Any, result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    @staticmethod
    def _error(msg_id: Any, code: int, message: str) -> dict:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


# -------------------------------------------------------------------- STDIO
def serve_stdio(server: AudioMcpServer) -> None:
    """Boucle STDIO : une ligne JSON-RPC par message, jusqu'à EOF."""
    # MCP impose UTF-8 : le pipe Windows n'hérite pas toujours de cet encodage.
    try:
        sys.stdin.reconfigure(encoding="utf-8")
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            continue
        _dispatch_and_write(server, message)


def _dispatch_and_write(server: AudioMcpServer, message: Any) -> None:
    if isinstance(message, list):
        responses = [r for m in message if (r := server.dispatch(m)) is not None]
        if responses:
            _write(responses)
        return
    response = server.dispatch(message)
    if response is not None:
        _write(response)


def _write(payload: Any) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n"
    stream = getattr(sys.stdout, "buffer", None)
    if stream is not None:
        stream.write(data)
        stream.flush()
    else:
        sys.stdout.write(data.decode("utf-8"))
        sys.stdout.flush()


# ----------------------------------------------------------- STREAMABLE HTTP
class _HttpHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_ref: AudioMcpServer = None  # type: ignore[assignment]

    def log_message(self, fmt: str, *args: Any) -> None:  # silence
        return

    def _send(self, code: int, payload: Any = None) -> None:
        body = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 - API http.server
        if self.path.rstrip("/") not in ("/mcp", ""):
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            message = json.loads(raw)
        except json.JSONDecodeError:
            self._send(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}})
            return
        accept = self.headers.get("Accept") or ""
        if accept and "application/json" not in accept and "text/event-stream" not in accept:
            self._send(406, {"error": "Accept doit inclure application/json ou text/event-stream"})
            return
        if isinstance(message, list):
            responses = [r for m in message if (r := self.server_ref.dispatch(m)) is not None]
            self._send(200, responses) if responses else self._send(202)
            return
        response = self.server_ref.dispatch(message)
        self._send(202) if response is None else self._send(200, response)

    def do_GET(self) -> None:  # noqa: N802
        self._send(405, {"error": "GET non supporté : notifications serveur non implémentées (mode sans état)"})

    def do_DELETE(self) -> None:  # noqa: N802
        self._send(405, {"error": "session non supportée (mode sans état)"})


def serve_http(server: AudioMcpServer, host: str = "127.0.0.1", port: int = 8765) -> None:
    handler = type("Handler", (_HttpHandler,), {"server_ref": server})
    httpd = ThreadingHTTPServer((host, port), handler)
    print(f"local-audio-mcp {__version__} - Streamable HTTP sur http://{host}:{port}/mcp", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
