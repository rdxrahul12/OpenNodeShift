# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""Audit log row writer. One JSON line per request. Never stores raw PII or text."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from typing import Any


class AuditLog:
    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.Lock()
        parent = os.path.dirname(os.path.abspath(path))
        if parent:
            os.makedirs(parent, exist_ok=True)

    def write(self, row: dict[str, Any]) -> None:
        record = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        record.update(row)
        line = json.dumps(record, ensure_ascii=False, sort_keys=True)
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")


def key_id(api_key: str) -> str:
    return "key_" + hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12]


def masked_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
