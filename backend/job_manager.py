from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from copy import deepcopy
from typing import Any

from database import utc_now_iso


class TaskConflictError(RuntimeError):
    def __init__(self, exclusive_key: str, active_job_id: str) -> None:
        super().__init__(f"A `{exclusive_key}` task is already running.")
        self.exclusive_key = exclusive_key
        self.active_job_id = active_job_id


class BackgroundJobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._active_keys: dict[str, str] = {}

    def start_job(
        self,
        *,
        kind: str,
        label: str,
        target: Callable[[], Any],
        metadata: dict[str, Any] | None = None,
        exclusive_key: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if exclusive_key and exclusive_key in self._active_keys:
                raise TaskConflictError(exclusive_key, self._active_keys[exclusive_key])

            job_id = uuid.uuid4().hex
            job = {
                "id": job_id,
                "kind": kind,
                "label": label,
                "status": "queued",
                "created_at": utc_now_iso(),
                "started_at": None,
                "finished_at": None,
                "error": None,
                "metadata": deepcopy(metadata or {}),
                "result": None,
                "exclusive_key": exclusive_key,
            }
            self._jobs[job_id] = job
            if exclusive_key:
                self._active_keys[exclusive_key] = job_id

        thread = threading.Thread(
            target=self._run_job,
            kwargs={"job_id": job_id, "target": target, "exclusive_key": exclusive_key},
            daemon=True,
        )
        thread.start()
        return self.get_job(job_id) or {}

    def _run_job(self, *, job_id: str, target: Callable[[], Any], exclusive_key: str | None) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "running"
            job["started_at"] = utc_now_iso()

        try:
            result = target()
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                job = self._jobs[job_id]
                job["status"] = "failed"
                job["finished_at"] = utc_now_iso()
                job["error"] = str(exc)
                job["result"] = None
                if exclusive_key:
                    self._active_keys.pop(exclusive_key, None)
            return

        with self._lock:
            job = self._jobs[job_id]
            job["status"] = "completed"
            job["finished_at"] = utc_now_iso()
            job["error"] = None
            job["result"] = result
            if exclusive_key:
                self._active_keys.pop(exclusive_key, None)

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return deepcopy(job) if job else None

    def list_jobs(self, *, limit: int = 30) -> list[dict[str, Any]]:
        with self._lock:
            items = sorted(
                self._jobs.values(),
                key=lambda item: (
                    item["created_at"],
                    item["started_at"] or "",
                    item["id"],
                ),
                reverse=True,
            )
            return [deepcopy(item) for item in items[:limit]]

    def active_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [job for job in self._jobs.values() if job["status"] in {"queued", "running"}]
            items.sort(key=lambda item: (item["started_at"] or item["created_at"], item["id"]), reverse=True)
            return [deepcopy(item) for item in items]
