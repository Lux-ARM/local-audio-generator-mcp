"""Gestion des jobs audio : file unique, verrou GPU global, persistance JSON.

Un seul job GPU à la fois (verrou en mémoire + verrou fichier inter-processus),
vérification de la RAM disponible avant lancement, annulation contrôlée,
journalisation et métadonnées persistées.
"""
from __future__ import annotations

import json
import os
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .config import Config

STATUSES = ("queued", "running", "completed", "failed", "cancelled")


def available_ram_mib() -> int | None:
    """RAM physique disponible (MiB) via l'API Windows, sans dépendance."""
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        status = MEMORYSTATUSEX()
        status.dwLength = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        return int(status.ullAvailPhys / 1024**2)
    except Exception:  # noqa: BLE001 - diagnostic seulement
        return None


class FileLock:
    """Verrou exclusif inter-processus (Windows : msvcrt ; POSIX : fcntl)."""

    def __init__(self, path: Path, timeout_s: float = 30.0):
        self.path = path
        self.timeout_s = timeout_s
        self._fd: int | None = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fd = os.open(self.path, os.O_CREAT | os.O_RDWR)
        deadline = time.time() + self.timeout_s
        while True:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(self._fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                if time.time() >= deadline:
                    os.close(self._fd)
                    self._fd = None
                    return False
                time.sleep(0.5)

    def release(self) -> None:
        if self._fd is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self._fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._fd, fcntl.LOCK_UN)
        finally:
            os.close(self._fd)
            self._fd = None


class JobManager:
    """File de jobs séquentielle avec persistance sous ``jobs/``."""

    def __init__(self, config: Config):
        self.config = config
        self.jobs_root = config.storage_path("jobs_root")
        self.outputs_root = config.storage_path("outputs_root")
        self.logs_root = config.storage_path("logs_root")
        for path in (self.jobs_root, self.outputs_root, self.logs_root):
            path.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()
        self.queue: queue.Queue[str] = queue.Queue()
        self.jobs: dict[str, dict[str, Any]] = {}
        self._runners: dict[str, dict[str, Any]] = {}
        self._current_process: subprocess.Popen | None = None
        self._current_id: str | None = None
        self._load_existing()
        import atexit
        atexit.register(self._terminate_child)  # pas de processus moteur orphelin à la sortie
        threading.Thread(target=self._worker, daemon=True, name="audio-mcp-worker").start()

    def _terminate_child(self) -> None:
        process = self._current_process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except Exception:  # noqa: BLE001 - arrêt best-effort
                pass

    # ------------------------------------------------------------------ API
    def submit(self, engine: str, parameters: dict[str, Any],
               prepare) -> dict[str, Any]:
        """Crée un job ; ``prepare(record)`` retourne (commande, cwd, env)."""
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        output_dir = self.outputs_root / job_id
        output_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.logs_root / f"{job_id}.log"
        record = {
            "job_id": job_id, "engine": engine, "status": "queued",
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "started": None, "ended": None,
            "parameters": parameters,
            "output_path": str(output_dir / "audio.wav"), "log_path": str(log_path),
            "returncode": None, "error": None,
        }
        command, cwd, env = prepare(record)
        with self.lock:
            self.jobs[job_id] = record
            self._runners[job_id] = {"command": command, "cwd": cwd, "env": env}
            self._persist(record)
        self.queue.put(job_id)
        return dict(record)

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self.lock:
            record = self.jobs.get(job_id)
            return dict(record) if record else None

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.lock:
            records = sorted(self.jobs.values(), key=lambda r: r["created"], reverse=True)
            return [dict(r) for r in records[:limit]]

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self.lock:
            record = self.jobs.get(job_id)
            if record is None:
                raise KeyError(f"job inconnu : {job_id}")
            if record["status"] == "queued":
                record["status"] = "cancelled"
                record["ended"] = time.strftime("%Y-%m-%dT%H:%M:%S")
                self._persist(record)
            elif record["status"] == "running" and self._current_id == job_id and self._current_process:
                self._current_process.terminate()
                record["cancel_requested"] = True
                self._persist(record)
            return dict(record)

    # -------------------------------------------------------------- interne
    def _persist(self, record: dict[str, Any]) -> None:
        path = self.jobs_root / f"{record['job_id']}.json"
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, indent=2)
        tmp.replace(path)

    def _load_existing(self) -> None:
        for path in sorted(self.jobs_root.glob("*.json")):
            try:
                with open(path, encoding="utf-8") as handle:
                    record = json.load(handle)
                if record.get("status") in ("queued", "running"):
                    record["status"] = "failed"
                    record["error"] = "serveur arrêté pendant le job"
                    record["ended"] = record.get("ended") or time.strftime("%Y-%m-%dT%H:%M:%S")
                    self._persist(record)  # le registre sur disque doit rester cohérent
                self.jobs[record["job_id"]] = record
            except (json.JSONDecodeError, KeyError):
                continue

    def _worker(self) -> None:
        while True:
            job_id = self.queue.get()
            with self.lock:
                record = self.jobs[job_id]
                runner = self._runners.pop(job_id, None)
                if record["status"] == "cancelled" or runner is None:
                    continue
            min_ram = int(self.config.limits.get("min_free_ram_mib", 600))
            ram = available_ram_mib()
            if ram is not None and ram < min_ram:
                self._finish(record, "failed", error=f"RAM disponible insuffisante : {ram} MiB < {min_ram} MiB")
                continue
            lock = FileLock(self.outputs_root / ".gpu.lock",
                            float(self.config.limits.get("gpu_lock_timeout_s", 30)))
            if not lock.acquire():
                self._finish(record, "failed", error="verrou GPU indisponible (un autre processus génère)")
                continue
            try:
                self._run_job(record, runner)
            finally:
                lock.release()

    def _run_job(self, record: dict[str, Any], runner: dict[str, Any]) -> None:
        record["status"] = "running"
        record["started"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with self.lock:
            self._persist(record)
        max_seconds = int(self.config.limits.get("max_job_seconds", 900))
        try:
            with open(record["log_path"], "w", encoding="utf-8", errors="replace") as log:
                process = subprocess.Popen(
                    runner["command"], cwd=runner["cwd"], env=runner["env"],
                    stdout=log, stderr=subprocess.STDOUT, text=True,
                )
                with self.lock:
                    self._current_process = process
                    self._current_id = record["job_id"]
                try:
                    returncode = process.wait(timeout=max_seconds)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    returncode = process.wait(timeout=30)
                    record["error"] = f"délai maximal dépassé ({max_seconds} s)"
                with self.lock:
                    self._current_process = None
                    self._current_id = None
            if record.get("cancel_requested"):
                self._finish(record, "cancelled", returncode=returncode)
            elif returncode != 0:
                self._finish(record, "failed", returncode=returncode,
                             error=record.get("error") or f"code de sortie {returncode}")
            elif not Path(record["output_path"]).is_file():
                self._finish(record, "failed", returncode=returncode,
                             error="sortie attendue absente")
            else:
                self._finish(record, "completed", returncode=returncode)
        except Exception as exc:  # noqa: BLE001 - un job ne doit jamais tuer le serveur
            self._finish(record, "failed", error=f"{type(exc).__name__}: {exc}")

    def _finish(self, record: dict[str, Any], status: str, *, returncode: int | None = None,
                error: str | None = None) -> None:
        with self.lock:
            record["status"] = status
            record["ended"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            if returncode is not None:
                record["returncode"] = returncode
            if error:
                record["error"] = error
            self._persist(record)
