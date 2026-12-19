"""Démarre le serveur Local Audio MCP.

Usage :
    python scripts/run_server.py                     # STDIO (défaut)
    python scripts/run_server.py --transport http    # Streamable HTTP local
    python scripts/run_server.py --validate-config   # vérifie les chemins configurés
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from audio_mcp.config import load  # noqa: E402
from audio_mcp.server import AudioMcpServer, serve_http, serve_stdio  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Local Audio MCP server")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--validate-config", action="store_true",
                        help="affiche l'état des chemins configurés puis s'arrête")
    args = parser.parse_args()

    config = load()
    if args.validate_config:
        print(json.dumps(config.validate(), ensure_ascii=False, indent=2))
        return
    server = AudioMcpServer(config)
    if args.transport == "stdio":
        serve_stdio(server)
    else:
        serve_http(server, args.host, args.port)


if __name__ == "__main__":
    main()
