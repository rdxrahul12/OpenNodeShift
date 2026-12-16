#!/usr/bin/env python3
# OpenNodeShift — guardrails service HTTP app (AGPL-3.0-or-later)
"""Private guardrails service: /internal/screen, /healthz."""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from onds_guardrails.engine import (  # noqa: E402
    GuardrailEngine, ScreenRequest,
)

ENGINE = GuardrailEngine()
MAX_BODY = 2 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "OpenNodeShift-guardrails"

    def log_message(self, fmt, *args):
        sys.stderr.write("[guardrails] %s %s\n" % (self.command, self.path.split("?")[0]))

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0 or length > MAX_BODY:
            return None
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            return None

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/healthz":
            self._send(200, {
                "status": "ok",
                "service": "guardrails",
                "rules_loaded": True,
                "guard_model_loaded": False,
            })
            return
        self._send(404, {"error": {"code": "not_found", "message": "Not found."}})

    def do_POST(self):
        path = self.path.split("?")[0]
        if path != "/internal/screen":
            self._send(404, {"error": {"code": "not_found", "message": "Not found."}})
            return
        data = self._read_json()
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            self._send(400, {"error": {"code": "invalid_request", "message": "text is required."}})
            return
        req = ScreenRequest(
            workspace_id=str(data.get("workspace_id") or "default"),
            conversation_id=str(data.get("conversation_id") or ""),
            request_id=str(data.get("request_id") or ""),
            user_id=str(data.get("user_id") or ""),
            stage=str(data.get("stage") or "inbound_prompt"),
            trigger=str(data.get("trigger") or "user"),
            project_id=str(data.get("project_id") or "*"),
            model=str(data.get("model") or ""),
            text=data["text"],
            content_type=str(data.get("content_type") or "text/plain"),
        )
        try:
            res = ENGINE.screen(req)
        except Exception:
            self._send(503, {"error": {"code": "guardrails_failed", "message": "Screening failed."}})
            return
        self._send(200, res)


def make_server(host: str = None, port: int = None) -> ThreadingHTTPServer:
    host = host or os.environ.get("ONDS_GUARDRAILS_HOST", "127.0.0.1")
    port = int(port if port is not None else os.environ.get("ONDS_GUARDRAILS_PORT", "8020"))
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    server = make_server()
    sys.stderr.write("[guardrails] listening on %s:%s\n" % server.server_address)
    server.serve_forever()


if __name__ == "__main__":
    main()
