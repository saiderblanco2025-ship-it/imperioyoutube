"""Cola de trabajos asíncrona persistente en SQLite con ThreadPool, reintentos y TTL de 7 días."""

from __future__ import annotations

import json
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from .billing import BillingLedger, estimate_job_cost
from .db import TTL_7_DAYS_SEC, ImperioDB


class JobQueueManager:
    """Ejecuta trabajos en segundo plano sin bloquear el servidor HTTP y limpia activos expirados."""

    def __init__(self, db: ImperioDB, output_root: Path, max_workers: int = 4) -> None:
        self.db = db
        self.output_root = output_root
        self.ledger = BillingLedger(db)
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="imperio-worker")
        self._handlers: dict[str, Callable[[str, dict[str, Any], Callable[[int], None]], dict[str, Any]]] = {}

    def register_handler(
        self,
        module: str,
        fn: Callable[[str, dict[str, Any], Callable[[int], None]], dict[str, Any]],
    ) -> None:
        self._handlers[module] = fn

    def enqueue(
        self,
        module: str,
        payload: dict[str, Any],
        channel_id: str | None = None,
        user_id: str = "local",
    ) -> dict[str, Any]:
        if module not in self._handlers:
            raise ValueError(f"Módulo no registrado en la cola: '{module}'.")

        job_id = f"qjob_{int(time.time() * 1000)}_{uuid.uuid4().hex[:6]}"
        now = int(time.time())
        expires_at = now + TTL_7_DAYS_SEC
        estimate = estimate_job_cost(module, payload)

        self.db.execute(
            "INSERT INTO jobs "
            "(job_id, user_id, module, channel_id, status, progress_pct, attempts, estimated_cost_usd, "
            "actual_cost_usd, payload_json, result_json, created_at, updated_at, expires_at) "
            "VALUES (?, ?, ?, ?, 'queued', 0, 0, ?, 0.0, ?, '{}', ?, ?, ?)",
            (
                job_id,
                user_id,
                module,
                channel_id,
                estimate.total_usd,
                json.dumps(payload, ensure_ascii=False),
                now,
                now,
                expires_at,
            ),
        )
        self._executor.submit(self._run_worker, job_id, module, payload, estimate, user_id)
        return self.get_job(job_id) or {"job_id": job_id, "status": "queued"}

    def _run_worker(
        self,
        job_id: str,
        module: str,
        payload: dict[str, Any],
        estimate: Any,
        user_id: str,
    ) -> None:
        fn = self._handlers[module]
        self.db.execute(
            "UPDATE jobs SET status = 'running', attempts = attempts + 1, updated_at = ? WHERE job_id = ?",
            (int(time.time()), job_id),
        )

        def update_progress(pct: int) -> None:
            self.db.execute(
                "UPDATE jobs SET progress_pct = ?, updated_at = ? WHERE job_id = ?",
                (max(0, min(100, int(pct))), int(time.time()), job_id),
            )

        try:
            result = fn(job_id, payload, update_progress)
            now = int(time.time())
            self.ledger.record_settlement(job_id, estimate, user_id=user_id)
            self.register_assets_from_result(job_id, module, result)
            self.db.execute(
                "UPDATE jobs SET status = 'completed', progress_pct = 100, actual_cost_usd = ?, "
                "result_json = ?, updated_at = ? WHERE job_id = ?",
                (estimate.total_usd, json.dumps(result, ensure_ascii=False), now, job_id),
            )
        except Exception as exc:
            self.db.execute(
                "UPDATE jobs SET status = 'failed', error = ?, updated_at = ? WHERE job_id = ?",
                (str(exc), int(time.time()), job_id),
            )

    def register_assets_from_result(self, job_id: str, module: str, result: dict[str, Any]) -> None:
        urls = result.get("urls") or {}
        now = int(time.time())
        expires_at = now + TTL_7_DAYS_SEC
        for asset_type, url in urls.items():
            if not isinstance(url, str) or not url.startswith("/files/"):
                continue
            rel = url[len("/files/") :]
            disk_path = self.output_root / rel
            size = disk_path.stat().st_size if disk_path.exists() and disk_path.is_file() else 0
            self.db.execute(
                "INSERT OR REPLACE INTO assets "
                "(asset_id, job_id, module, asset_type, file_path, public_url, size_bytes, created_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"ast_{uuid.uuid4().hex[:12]}",
                    job_id,
                    module,
                    asset_type,
                    str(disk_path),
                    url,
                    size,
                    now,
                    expires_at,
                ),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        row = self.db.fetch_one("SELECT * FROM jobs WHERE job_id = ?", (job_id,))
        if not row:
            return None
        row["payload"] = json.loads(row.pop("payload_json", "{}") or "{}")
        row["result"] = json.loads(row.pop("result_json", "{}") or "{}")
        return row

    def list_jobs(self, limit: int = 40) -> list[dict[str, Any]]:
        rows = self.db.fetch_all(
            "SELECT job_id, module, channel_id, status, progress_pct, estimated_cost_usd, actual_cost_usd, "
            "result_json, error, created_at, expires_at FROM jobs ORDER BY created_at DESC LIMIT ?",
            (limit,),
        )
        for r in rows:
            r["result"] = json.loads(r.pop("result_json", "{}") or "{}")
        return rows

    def list_library_assets(self, limit: int = 50) -> list[dict[str, Any]]:
        now = int(time.time())
        return self.db.fetch_all(
            "SELECT * FROM assets WHERE expires_at > ? ORDER BY created_at DESC LIMIT ?",
            (now, limit),
        )

    def cleanup_expired(self) -> dict[str, int]:
        """Elimina activos y trabajos expirados (>7 días)."""
        now = int(time.time())
        expired_assets = self.db.fetch_all("SELECT * FROM assets WHERE expires_at <= ?", (now,))
        removed_files = 0
        for ast in expired_assets:
            p = Path(ast["file_path"])
            if p.exists() and p.is_file():
                p.unlink(missing_ok=True)
                removed_files += 1
        expired_jobs = self.db.fetch_all("SELECT job_id FROM jobs WHERE expires_at <= ?", (now,))
        for ej in expired_jobs:
            jdir = self.output_root / ej["job_id"]
            if jdir.exists() and jdir.is_dir():
                shutil.rmtree(jdir, ignore_errors=True)
        self.db.execute("DELETE FROM assets WHERE expires_at <= ?", (now,))
        self.db.execute("DELETE FROM jobs WHERE expires_at <= ?", (now,))
        return {"removed_files": removed_files, "removed_jobs": len(expired_jobs)}
