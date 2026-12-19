"""Tests réels des adaptateurs via le serveur MCP (STDIO).

Trois générations courtes séquentielles :
  1. ACE-Step INT8 instrumental 20 s
  2. Stable Audio 8 s
  3. ACE-Step INT8 vocal 20 s

Usage : python scripts/smoke_engines.py
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "scripts" / "run_server.py"

try:  # la console Windows n'est pas toujours en UTF-8
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass


def rpc(process, message):
    process.stdin.write(json.dumps(message) + "\n")
    process.stdin.flush()
    return json.loads(process.stdout.readline())


def call(process, msg_id, name, arguments):
    response = rpc(process, {"jsonrpc": "2.0", "id": msg_id, "method": "tools/call",
                            "params": {"name": name, "arguments": arguments}})
    result = response["result"]
    text = result["content"][0]["text"]
    if result.get("isError"):
        raise SystemExit(f"[{name}] erreur : {text}")
    return json.loads(text)


def wait_job(process, job_id, timeout_s=900):
    start = time.time()
    while time.time() - start < timeout_s:
        job = call(process, 999, "get_job", {"job_id": job_id})
        if job["status"] in ("completed", "failed", "cancelled"):
            return job
        time.sleep(5)
    return call(process, 998, "cancel_job", {"job_id": job_id})


def tail(path, lines=6):
    try:
        return "\n".join(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return "(log absent)"


def main():
    only = sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[1] == "--only" else None
    process = subprocess.Popen(
        [sys.executable, str(SERVER)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, text=True, encoding="utf-8", cwd=str(ROOT),
    )
    try:
        init = rpc(process, {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                             "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                        "clientInfo": {"name": "smoke", "version": "1"}}})
        assert init["result"]["serverInfo"]["name"] == "local-audio-mcp"
        process.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        process.stdin.flush()

        scenarios = [
            ("ace-instrumental", "ACE INT8 instrumental 20 s", "generate_ace_step", {
                "caption": "Soft ambient instrumental music with warm felt piano and gentle pads, calm atmosphere",
                "instrumental": True, "duration": 20, "seed": 42, "mode": "int8",
            }),
            ("saos", "Stable Audio 8 s", "generate_stable_audio", {
                "prompt": "Soft rain on a metal roof, steady ambience", "seconds": 8, "seed": 42,
            }),
            ("ace-vocal", "ACE INT8 vocal 20 s", "generate_ace_step", {
                "caption": "Gentle French pop song with solo voice and light piano",
                "lyrics": "[Verse]\nLa nuit s'eveille et tout est calme\nUne lumiere danse au loin",
                "instrumental": False, "duration": 20, "seed": 43, "mode": "int8",
                "vocal_language": "fr",
            }),
        ]
        if only:
            scenarios = [s for s in scenarios if s[0] in only]
        summary = []
        for index, (key, label, tool, arguments) in enumerate(scenarios, start=2):
            job = call(process, index, tool, arguments)
            print(f"=== {label} === job {job['job_id']} ({job['status']})")
            final = wait_job(process, job["job_id"])
            output = Path(final["output_path"])
            summary.append({
                "label": label, "job_id": final["job_id"], "status": final["status"],
                "output": str(output), "output_bytes": output.stat().st_size if output.exists() else 0,
                "generation_s": None, "log_tail": tail(final["log_path"]),
            })
            print(json.dumps(summary[-1], ensure_ascii=False, indent=2))
        print("SMOKE_JSON " + json.dumps(summary, ensure_ascii=False))
    finally:
        process.stdin.close()
        process.wait(timeout=30)


if __name__ == "__main__":
    main()
