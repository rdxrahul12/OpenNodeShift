#!/usr/bin/env python3
# OpenNodeShift — detection service HTTP app (AGPL-3.0-or-later)
"""Private detection service: /internal/anonymize, /internal/restore, /healthz.

No public exposure. The gateway calls it on the internal network only.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from onds_detect.engine import MapStore, mask_text, ner_status, restore_text  # noqa: E402


def _make_store():
    url = (
        os.environ.get("ONDS_DATABASE_URL")
        or os.environ.get("ONDS_POSTGRES_URL")
        or os.environ.get("DATABASE_URL")
    )
    if url:
        from onds_detect.engine import PostgresMapStore

        # Requires ONDS_DETECTION_MAP_KEY (base64, 32 bytes). Fails closed.
        return PostgresMapStore(url)
    return MapStore()


STORE = _make_store()
MAX_BODY = 2 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "OpenNodeShift-detect"

    def log_message(self, fmt, *args):  # no body logging
        sys.stderr.write("[detect] %s %s\n" % (self.command, self.path.split("?")[0]))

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
            ner = ner_status()
            self._send(200, {
                "status": "ok",
                "service": "detect",
                "rules_loaded": True,
                "map_store_ok": True,
                "ner_loaded": bool(ner.get("loaded")),
                "ner_model": ner.get("model"),
                "name_detector": "spacy+heuristic" if ner.get("loaded") else "heuristic",
            })
            return
        self._send(404, {"error": {"code": "not_found", "message": "Not found."}})

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/internal/anonymize":
            data = self._read_json()
            if not isinstance(data, dict) or not isinstance(data.get("text"), str):
                self._send(400, {"error": {"code": "invalid_request", "message": "text is required."}})
                return
            source = data.get("source", "chat")
            if source not in {"chat", "file", "tool_definition", "tool_result", "bot", "image_caption"}:
                self._send(400, {"error": {"code": "invalid_source", "message": "Unknown source."}})
                return
            ws = str(data.get("workspace_id") or "default")
            conv = str(data.get("conversation_id") or "default")
            try:
                res = mask_text(STORE, ws, conv, data["text"], data.get("options") or {})
            except Exception:
                self._send(503, {"error": {"code": "detection_failed", "message": "Detection failed."}})
                return
            self._send(200, {
                "masked_text": res.masked_text,
                "entities": res.entities,
                "placeholder_map_version": res.placeholder_map_version,
                "latency_ms": res.latency_ms,
            })
            return

        if path == "/internal/restore":
            data = self._read_json()
            if not isinstance(data, dict) or not isinstance(data.get("text"), str):
                self._send(400, {"error": {"code": "invalid_request", "message": "text is required."}})
                return
            ws = str(data.get("workspace_id") or "default")
            conv = str(data.get("conversation_id") or "default")
            version = data.get("placeholder_map_version")
            try:
                res = restore_text(STORE, ws, conv, data["text"], version if isinstance(version, int) else None)
            except ValueError:
                self._send(409, {"error": {"code": "placeholder_map_version_mismatch", "message": "Map version mismatch."}})
                return
            except Exception:
                self._send(503, {"error": {"code": "restore_failed", "message": "Restore failed."}})
                return
            self._send(200, res)
            return

        if path == "/api/lab/anonymize":
            # Ephemeral map: nothing stored, no logs of text, no upstream call.
            data = self._read_json()
            if not isinstance(data, dict) or not isinstance(data.get("text"), str):
                self._send(400, {"error": {"code": "invalid_request", "message": "text is required."}})
                return
            try:
                res = mask_text(None, "lab", "lab", data["text"], data.get("options") or {}, ephemeral=True)
            except Exception:
                self._send(503, {"error": {"code": "detection_failed", "message": "Detection failed."}})
                return
            self._send(200, {
                "masked_text": res.masked_text,
                "entities": res.entities,
                "counts_by_type": res.counts_by_type,
                "mapping": res.mapping,
                "latency_ms": res.latency_ms,
                "stored": False,
            })
            return

        self._send(404, {"error": {"code": "not_found", "message": "Not found."}})


def make_server(host: str = None, port: int = None) -> ThreadingHTTPServer:
    host = host or os.environ.get("ONDS_DETECT_HOST", "127.0.0.1")
    port = int(port if port is not None else os.environ.get("ONDS_DETECT_PORT", "8010"))
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    server = make_server()
    sys.stderr.write("[detect] listening on %s:%s\n" % server.server_address)
    server.serve_forever()


if __name__ == "__main__":
    main()
