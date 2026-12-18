# OpenNodeShift — Phase 3 state persistence (AGPL-3.0-or-later)
"""Optional snapshot persistence for knowledge, connectors, projects and agents.

Two local-first backends:
- Postgres (`database_url`): one JSONB row per state key in `onds_state`.
- SQLite (`sqlite_path`): stdlib only, one row per state key in `onds_state`.
When neither is set, the stores stay in memory only.

Snapshots hold no raw PII from chat prompts or audit rows by design. Connector
secrets are encrypted by `SecretStore` before they enter a snapshot; set
`ONDS_SECRET_KEY` so a restarted gateway can decrypt them again.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any


class StateStore:
    def __init__(self, database_url: str | None = None, sqlite_path: str | None = None,
                 namespace: str = "phase3") -> None:
        self.database_url = database_url
        self.sqlite_path = sqlite_path
        self.namespace = namespace
        self._lock = threading.Lock()
        if database_url:
            self._ensure_pg()
        elif sqlite_path:
            self._ensure_sqlite()

    @property
    def enabled(self) -> bool:
        return bool(self.database_url or self.sqlite_path)

    def _ensure_pg(self) -> None:
        import psycopg

        with psycopg.connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """CREATE TABLE IF NOT EXISTS onds_state (
                        namespace TEXT NOT NULL,
                        key TEXT NOT NULL,
                        data JSONB NOT NULL,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        PRIMARY KEY (namespace, key)
                    )"""
                )

    def _ensure_sqlite(self) -> None:
        conn = sqlite3.connect(self.sqlite_path)
        try:
            with conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS onds_state (
                        namespace TEXT NOT NULL,
                        key TEXT NOT NULL,
                        data TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY (namespace, key)
                    )"""
                )
        finally:
            conn.close()

    def load(self, key: str) -> dict[str, Any] | None:
        if self.database_url:
            try:
                import psycopg
            except Exception:
                return None
            try:
                with psycopg.connect(self.database_url) as conn:
                    with conn.cursor() as cur:
                        cur.execute("SELECT data FROM onds_state WHERE namespace = %s AND key = %s",
                                    (self.namespace, key))
                        row = cur.fetchone()
                if not row:
                    return None
                data = row[0]
                return json.loads(data) if isinstance(data, str) else data
            except Exception:
                return None
        if self.sqlite_path:
            conn = None
            try:
                conn = sqlite3.connect(self.sqlite_path)
                row = conn.execute(
                    "SELECT data FROM onds_state WHERE namespace = ? AND key = ?",
                    (self.namespace, key),
                ).fetchone()
                return json.loads(row[0]) if row else None
            except Exception:
                return None
            finally:
                if conn is not None:
                    conn.close()
        return None

    def save(self, key: str, data: dict[str, Any]) -> None:
        payload = json.dumps(data, ensure_ascii=False, default=str)
        with self._lock:
            if self.database_url:
                try:
                    import psycopg

                    with psycopg.connect(self.database_url, autocommit=True) as conn:
                        with conn.cursor() as cur:
                            cur.execute(
                                """INSERT INTO onds_state (namespace, key, data, updated_at)
                                   VALUES (%s, %s, %s::jsonb, now())
                                   ON CONFLICT (namespace, key)
                                   DO UPDATE SET data = EXCLUDED.data, updated_at = now()""",
                                (self.namespace, key, payload),
                            )
                except Exception:
                    pass
                return
            if self.sqlite_path:
                conn = None
                try:
                    conn = sqlite3.connect(self.sqlite_path)
                    with conn:
                        conn.execute(
                            """INSERT INTO onds_state (namespace, key, data, updated_at)
                               VALUES (?, ?, ?, ?)
                               ON CONFLICT (namespace, key)
                               DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at""",
                            (self.namespace, key, payload, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
                        )
                except Exception:
                    pass
                finally:
                    if conn is not None:
                        conn.close()
