# OpenNodeShift — vector storage (AGPL-3.0-or-later)
"""Vector storage for knowledge chunks outside the JSON state snapshot.

When a database is configured, chunk vectors and their token-free metadata
live in the `onds_vectors` table:
- SQLite when `ONDS_STATE_PATH` is set.
- Postgres when `ONDS_DATABASE_URL` is set.
When neither is set (or `ONDS_VECTOR_STORE=json`), vectors stay in the JSON
snapshot as before. Cosine ranking stays in the gateway after permission
trimming; this table is the store of record for vectors so a large corpus does
not bloat the state snapshot.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any


class VectorStoreError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class SQLiteVectorStore:
    def __init__(self, sqlite_path: str) -> None:
        self.path = sqlite_path
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS onds_vectors (
                        workspace_id TEXT NOT NULL,
                        chunk_id TEXT NOT NULL,
                        document_id TEXT NOT NULL,
                        kb_id TEXT NOT NULL,
                        embedding_model TEXT,
                        dim INTEGER NOT NULL,
                        vector TEXT NOT NULL,
                        PRIMARY KEY (workspace_id, chunk_id)
                    )"""
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS onds_vectors_doc ON onds_vectors (workspace_id, document_id)"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS onds_vectors_kb ON onds_vectors (workspace_id, kb_id)"
                )
        finally:
            conn.close()

    def upsert_chunks(self, workspace_id: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                for row in rows:
                    vec = [float(v) for v in row["vector"]]
                    conn.execute(
                        """INSERT INTO onds_vectors
                           (workspace_id, chunk_id, document_id, kb_id, embedding_model, dim, vector)
                           VALUES (?, ?, ?, ?, ?, ?, ?)
                           ON CONFLICT (workspace_id, chunk_id) DO UPDATE SET
                             document_id = excluded.document_id,
                             kb_id = excluded.kb_id,
                             embedding_model = excluded.embedding_model,
                             dim = excluded.dim,
                             vector = excluded.vector""",
                        (workspace_id, str(row["chunk_id"]), str(row["document_id"]), str(row["kb_id"]),
                         str(row.get("embedding_model") or ""), len(vec), json.dumps(vec)),
                    )
        finally:
            conn.close()

    def get_vectors(self, workspace_id: str, chunk_ids: list[str]) -> dict[str, list[float]]:
        if not chunk_ids:
            return {}
        out: dict[str, list[float]] = {}
        conn = sqlite3.connect(self.path)
        try:
            marks = ",".join("?" for _ in chunk_ids)
            rows = conn.execute(
                f"SELECT chunk_id, vector FROM onds_vectors WHERE workspace_id = ? AND chunk_id IN ({marks})",
                [workspace_id, *chunk_ids],
            ).fetchall()
            for chunk_id, raw in rows:
                try:
                    vec = json.loads(raw)
                except Exception:
                    continue
                if isinstance(vec, list) and vec:
                    out[chunk_id] = [float(v) for v in vec]
        finally:
            conn.close()
        return out

    def delete_document(self, workspace_id: str, document_id: str) -> None:
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                conn.execute("DELETE FROM onds_vectors WHERE workspace_id = ? AND document_id = ?",
                             (workspace_id, document_id))
        finally:
            conn.close()

    def delete_kb(self, workspace_id: str, kb_id: str) -> None:
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                conn.execute("DELETE FROM onds_vectors WHERE workspace_id = ? AND kb_id = ?",
                             (workspace_id, kb_id))
        finally:
            conn.close()


class PostgresVectorStore:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        import psycopg  # noqa: F401

        with psycopg.connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """CREATE TABLE IF NOT EXISTS onds_vectors (
                        workspace_id TEXT NOT NULL,
                        chunk_id TEXT NOT NULL,
                        document_id TEXT NOT NULL,
                        kb_id TEXT NOT NULL,
                        embedding_model TEXT,
                        dim INTEGER NOT NULL,
                        vector JSONB NOT NULL,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        PRIMARY KEY (workspace_id, chunk_id)
                    )"""
                )
                cur.execute("CREATE INDEX IF NOT EXISTS onds_vectors_doc ON onds_vectors (workspace_id, document_id)")
                cur.execute("CREATE INDEX IF NOT EXISTS onds_vectors_kb ON onds_vectors (workspace_id, kb_id)")

    def _connect(self):
        import psycopg

        return psycopg.connect(self.database_url, autocommit=True)

    def upsert_chunks(self, workspace_id: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    for row in rows:
                        vec = [float(v) for v in row["vector"]]
                        cur.execute(
                            """INSERT INTO onds_vectors
                               (workspace_id, chunk_id, document_id, kb_id, embedding_model, dim, vector)
                               VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                               ON CONFLICT (workspace_id, chunk_id) DO UPDATE SET
                                 document_id = EXCLUDED.document_id,
                                 kb_id = EXCLUDED.kb_id,
                                 embedding_model = EXCLUDED.embedding_model,
                                 dim = EXCLUDED.dim,
                                 vector = EXCLUDED.vector,
                                 updated_at = now()""",
                            (workspace_id, str(row["chunk_id"]), str(row["document_id"]), str(row["kb_id"]),
                             str(row.get("embedding_model") or ""), len(vec), json.dumps(vec)),
                        )
        except Exception as exc:
            raise VectorStoreError("vector_store_unavailable", "The vector store could not be reached.") from exc

    def get_vectors(self, workspace_id: str, chunk_ids: list[str]) -> dict[str, list[float]]:
        if not chunk_ids:
            return {}
        out: dict[str, list[float]] = {}
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT chunk_id, vector FROM onds_vectors WHERE workspace_id = %s AND chunk_id = ANY(%s)",
                        (workspace_id, list(chunk_ids)),
                    )
                    for chunk_id, vec in cur.fetchall():
                        if isinstance(vec, str):
                            try:
                                vec = json.loads(vec)
                            except Exception:
                                continue
                        if isinstance(vec, list) and vec:
                            out[chunk_id] = [float(v) for v in vec]
        except Exception:
            return {}
        return out

    def delete_document(self, workspace_id: str, document_id: str) -> None:
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM onds_vectors WHERE workspace_id = %s AND document_id = %s",
                                (workspace_id, document_id))
        except Exception:
            pass

    def delete_kb(self, workspace_id: str, kb_id: str) -> None:
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM onds_vectors WHERE workspace_id = %s AND kb_id = %s",
                                (workspace_id, kb_id))
        except Exception:
            pass


class SQLiteMeetingVectorStore:
    def __init__(self, sqlite_path: str) -> None:
        self.path = sqlite_path
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS onds_meeting_vectors (
                        workspace_id TEXT NOT NULL,
                        meeting_id TEXT NOT NULL,
                        segment_id TEXT NOT NULL,
                        embedding_model TEXT,
                        dim INTEGER NOT NULL,
                        vector TEXT NOT NULL,
                        PRIMARY KEY (workspace_id, segment_id)
                    )"""
                )
                conn.execute("CREATE INDEX IF NOT EXISTS onds_mv_meeting ON onds_meeting_vectors (workspace_id, meeting_id)")
        finally:
            conn.close()

    def upsert_segments(self, workspace_id: str, meeting_id: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                for row in rows:
                    vec = [float(v) for v in row["vector"]]
                    conn.execute(
                        """INSERT INTO onds_meeting_vectors (workspace_id, meeting_id, segment_id, embedding_model, dim, vector)
                           VALUES (?, ?, ?, ?, ?, ?)
                           ON CONFLICT (workspace_id, segment_id) DO UPDATE SET
                             meeting_id = excluded.meeting_id,
                             embedding_model = excluded.embedding_model,
                             dim = excluded.dim,
                             vector = excluded.vector""",
                        (workspace_id, meeting_id, str(row["segment_id"]), str(row.get("embedding_model") or ""),
                         len(vec), json.dumps(vec)),
                    )
        finally:
            conn.close()

    def delete_meeting(self, workspace_id: str, meeting_id: str) -> None:
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                conn.execute("DELETE FROM onds_meeting_vectors WHERE workspace_id = ? AND meeting_id = ?",
                             (workspace_id, meeting_id))
        finally:
            conn.close()


class PostgresMeetingVectorStore:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url
        import psycopg
        with psycopg.connect(self.database_url, autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """CREATE TABLE IF NOT EXISTS onds_meeting_vectors (
                        workspace_id TEXT NOT NULL,
                        meeting_id TEXT NOT NULL,
                        segment_id TEXT NOT NULL,
                        embedding_model TEXT,
                        dim INTEGER NOT NULL,
                        vector JSONB NOT NULL,
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        PRIMARY KEY (workspace_id, segment_id)
                    )"""
                )
                cur.execute("CREATE INDEX IF NOT EXISTS onds_mv_meeting ON onds_meeting_vectors (workspace_id, meeting_id)")

    def _connect(self):
        import psycopg
        return psycopg.connect(self.database_url, autocommit=True)

    def upsert_segments(self, workspace_id: str, meeting_id: str, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    for row in rows:
                        vec = [float(v) for v in row["vector"]]
                        cur.execute(
                            """INSERT INTO onds_meeting_vectors (workspace_id, meeting_id, segment_id, embedding_model, dim, vector)
                               VALUES (%s, %s, %s, %s, %s, %s::jsonb)
                               ON CONFLICT (workspace_id, segment_id) DO UPDATE SET
                                 meeting_id = EXCLUDED.meeting_id,
                                 embedding_model = EXCLUDED.embedding_model,
                                 dim = EXCLUDED.dim,
                                 vector = EXCLUDED.vector,
                                 updated_at = now()""",
                            (workspace_id, meeting_id, str(row["segment_id"]), str(row.get("embedding_model") or ""),
                             len(vec), json.dumps(vec)),
                        )
        except Exception:
            pass

    def delete_meeting(self, workspace_id: str, meeting_id: str) -> None:
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM onds_meeting_vectors WHERE workspace_id = %s AND meeting_id = %s",
                                (workspace_id, meeting_id))
        except Exception:
            pass
