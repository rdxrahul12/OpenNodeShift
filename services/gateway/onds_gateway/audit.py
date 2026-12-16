# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""Audit log row writer and usage metering. One JSON line per request by default.
Postgres is used when a database URL is configured. Never stores raw PII or text."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from typing import Any


class AuditLog:
    def __init__(self, path: str | None = "audit.jsonl", database_url: str | None = None,
                 table: str = "onds_audit_events") -> None:
        self.path = path
        self.database_url = database_url
        self.table = table
        self._lock = threading.Lock()
        if path:
            parent = os.path.dirname(os.path.abspath(path))
            if parent:
                os.makedirs(parent, exist_ok=True)
        if database_url:
            self._ensure_schema()

    def _connect(self):
        import psycopg

        return psycopg.connect(self.database_url, autocommit=True)

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""CREATE TABLE IF NOT EXISTS {self.table} (
                        id BIGSERIAL PRIMARY KEY,
                        ts TIMESTAMPTZ NOT NULL DEFAULT now(),
                        request_id TEXT,
                        workspace_id TEXT,
                        actor TEXT,
                        path TEXT,
                        status INTEGER,
                        decision TEXT,
                        reason_code TEXT,
                        latency_ms DOUBLE PRECISION,
                        data JSONB NOT NULL
                    )"""
                )

    def write(self, row: dict[str, Any]) -> None:
        record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        record.update(row)
        line = json.dumps(record, ensure_ascii=False, sort_keys=True)
        if self.path:
            with self._lock:
                with open(self.path, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")
        if self.database_url:
            try:
                import json as _json

                payload = _json.dumps(record, ensure_ascii=False)
                with self._connect() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            f"""INSERT INTO {self.table}
                                (ts, request_id, workspace_id, actor, path, status, decision,
                                 reason_code, latency_ms, data)
                                VALUES (now(), %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)""",
                            (
                                record.get("request_id"),
                                record.get("workspace_id"),
                                record.get("actor"),
                                record.get("path"),
                                record.get("status"),
                                record.get("decision"),
                                record.get("reason_code"),
                                record.get("latency_ms"),
                                payload,
                            ),
                        )
            except Exception as exc:  # keep the request path working
                sys.stderr.write(f"[audit] postgres write failed: {exc}\n")

    def read_rows(self) -> list[dict[str, Any]]:
        """Return rows from Postgres when configured, otherwise from the JSONL file."""
        if self.database_url:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(f"SELECT data FROM {self.table} ORDER BY id")
                    return [r[0] if not isinstance(r[0], str) else json.loads(r[0]) for r in cur.fetchall()]
        if not self.path or not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    out.append(json.loads(line))
        return out


def _outcome(row: dict[str, Any]) -> str:
    status = row.get("status")
    decision = row.get("decision")
    if status == 401 or decision == "denied":
        return "denied"
    if decision == "blocked":
        return "blocked"
    if decision == "route":
        return "routed"
    if isinstance(status, int) and status >= 400:
        return "error"
    return "ok"


class UsageMeter:
    def __init__(self, database_url: str, table: str = "onds_usage_metering") -> None:
        self.database_url = database_url
        self.table = table
        self._ensure_schema()

    def _connect(self):
        import psycopg

        return psycopg.connect(self.database_url, autocommit=True)

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    f"""CREATE TABLE IF NOT EXISTS {self.table} (
                        id BIGSERIAL PRIMARY KEY,
                        ts TIMESTAMPTZ NOT NULL DEFAULT now(),
                        request_id TEXT,
                        workspace_id TEXT,
                        user_id TEXT,
                        api_key_id TEXT,
                        conversation_id TEXT,
                        channel TEXT,
                        requested_model TEXT,
                        auto_mode BOOLEAN,
                        model_id TEXT,
                        provider_id TEXT,
                        input_tokens BIGINT,
                        output_tokens BIGINT,
                        total_tokens BIGINT,
                        tokens_source TEXT,
                        cost_usd JSONB,
                        latency_ms DOUBLE PRECISION,
                        ttft_ms DOUBLE PRECISION,
                        outcome TEXT,
                        error_code TEXT,
                        registry_sha TEXT,
                        data JSONB NOT NULL
                    )"""
                )

    def write(self, row: dict[str, Any]) -> None:
        record = dict(row)
        usage = record.get("usage") or {}
        if "input_tokens" not in record:
            record["input_tokens"] = int(
                usage.get("prompt_tokens") or usage.get("input_tokens") or 0
            )
        if "output_tokens" not in record:
            record["output_tokens"] = int(
                usage.get("completion_tokens") or usage.get("output_tokens") or 0
            )
        if "total_tokens" not in record:
            record["total_tokens"] = int(
                usage.get("total_tokens")
                or (record["input_tokens"] + record["output_tokens"])
            )
        record.setdefault("tokens_source", "provider" if usage else "none")
        record.setdefault("outcome", _outcome(record))
        record.setdefault("error_code", record.get("reason_code") if record["outcome"] in ("error", "blocked", "denied") else None)
        record.setdefault("cost_usd", {"status": "unpriced", "total": None, "input": None, "output": None})
        record.setdefault("channel", "chat")
        record.setdefault("auto_mode", False)
        record.setdefault("model_id", record.get("model_used") or record.get("model_requested"))
        record.setdefault("requested_model", record.get("model_requested"))
        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        record.setdefault("ts", ts)
        payload = json.dumps(record, ensure_ascii=False, sort_keys=True)
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""INSERT INTO {self.table}
                            (request_id, workspace_id, user_id, api_key_id, conversation_id, channel,
                             requested_model, auto_mode, model_id, provider_id, input_tokens, output_tokens,
                             total_tokens, tokens_source, cost_usd, latency_ms, ttft_ms, outcome, error_code,
                             registry_sha, data)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s,%s,%s,%s,%s,%s::jsonb)""",
                        (
                            record.get("request_id"),
                            record.get("workspace_id"),
                            record.get("actor"),
                            record.get("api_key_id"),
                            record.get("conversation_id"),
                            record.get("channel"),
                            record.get("requested_model"),
                            bool(record.get("auto_mode")),
                            record.get("model_id"),
                            record.get("provider_id"),
                            record.get("input_tokens"),
                            record.get("output_tokens"),
                            record.get("total_tokens"),
                            record.get("tokens_source"),
                            json.dumps(record.get("cost_usd"), ensure_ascii=False),
                            record.get("latency_ms"),
                            record.get("ttft_ms"),
                            record.get("outcome"),
                            record.get("error_code"),
                            record.get("registry_sha"),
                            payload,
                        ),
                    )
        except Exception as exc:
            sys.stderr.write(f"[usage] postgres write failed: {exc}\n")

    def read_rows(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(f"SELECT data FROM {self.table} ORDER BY id")
                return [r[0] if not isinstance(r[0], str) else json.loads(r[0]) for r in cur.fetchall()]


def key_id(api_key: str) -> str:
    return "key_" + hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]


def masked_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
