# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""HTTP client for the private guardrails service."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


class GuardrailError(RuntimeError):
    pass


class GuardrailClient:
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
        except Exception as exc:
            raise GuardrailError("guardrails service unavailable") from exc

    def screen(self, payload: dict) -> dict:
        out = self._post("/internal/screen", payload)
        if not isinstance(out.get("decision"), str):
            raise GuardrailError("bad guardrails response")
        return out

    def health(self) -> bool:
        try:
            with urllib.request.urlopen(self.base_url + "/healthz", timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return bool(data.get("rules_loaded"))
        except Exception:
            return False
