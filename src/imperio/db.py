"""Capa de persistencia SQLite unificada para Jobs, Assets, Ledger y Canales."""

from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any

TTL_7_DAYS_SEC = 7 * 24 * 60 * 60


class ImperioDB:
    """Wrapper thread-safe sobre SQLite inicializado con schemas/saas_core.sql."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        schema_file = Path(__file__).resolve().parents[2] / "schemas" / "saas_core.sql"
        sql = schema_file.read_text(encoding="utf-8")
        now = int(time.time())
        with self._lock, closing(self._connect()) as conn:
            conn.executescript(sql)
            conn.execute(
                "INSERT OR IGNORE INTO users_wallets (user_id, balance_usd, pass_through_mode, updated_at) "
                "VALUES (?, ?, ?, ?)",
                ("local", 25.0, 1, now),
            )
            conn.commit()

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
        with self._lock, closing(self._connect()) as conn:
            conn.execute(query, params)
            conn.commit()

    def fetch_one(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._lock, closing(self._connect()) as conn:
            row = conn.execute(query, params).fetchone()
            return dict(row) if row else None

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._lock, closing(self._connect()) as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]
