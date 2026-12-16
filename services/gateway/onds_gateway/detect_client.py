# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""HTTP client for the private detection service. Any failure raises DetectError."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class DetectError(RuntimeError):
    pass


class DetectClient:
    def __init__(self, base_url: str, timeout: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _post(self, path: str, payload: dict) -> dict:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # network error, HTTP error, bad JSON
            raise DetectError("detect service unavailable") from exc

    def anonymize(self, workspace_id: str, conversation_id: str, text: str,
                  source: str = "chat", options: dict | None = None) -> dict:
        body = {
            "workspace_id": workspace_id,
            "conversation_id": conversation_id,
            "source": source,
            "text": text,
        }
        if options:
            body["options"] = options
        out = self._post("/internal/anonymize", body)
        if not isinstance(out.get("masked_text"), str):
            raise DetectError("bad detect response")
        return out

    def restore(self, workspace_id: str, conversation_id: str, text: str,
                version: int | None = None) -> dict:
        body = {
            "workspace_id": workspace_id,
            "conversation_id": conversation_id,
            "text": text,
        }
        if version is not None:
            body["placeholder_map_version"] = version
        out = self._post("/internal/restore", body)
        if not isinstance(out.get("restored_text"), str):
            raise DetectError("bad restore response")
        return out

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(self.base_url + "/healthz", timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return bool(data.get("rules_loaded") and data.get("map_store_ok"))
        except Exception:
            return False
