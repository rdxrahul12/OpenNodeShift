# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""OpenAI-compatible gateway with masking in front and restore behind.

Surface: GET /healthz, GET /v1/models, POST /v1/chat/completions,
POST /v1/responses (+ GET/DELETE stored responses), web chat page,
admin API (/api/v1/roles, /api/v1/access-matrix, /api/v1/audit, audit exports).

Every request: auth -> mask all input via the detection service -> guardrail
probes -> provider call with masked text only -> restore placeholders in the
reply -> audit row. Any detection failure stops the request (fail closed);
the provider is never called with raw text.
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import admin
from .audit import AuditLog, key_id, masked_hash
from .detect_client import DetectClient, DetectError
from .guardrails_client import GuardrailClient, GuardrailError
from .providers import Provider, ProviderError

MAX_BODY = 1024 * 1024
VERSION = "0.1.0-mvp"


@dataclass
class GatewayConfig:
    api_keys: list[str] = field(default_factory=list)
    allowed_models: list[str] = field(default_factory=list)
    detect: DetectClient | None = None
    provider: Provider | None = None
    audit: AuditLog | None = None
    usage: Any = None
    database_url: str | None = None
    workspace_id: str = "default"
    models_owned_by: str = "opennodeshift"
    echo_model: str = "opend-echo"
    type_options: dict[str, Any] = field(default_factory=dict)
    guardrails: GuardrailClient | None = None
    guard_fail_mode: str = "closed"
    outbound_screening: bool = False
    route_stickiness: bool = True
    conversation_routes: dict[str, str] = field(default_factory=dict)
    web_dir: str | None = None
    admin_keys: list[str] = field(default_factory=list)
    audit_exports: dict[str, dict[str, Any]] = field(default_factory=dict)
    stored_responses: dict[str, dict[str, Any]] = field(default_factory=dict)
    rate_limit_rpm: int = 0
    rate_buckets: dict[str, list[float]] = field(default_factory=dict)
    budgets: list[dict[str, Any]] = field(default_factory=list)


def _error_body(code: str, message: str, err_type: str = "invalid_request_error",
                param: str | None = None) -> dict[str, Any]:
    return {"error": {"message": message, "type": err_type, "param": param, "code": code}}


class SafeRestorer:
    """Restore placeholders across stream chunk boundaries.

    Holds back an unfinished '<...' token so a placeholder is never split.
    """

    def __init__(self) -> None:
        self.buf = ""

    def feed(self, delta: str) -> str:
        self.buf += delta
        last_lt = self.buf.rfind("<")
        last_gt = self.buf.rfind(">")
        cut = last_lt if last_lt > last_gt else len(self.buf)
        if cut <= 0:
            return ""
        part, self.buf = self.buf[:cut], self.buf[cut:]
        return part

    def flush(self) -> str:
        part, self.buf = self.buf, ""
        return part


def _response_input_to_messages(body: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert a /v1/responses request into chat-style messages."""
    messages: list[dict[str, Any]] = []
    instructions = body.get("instructions")
    if isinstance(instructions, str) and instructions:
        messages.append({"role": "system", "content": instructions})
    raw = body.get("input")
    if isinstance(raw, str):
        messages.append({"role": "user", "content": raw})
        return messages
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, str):
                messages.append({"role": "user", "content": item})
                continue
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "user")
            content = item.get("content", item.get("text", ""))
            if isinstance(content, list):
                texts = []
                for part in content:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        texts.append(part["text"])
                    elif isinstance(part, str):
                        texts.append(part)
                content = " ".join(texts)
            if isinstance(content, str):
                messages.append({"role": role, "content": content})
    return messages


def _response_tools_to_chat(tools: Any) -> Any:
    """Accept chat-shaped tools or Responses-shaped function tools."""
    if not isinstance(tools, list):
        return None
    out = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
            out.append(json.loads(json.dumps(tool)))
        elif tool.get("type") == "function" and tool.get("name"):
            fn = {k: tool.get(k) for k in ("name", "description", "parameters") if k in tool}
            out.append({"type": "function", "function": fn})
        else:
            out.append(json.loads(json.dumps(tool)))
    return out


class GatewayHandler(BaseHTTPRequestHandler):
    server_version = "OpenNodeShift-gateway"

    def log_message(self, fmt, *args):  # no bodies, no query strings
        sys.stderr.write("[gateway] %s %s\n" % (self.command, self.path.split("?")[0]))

    @property
    def cfg(self) -> GatewayConfig:
        return self.server.cfg  # type: ignore[attr-defined]

    def _send_json(self, code: int, payload: dict, extra_headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-ONDS-Version", VERSION)
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return None, "invalid_json"
        if length > MAX_BODY:
            return None, "payload_too_large"
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8")), None
        except Exception:
            return None, "invalid_json"

    def _authenticate(self) -> str | None:
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return None
        token = auth[7:].strip()
        if not token:
            return None
        for k in self.cfg.api_keys:
            if secrets.compare_digest(token, k):
                return token
        return None

    def _authenticate_admin(self) -> str | None:
        auth = self.headers.get("Authorization") or ""
        if not auth.startswith("Bearer "):
            return None
        token = auth[7:].strip()
        if not token:
            return None
        for k in self.cfg.admin_keys:
            if secrets.compare_digest(token, k):
                return token
        return None

    def _send_platform_json(self, code: int, payload: dict, request_id: str,
                            extra_headers: dict[str, str] | None = None) -> None:
        body = dict(payload)
        body.setdefault("request_id", request_id)
        self._send_json(code, body, extra_headers)

    def _admin_error(self, code: int, err_code: str, message: str, request_id: str,
                     err_type: str = "invalid_request_error") -> None:
        self._send_platform_json(code, _error_body(err_code, message, err_type), request_id)

    def _serve_static(self, name: str, content_type: str) -> bool:
        if not self.cfg.web_dir:
            return False
        full = os.path.join(self.cfg.web_dir, name)
        if not os.path.isfile(full):
            return False
        with open(full, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)
        return True

    def do_GET(self):
        path = self.path.split("?")[0]
        static = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/app.js": ("app.js", "application/javascript; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
        }
        if path in static and self._serve_static(*static[path]):
            return
        if path.startswith("/api/v1/audit/exports/"):
            self._handle_audit_export_download(path)
            return
        if path in ("/api/v1/audit", "/api/v1/roles", "/api/v1/access-matrix",
                    "/api/v1/usage", "/api/v1/budgets"):
            self._handle_admin_get(path)
            return
        if path.startswith("/v1/responses/"):
            self._handle_response_get(path)
            return
        if path == "/healthz":
            detect_ok = self.cfg.detect.health() if self.cfg.detect else False
            self._send_json(200, {
                "status": "ok" if detect_ok else "degraded",
                "service": "gateway",
                "version": VERSION,
                "detect_reachable": detect_ok,
                "keys_configured": bool(self.cfg.api_keys),
            })
            return

        if path == "/v1/models":
            if not self._authenticate():
                self._send_json(401, _error_body("invalid_api_key", "Missing or invalid API key.", "authentication_error"))
                return
            data = [
                {
                    "id": m,
                    "object": "model",
                    "created": 1767225600,
                    "owned_by": self.cfg.echo_model if m in ("auto", self.cfg.echo_model) else self.cfg.models_owned_by,
                }
                for m in self.cfg.allowed_models
            ]
            self._send_json(200, {"object": "list", "data": data})
            return

        if path.startswith("/v1/models/"):
            if not self._authenticate():
                self._send_json(401, _error_body("invalid_api_key", "Missing or invalid API key.", "authentication_error"))
                return
            model_id = path[len("/v1/models/"):]
            if model_id not in self.cfg.allowed_models:
                self._send_json(404, _error_body("model_not_found", "The model was not found.", "not_found_error", "model"))
                return
            self._send_json(200, {
                "id": model_id,
                "object": "model",
                "created": 1767225600,
                "owned_by": self.cfg.echo_model if model_id in ("auto", self.cfg.echo_model) else self.cfg.models_owned_by,
            })
            return

        self._send_json(404, _error_body("not_found", "Not found.", "not_found_error"))

    def do_DELETE(self):
        path = self.path.split("?")[0]
        if path.startswith("/v1/responses/"):
            self._handle_response_delete(path)
            return
        if path.startswith("/api/v1/audit/exports/"):
            request_id = "req_" + secrets.token_hex(8)
            _, ok = self._admin_guard(request_id)
            if not ok:
                return
            export_id = path[len("/api/v1/audit/exports/"):]
            if export_id in self.cfg.audit_exports:
                del self.cfg.audit_exports[export_id]
                self._send_platform_json(200, {"id": export_id, "object": "audit_export", "deleted": True}, request_id)
            else:
                self._admin_error(404, "not_found", "The audit export was not found.", request_id, "not_found_error")
            return
        if path.startswith("/api/v1/budgets/"):
            self._handle_budget_delete(path)
            return
        self._send_json(404, _error_body("not_found", "Not found.", "not_found_error"))

    def do_PATCH(self):
        path = self.path.split("?")[0]
        if path.startswith("/api/v1/budgets/"):
            self._handle_budget_patch(path)
            return
        self._send_json(404, _error_body("not_found", "Not found.", "not_found_error"))

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/v1/audit/exports":
            self._handle_audit_export_create()
            return
        if path == "/api/v1/budgets":
            self._handle_budget_create()
            return
        if path == "/v1/chat/completions":
            self._handle_chat()
            return
        if path == "/v1/responses":
            self._handle_responses()
            return
        self._send_json(404, _error_body("not_found", "Not found.", "not_found_error"))

    # ------------------------------------------------------------------ admin

    def _admin_guard(self, request_id: str) -> tuple[str | None, bool]:
        """Return (admin actor, ok). Disabled when no admin keys are configured."""
        if not self.cfg.admin_keys:
            self._admin_error(403, "admin_disabled", "The admin API is not enabled. Set ONDS_ADMIN_KEYS.", request_id, "permission_denied")
            return None, False
        token = self._authenticate_admin()
        if not token:
            self._admin_write_audit(request_id, "anonymous", self.path.split("?")[0], 401, "denied", "invalid_api_key")
            self._admin_error(401, "invalid_api_key", "Missing or invalid admin key.", request_id, "authentication_error")
            return None, False
        return key_id(token), True

    def _admin_write_audit(self, request_id: str, actor: str, path: str, status: int,
                           decision: str, reason_code: str | None,
                           extra: dict[str, Any] | None = None) -> None:
        if not self.cfg.audit:
            return
        row: dict[str, Any] = {
            "request_id": request_id,
            "actor": actor,
            "workspace_id": self.cfg.workspace_id,
            "path": path,
            "status": status,
            "decision": decision,
            "reason_code": reason_code,
            "category": "api",
        }
        if extra:
            row.update(extra)
        self.cfg.audit.write(row)

    def _handle_admin_get(self, path: str) -> None:
        request_id = "req_" + secrets.token_hex(8)
        actor, ok = self._admin_guard(request_id)
        if not ok:
            return
        if path == "/api/v1/roles":
            self._send_platform_json(200, admin.roles_payload(), request_id)
            return
        if path == "/api/v1/access-matrix":
            self._send_platform_json(200, admin.access_matrix_payload(), request_id)
            return
        if path == "/api/v1/audit":
            self._handle_audit_list(request_id, actor)
            return
        if path == "/api/v1/usage":
            self._handle_usage(request_id, actor)
            return
        if path == "/api/v1/budgets":
            self._admin_write_audit(request_id, actor, "/api/v1/budgets", 200, "allowed", None)
            self._send_platform_json(200, {"object": "list", "data": self.cfg.budgets}, request_id)
            return

    def _handle_usage(self, request_id: str, actor: str) -> None:
        if self.cfg.audit is None:
            self._admin_error(503, "audit_unavailable", "The audit log is not configured.", request_id, "server_error")
            return
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        params = urllib.parse.parse_qs(query)
        group_by = (params.get("group_by") or ["model"])[0]
        if group_by not in ("model", "user", "workspace"):
            self._admin_error(400, "invalid_request", "group_by must be model, user or workspace.", request_id)
            return

        def parse_bound(value: str | None, end: bool = False) -> float | None:
            if not value:
                return None
            try:
                return float(value)
            except ValueError:
                pass
            iso = value + ("T23:59:59Z" if end and len(value) == 10 else ("T00:00:00Z" if len(value) == 10 else ""))
            return admin.parse_ts(iso)

        from_ts = parse_bound((params.get("from") or [None])[0])
        to_ts = parse_bound((params.get("to") or [None])[0], end=True)
        rows = self.cfg.audit.read_rows()
        summary = admin.usage_summary(rows, group_by=group_by, from_ts=from_ts, to_ts=to_ts)
        self._admin_write_audit(request_id, actor, "/api/v1/usage", 200, "allowed", None)
        self._send_platform_json(200, summary, request_id)

    def _budget_fields(self, body: dict[str, Any], partial: bool = False) -> tuple[dict[str, Any] | None, str | None]:
        out: dict[str, Any] = {}
        if not partial or "scope" in body:
            scope = str(body.get("scope") or "workspace")
            if scope not in ("org", "workspace", "member", "agent"):
                return None, "scope must be org, workspace, member or agent."
            out["scope"] = scope
        if not partial or "scope_id" in body:
            out["scope_id"] = str(body.get("scope_id") or "*")
        if not partial or "period" in body:
            period = str(body.get("period") or "monthly")
            if period not in ("weekly", "monthly", "yearly"):
                return None, "period must be weekly, monthly or yearly."
            out["period"] = period
        if not partial or "metric" in body:
            metric = str(body.get("metric") or "tokens")
            if metric not in ("usd", "tokens"):
                return None, "metric must be usd or tokens."
            out["metric"] = metric
        if not partial or "limit" in body:
            limit = body.get("limit")
            if not isinstance(limit, (int, float)) or limit <= 0:
                return None, "limit must be a positive number."
            out["limit"] = limit
        if not partial or "action_at_limit" in body:
            action = str(body.get("action_at_limit") or "block")
            if action not in ("block", "alert"):
                return None, "action_at_limit must be block or alert."
            out["action_at_limit"] = action
        if not partial or "alerts" in body:
            alerts = body.get("alerts")
            if alerts is None:
                out["alerts"] = [80, 90, 95, 100]
            elif isinstance(alerts, list) and all(isinstance(a, (int, float)) for a in alerts):
                out["alerts"] = alerts
            else:
                return None, "alerts must be a list of numbers."
        if not partial or "enabled" in body:
            out["enabled"] = bool(body.get("enabled", True))
        if not partial or "timezone" in body:
            out["timezone"] = str(body.get("timezone") or "Asia/Dubai")
        return out, None

    def _handle_budget_create(self) -> None:
        request_id = "req_" + secrets.token_hex(8)
        actor, ok = self._admin_guard(request_id)
        if not ok:
            return
        body, err = self._read_json()
        if err == "payload_too_large":
            self._admin_error(413, "payload_too_large", "Request body is too large.", request_id)
            return
        if err or not isinstance(body, dict):
            self._admin_error(400, "invalid_json", "Request body must be a JSON object.", request_id)
            return
        fields, problem = self._budget_fields(body)
        if problem or fields is None:
            self._admin_error(400, "invalid_request", problem or "Invalid budget.", request_id)
            return
        budget = {"id": "bdg_" + secrets.token_hex(6), **fields}
        self.cfg.budgets.append(budget)
        self._admin_write_audit(request_id, actor, "/api/v1/budgets", 201, "allowed", None,
                                extra={"budget_id": budget["id"]})
        self._send_platform_json(201, budget, request_id)

    def _find_budget(self, budget_id: str) -> dict[str, Any] | None:
        for b in self.cfg.budgets:
            if b.get("id") == budget_id:
                return b
        return None

    def _handle_budget_patch(self, path: str) -> None:
        request_id = "req_" + secrets.token_hex(8)
        actor, ok = self._admin_guard(request_id)
        if not ok:
            return
        budget_id = path[len("/api/v1/budgets/"):]
        budget = self._find_budget(budget_id)
        if budget is None:
            self._admin_error(404, "not_found", "The budget was not found.", request_id, "not_found_error")
            return
        body, err = self._read_json()
        if err or not isinstance(body, dict):
            self._admin_error(400, "invalid_json", "Request body must be a JSON object.", request_id)
            return
        fields, problem = self._budget_fields(body, partial=True)
        if problem or fields is None:
            self._admin_error(400, "invalid_request", problem or "Invalid budget.", request_id)
            return
        budget.update(fields)
        self._admin_write_audit(request_id, actor, path, 200, "allowed", None, extra={"budget_id": budget_id})
        self._send_platform_json(200, budget, request_id)

    def _handle_budget_delete(self, path: str) -> None:
        request_id = "req_" + secrets.token_hex(8)
        actor, ok = self._admin_guard(request_id)
        if not ok:
            return
        budget_id = path[len("/api/v1/budgets/"):]
        budget = self._find_budget(budget_id)
        if budget is None:
            self._admin_error(404, "not_found", "The budget was not found.", request_id, "not_found_error")
            return
        self.cfg.budgets.remove(budget)
        self._admin_write_audit(request_id, actor, path, 200, "allowed", None, extra={"budget_id": budget_id})
        self._send_platform_json(200, {"id": budget_id, "object": "budget", "deleted": True}, request_id)

    def _handle_audit_list(self, request_id: str, actor: str) -> None:
        if self.cfg.audit is None:
            self._admin_error(503, "audit_unavailable", "The audit log is not configured.", request_id, "server_error")
            return
        query = self.path.split("?", 1)[1] if "?" in self.path else ""
        params = urllib.parse.parse_qs(query)
        try:
            limit = int((params.get("limit") or ["50"])[0])
            offset = int((params.get("cursor") or ["0"])[0])
        except ValueError:
            self._admin_error(400, "invalid_request", "limit and cursor must be integers.", request_id)
            return
        limit = max(1, min(limit, 100))
        offset = max(0, offset)
        rows = self.cfg.audit.read_rows()
        actor_filter = (params.get("actor") or [None])[0]
        workspace_filter = (params.get("workspace") or [None])[0]
        decision_filter = (params.get("decision") or [None])[0]
        from_filter = (params.get("from") or [None])[0]
        to_filter = (params.get("to") or [None])[0]

        def match(row: dict[str, Any]) -> bool:
            if actor_filter and row.get("actor") != actor_filter:
                return False
            if workspace_filter and row.get("workspace_id") != workspace_filter:
                return False
            if decision_filter and row.get("decision") != decision_filter:
                return False
            ts = str(row.get("ts") or "")
            if from_filter and ts and ts < from_filter:
                return False
            if to_filter and ts and ts > to_filter:
                return False
            return True

        filtered = [r for r in rows if match(r)]
        page = filtered[offset:offset + limit]
        has_more = offset + limit < len(filtered)
        self._admin_write_audit(request_id, actor, "/api/v1/audit", 200, "allowed", None)
        self._send_platform_json(200, {
            "object": "list",
            "data": page,
            "has_more": has_more,
            "next_cursor": str(offset + limit) if has_more else None,
        }, request_id)

    def _handle_audit_export_create(self) -> None:
        request_id = "req_" + secrets.token_hex(8)
        actor, ok = self._admin_guard(request_id)
        if not ok:
            return
        if self.cfg.audit is None:
            self._admin_error(503, "audit_unavailable", "The audit log is not configured.", request_id, "server_error")
            return
        body, err = self._read_json()
        if err == "payload_too_large":
            self._admin_error(413, "payload_too_large", "Request body is too large.", request_id)
            return
        if err or not isinstance(body, dict):
            body = {}
        fmt = str(body.get("format") or "json").lower()
        if fmt not in ("json", "csv"):
            self._admin_error(400, "invalid_request", "format must be json or csv.", request_id)
            return
        rows = self.cfg.audit.read_rows()
        export_id = admin.new_export_id()
        export = {
            "id": export_id,
            "created_at": admin.export_created_at(),
            "format": fmt,
            "status": "ready",
            "row_count": len(rows),
            "rows": rows,
        }
        self.cfg.audit_exports[export_id] = export
        self._admin_write_audit(request_id, actor, "/api/v1/audit/exports", 201, "allowed", None,
                                extra={"export_id": export_id, "row_count": len(rows)})
        self._send_platform_json(201, {
            "id": export_id,
            "object": "audit_export",
            "created_at": export["created_at"],
            "format": fmt,
            "status": "ready",
            "row_count": len(rows),
            "download_url": "/api/v1/audit/exports/" + export_id,
        }, request_id)

    def _handle_audit_export_download(self, path: str) -> None:
        request_id = "req_" + secrets.token_hex(8)
        actor, ok = self._admin_guard(request_id)
        if not ok:
            return
        export_id = path[len("/api/v1/audit/exports/"):]
        export = self.cfg.audit_exports.get(export_id)
        if export is None:
            self._admin_error(404, "not_found", "The audit export was not found.", request_id, "not_found_error")
            return
        body, content_type = admin.render_export(export["format"], export["rows"])
        raw = body.encode("utf-8")
        self._admin_write_audit(request_id, actor, path, 200, "allowed", None,
                                extra={"export_id": export_id})
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Content-Disposition", f'attachment; filename="audit-{export_id}.{export["format"]}"')
        self.send_header("X-Request-Id", request_id)
        self.end_headers()
        self.wfile.write(raw)

    # ------------------------------------------------------- stored responses

    def _handle_response_get(self, path: str) -> None:
        api_key = self._authenticate()
        if not api_key:
            self._send_json(401, _error_body("invalid_api_key", "Missing or invalid API key.", "authentication_error"))
            return
        response_id = path[len("/v1/responses/"):]
        stored = self.cfg.stored_responses.get(response_id)
        if not stored or stored.get("_actor") != key_id(api_key):
            self._send_json(404, _error_body("not_found", "The response was not found.", "not_found_error"))
            return
        payload = {k: v for k, v in stored.items() if not k.startswith("_")}
        self._send_json(200, payload)

    def _handle_response_delete(self, path: str) -> None:
        api_key = self._authenticate()
        if not api_key:
            self._send_json(401, _error_body("invalid_api_key", "Missing or invalid API key.", "authentication_error"))
            return
        response_id = path[len("/v1/responses/"):]
        stored = self.cfg.stored_responses.get(response_id)
        if not stored or stored.get("_actor") != key_id(api_key):
            self._send_json(404, _error_body("not_found", "The response was not found.", "not_found_error"))
            return
        del self.cfg.stored_responses[response_id]
        self._send_json(200, {"id": response_id, "object": "response", "deleted": True})

    # ------------------------------------------------------------ streaming IO

    def _start_sse(self, headers: dict[str, str]) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-ONDS-Version", VERSION)
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.flush()

    def _sse_data(self, payload: dict, event: str | None = None) -> None:
        chunk = ""
        if event:
            chunk += f"event: {event}\n"
        chunk += "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
        self.wfile.write(chunk.encode("utf-8"))
        self.wfile.flush()

    def _sse_done(self) -> None:
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()

    # ---------------------------------------------------------- chat requests

    def _handle_chat(self) -> None:
        started = time.perf_counter()
        request_id = (self.headers.get("X-Request-Id") or "").strip()[:64] or ("req_" + secrets.token_hex(8))
        base_headers = {"X-Request-Id": request_id}
        cfg = self.cfg
        api_key = self._authenticate()
        body, err = self._read_json()
        if err == "payload_too_large":
            self._send_json(413, _error_body("payload_too_large", "Request body is too large."), base_headers)
            return
        if err or not isinstance(body, dict):
            self._send_json(400, _error_body("invalid_json", "Request body must be a JSON object."), base_headers)
            return
        actor = key_id(api_key) if api_key else "anonymous"

        if not api_key:
            if cfg.audit:
                cfg.audit.write({
                    "request_id": request_id, "actor": actor, "workspace_id": cfg.workspace_id,
                    "path": "/v1/chat/completions", "status": 401, "decision": "denied",
                    "reason_code": "invalid_api_key",
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                })
            self._send_json(401, _error_body("invalid_api_key", "Missing or invalid API key.", "authentication_error"), base_headers)
            return

        model = body.get("model")
        messages = body.get("messages")
        if not isinstance(model, str) or not model:
            self._send_json(400, _error_body("invalid_request", "model is required.", param="model"), base_headers)
            return
        if model not in cfg.allowed_models:
            self._send_json(404, _error_body("model_not_found", "The model was not found.", "not_found_error", "model"), base_headers)
            return
        if not isinstance(messages, list) or not messages:
            self._send_json(400, _error_body("invalid_request", "messages must be a non-empty list.", param="messages"), base_headers)
            return
        stream = body.get("stream") is True
        if body.get("n") not in (None, 1):
            self._send_json(400, _error_body("unsupported_param", "n must be 1 in this version.", param="n"), base_headers)
            return

        conversation_id = str(
            body.get("conversation_id")
            or self.headers.get("X-ONDS-Conversation-Id")
            or "default"
        )[:128]
        params = {k: body.get(k) for k in ("temperature", "top_p", "max_tokens", "max_completion_tokens", "stop", "response_format") if k in body}
        if "max_completion_tokens" in params and "max_tokens" not in params:
            params["max_tokens"] = params.pop("max_completion_tokens")
        else:
            params.pop("max_completion_tokens", None)
        stream_options = body.get("stream_options") if isinstance(body.get("stream_options"), dict) else {}
        self._run_pipeline(
            cfg=cfg, request_id=request_id, actor=actor, model=model, messages=messages,
            tools=body.get("tools") if isinstance(body.get("tools"), list) else None,
            tool_choice=body.get("tool_choice"), params=params, stream=stream,
            conversation_id=conversation_id, started=started, path="/v1/chat/completions",
            shape="chat", base_headers=base_headers,
            include_usage=bool(stream_options.get("include_usage")),
            model_body=body,
        )

    # ------------------------------------------------------ responses requests

    def _handle_responses(self) -> None:
        started = time.perf_counter()
        request_id = (self.headers.get("X-Request-Id") or "").strip()[:64] or ("req_" + secrets.token_hex(8))
        base_headers = {"X-Request-Id": request_id}
        cfg = self.cfg
        api_key = self._authenticate()
        body, err = self._read_json()
        if err == "payload_too_large":
            self._send_json(413, _error_body("payload_too_large", "Request body is too large."), base_headers)
            return
        if err or not isinstance(body, dict):
            self._send_json(400, _error_body("invalid_json", "Request body must be a JSON object."), base_headers)
            return
        actor = key_id(api_key) if api_key else "anonymous"

        if not api_key:
            if cfg.audit:
                cfg.audit.write({
                    "request_id": request_id, "actor": actor, "workspace_id": cfg.workspace_id,
                    "path": "/v1/responses", "status": 401, "decision": "denied",
                    "reason_code": "invalid_api_key",
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                })
            self._send_json(401, _error_body("invalid_api_key", "Missing or invalid API key.", "authentication_error"), base_headers)
            return

        model = body.get("model")
        if not isinstance(model, str) or not model:
            self._send_json(400, _error_body("invalid_request", "model is required.", param="model"), base_headers)
            return
        if model not in cfg.allowed_models:
            self._send_json(404, _error_body("model_not_found", "The model was not found.", "not_found_error", "model"), base_headers)
            return
        messages = _response_input_to_messages(body)
        if not messages:
            self._send_json(400, _error_body("invalid_request", "input is required.", param="input"), base_headers)
            return
        stream = body.get("stream") is True
        conversation_id = str(
            body.get("conversation_id") or body.get("previous_response_id")
            or self.headers.get("X-ONDS-Conversation-Id") or "default"
        )[:128]
        params: dict[str, Any] = {}
        if "max_output_tokens" in body:
            params["max_tokens"] = body["max_output_tokens"]
        for k in ("temperature", "top_p"):
            if k in body:
                params[k] = body[k]
        text_cfg = body.get("text")
        if isinstance(text_cfg, dict) and isinstance(text_cfg.get("format"), dict):
            fmt = text_cfg["format"]
            if fmt.get("type") == "json_object":
                params["response_format"] = {"type": "json_object"}
            elif fmt.get("type") == "json_schema":
                params["response_format"] = {"type": "json_schema", "json_schema": fmt.get("schema") or {}}
        self._run_pipeline(
            cfg=cfg, request_id=request_id, actor=actor, model=model, messages=messages,
            tools=_response_tools_to_chat(body.get("tools")),
            tool_choice=body.get("tool_choice"), params=params, stream=stream,
            conversation_id=conversation_id, started=started, path="/v1/responses",
            shape="responses", base_headers=base_headers,
            include_usage=False, model_body=body,
        )

    # ------------------------------------------------------------ core pipeline

    def _run_pipeline(self, *, cfg: GatewayConfig, request_id: str, actor: str, model: str,
                      messages: list[dict[str, Any]], tools: list[Any] | None,
                      tool_choice: Any, params: dict[str, Any], stream: bool,
                      conversation_id: str, started: float, path: str, shape: str,
                      base_headers: dict[str, str], include_usage: bool,
                      model_body: dict[str, Any]) -> None:
        effective_model = model
        sticky_model = cfg.conversation_routes.get(conversation_id)
        if sticky_model and sticky_model in cfg.allowed_models:
            effective_model = sticky_model
        if cfg.detect is None:
            self._audit(cfg, request_id, actor, conversation_id, model, None, 503, "failed", "detection_unavailable", started, {}, path=path)
            self._send_json(503, _error_body("detection_unavailable", "Anonymisation is not available. The request was stopped.", "server_error"), base_headers)
            return

        if not self._enforce_limits(cfg, request_id, actor, conversation_id, model, started, path, base_headers):
            return

        # 1) Mask every model-visible string: message content, tool descriptions.
        masked_messages: list[dict[str, Any]] = []
        counts: dict[str, int] = {}
        entity_total = 0
        version: int | None = None
        masked_texts: list[str] = []
        try:
            for m in messages:
                if not isinstance(m, dict):
                    raise ValueError("bad message")
                role = str(m.get("role") or "user")
                nm = {k: v for k, v in m.items() if k != "content"}
                content = m.get("content", "")
                if isinstance(content, str):
                    res = cfg.detect.anonymize(cfg.workspace_id, conversation_id, content,
                                               source=("tool_result" if role == "tool" else "chat"),
                                               options=cfg.type_options or None)
                    nm["content"] = res["masked_text"]
                    version = res["placeholder_map_version"]
                    masked_texts.append(res["masked_text"])
                    for e in res.get("entities", []):
                        counts[e["type"]] = counts.get(e["type"], 0) + 1
                        entity_total += 1
                elif isinstance(content, list):
                    parts = []
                    for p in content:
                        if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str):
                            res = cfg.detect.anonymize(cfg.workspace_id, conversation_id, p["text"],
                                                       source="chat", options=cfg.type_options or None)
                            np = dict(p)
                            np["text"] = res["masked_text"]
                            parts.append(np)
                            version = res["placeholder_map_version"]
                            masked_texts.append(res["masked_text"])
                            for e in res.get("entities", []):
                                counts[e["type"]] = counts.get(e["type"], 0) + 1
                                entity_total += 1
                        else:
                            parts.append(p)
                    nm["content"] = parts
                else:
                    nm["content"] = content
                masked_messages.append(nm)

            masked_tools = None
            if isinstance(tools, list):
                masked_tools = []
                for t in tools:
                    tcopy = json.loads(json.dumps(t))
                    fn = tcopy.get("function") if isinstance(tcopy, dict) else None
                    if isinstance(fn, dict) and isinstance(fn.get("description"), str) and fn["description"]:
                        res = cfg.detect.anonymize(cfg.workspace_id, conversation_id, fn["description"],
                                                   source="tool_definition", options=cfg.type_options or None)
                        fn["description"] = res["masked_text"]
                        version = res["placeholder_map_version"]
                        masked_texts.append(res["masked_text"])
                        for e in res.get("entities", []):
                            counts[e["type"]] = counts.get(e["type"], 0) + 1
                            entity_total += 1
                    masked_tools.append(tcopy)
        except (DetectError, ValueError, KeyError):
            self._audit(cfg, request_id, actor, conversation_id, model, None, 503, "failed",
                        "detection_unavailable", started, counts, token_usage=None,
                        masked_sha=masked_hash("|".join(masked_texts)) if masked_texts else None, path=path)
            self._send_json(503, _error_body("detection_unavailable", "Anonymisation is not available. The request was stopped.", "server_error"), base_headers)
            return

        # 1.5) Screen masked input with guardrail probes (allow/block/reroute).
        guardrail_result: dict[str, Any] | None = None
        guardrail_event: str | None = None
        screen_skipped = False
        route_to_model: str | None = None
        if cfg.guardrails is not None:
            trigger = str(self.headers.get("X-ONDS-Trigger") or model_body.get("trigger") or "user")
            project_id = str(model_body.get("project_id") or "*")
            payload = {
                "workspace_id": cfg.workspace_id,
                "conversation_id": conversation_id,
                "request_id": request_id,
                "user_id": actor,
                "stage": "inbound_prompt",
                "trigger": trigger,
                "project_id": project_id,
                "model": effective_model,
                "text": " ".join(masked_texts),
                "content_type": "text/plain",
            }
            try:
                gr = cfg.guardrails.screen(payload)
            except GuardrailError:
                if cfg.guard_fail_mode == "open":
                    screen_skipped = True
                    guardrail_event = "guardrail.failed_open"
                    gr = {"decision": "allow", "reason_code": "guard_unavailable"}
                else:
                    self._audit(cfg, request_id, actor, conversation_id, model, None, 503, "blocked",
                                "guard_unavailable", started, counts,
                                token_usage=None, masked_sha=masked_hash("|".join(masked_texts)) if masked_texts else None,
                                entity_total=entity_total,
                                guardrail={
                                    "decision": "block", "category": None,
                                    "matched_rules": [], "reason_code": "guard_unavailable",
                                    "route_to_model": None, "stage": "inbound_prompt",
                                    "screen_skipped": False, "event": "guardrail.failed_closed",
                                }, path=path)
                    self._send_json(503, _error_body("guard_unavailable",
                                                     "Could not check this request. The request was stopped.", "server_error"),
                                    base_headers)
                    return
            guardrail_result = gr
            decision = gr.get("decision")
            if decision == "block":
                guardrail_event = guardrail_event or "guardrail.blocked"
                self._audit(cfg, request_id, actor, conversation_id, model, None, 403, "blocked",
                            str(gr.get("reason_code") or "policy_match"), started, counts,
                            token_usage=None, masked_sha=masked_hash("|".join(masked_texts)) if masked_texts else None,
                            entity_total=entity_total,
                            guardrail={
                                "decision": "block", "category": gr.get("category"),
                                "matched_rules": gr.get("matched_rules") or [],
                                "reason_code": gr.get("reason_code"),
                                "route_to_model": None, "stage": "inbound_prompt",
                                "screen_skipped": False, "event": guardrail_event,
                                "notice": gr.get("notice"),
                            }, path=path)
                self._send_json(403, _error_body("policy_blocked",
                                                 str(gr.get("notice") or "This request was blocked by policy."),
                                                 "policy_error"), base_headers)
                return
            if decision == "route":
                candidate = gr.get("route_to_model")
                if not candidate or candidate == effective_model or candidate not in cfg.allowed_models:
                    guardrail_event = "guardrail.route_failed"
                    self._audit(cfg, request_id, actor, conversation_id, model, None, 403, "blocked",
                                "route_target_unavailable", started, counts,
                                token_usage=None, masked_sha=masked_hash("|".join(masked_texts)) if masked_texts else None,
                                entity_total=entity_total,
                                guardrail={
                                    "decision": "block", "category": gr.get("category"),
                                    "matched_rules": gr.get("matched_rules") or [],
                                    "reason_code": "route_target_unavailable",
                                    "route_to_model": candidate, "stage": "inbound_prompt",
                                    "screen_skipped": False, "event": guardrail_event,
                                }, path=path)
                    self._send_json(403, _error_body("policy_blocked", "Route target is not available.", "policy_error"), base_headers)
                    return
                route_to_model = candidate
                effective_model = candidate
                if cfg.route_stickiness:
                    cfg.conversation_routes[conversation_id] = candidate
                guardrail_event = "guardrail.routed"
            if decision == "sanitize" and isinstance(gr.get("sanitized_text"), str):
                if len(masked_messages) == 1 and isinstance(masked_messages[0].get("content"), str):
                    masked_messages[0]["content"] = gr["sanitized_text"]
                    masked_texts = [gr["sanitized_text"]]
                guardrail_event = guardrail_event or "guardrail.sanitized"
            if decision == "warn":
                guardrail_event = guardrail_event or "guardrail.warned"
            if screen_skipped:
                guardrail_event = guardrail_event or "guardrail.failed_open"
            if guardrail_event is None:
                guardrail_event = "guardrail.allowed" if decision in (None, "allow") else None

        # 2) Call the provider with masked text ONLY.
        if cfg.provider is None:
            self._audit(cfg, request_id, actor, conversation_id, model, None, 503, "failed",
                        "provider_unavailable", started, counts, path=path)
            self._send_json(503, _error_body("provider_unavailable", "No model provider is configured.", "server_error"), base_headers)
            return
        provider_params = {k: v for k, v in params.items() if v is not None}
        if masked_tools:
            provider_params["tools"] = masked_tools
            if tool_choice is not None:
                provider_params["tool_choice"] = tool_choice
        masked_sha = masked_hash("|".join(masked_texts))

        def guard_meta(decision: str, reason: str | None, event: str | None,
                       stage: str = "inbound_prompt", route: str | None = None) -> dict[str, Any]:
            return {
                "decision": decision,
                "category": (guardrail_result or {}).get("category"),
                "matched_rules": (guardrail_result or {}).get("matched_rules") or [],
                "reason_code": reason,
                "route_to_model": route,
                "stage": stage,
                "screen_skipped": screen_skipped,
                "event": event,
            }

        # ---- streaming path ----
        if stream:
            restorer = SafeRestorer()
            response_id = ("resp_" if shape == "responses" else "chatcmpl-") + secrets.token_hex(12)
            created = int(time.time())
            stream_state = {"started": False, "outbound_blocked": False, "notice": None, "error": None}

            def ensure_stream_started() -> None:
                if stream_state["started"]:
                    return
                stream_state["started"] = True
                headers = dict(base_headers)
                if route_to_model:
                    headers["X-ONDS-Reroute"] = route_to_model
                if guardrail_result and guardrail_result.get("decision") == "warn":
                    headers["X-ONDS-Policy-Warning"] = str(guardrail_result.get("notice") or "")
                if screen_skipped:
                    headers["X-OpenNodeShift-Screen"] = "skipped"
                self._start_sse(headers)
                if shape == "chat":
                    self._sse_data({
                        "id": response_id, "object": "chat.completion.chunk", "created": created,
                        "model": effective_model,
                        "choices": [{"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}],
                    })
                else:
                    self._sse_data({
                        "type": "response.created",
                        "response": {
                            "id": response_id, "object": "response", "created_at": created,
                            "status": "in_progress", "model": effective_model, "output": [], "error": None,
                        },
                    }, event="response.created")

            def screen_chunk(masked_piece: str) -> str | None:
                """Return a notice when outbound screening blocks this piece."""
                if not cfg.outbound_screening or cfg.guardrails is None:
                    return None
                try:
                    ogr = cfg.guardrails.screen({
                        "workspace_id": cfg.workspace_id,
                        "conversation_id": conversation_id,
                        "request_id": request_id,
                        "user_id": actor,
                        "stage": "outbound_answer",
                        "trigger": str(self.headers.get("X-ONDS-Trigger") or "user"),
                        "project_id": str(model_body.get("project_id") or "*"),
                        "model": effective_model,
                        "text": masked_piece,
                        "content_type": "text/plain",
                    })
                except GuardrailError:
                    if cfg.guard_fail_mode == "closed":
                        return "Could not check this answer."
                    return None
                if ogr.get("decision") == "block":
                    return str(ogr.get("notice") or "This answer was blocked by policy.")
                return None

            def emit_restored(masked_piece: str) -> bool:
                """Restore and send one safe chunk. Return False if blocked."""
                nonlocal guardrail_event
                if not masked_piece:
                    return True
                notice = screen_chunk(masked_piece)
                if notice is not None:
                    stream_state["outbound_blocked"] = True
                    stream_state["notice"] = notice
                    guardrail_event = "guardrail.blocked"
                    ensure_stream_started()
                    if shape == "chat":
                        self._sse_data(_error_body("policy_blocked", notice, "policy_error"))
                        self._sse_done()
                    else:
                        self._sse_data({
                            "type": "response.failed",
                            "response": {
                                "id": response_id, "object": "response", "created_at": created,
                                "status": "failed", "model": effective_model, "output": [],
                                "error": {"code": "policy_blocked", "message": notice},
                            },
                        }, event="response.failed")
                    return False
                try:
                    restored = cfg.detect.restore(cfg.workspace_id, conversation_id, masked_piece, version)
                    text = restored["restored_text"]
                except Exception:
                    text = masked_piece
                    stream_state["error"] = "restore_failed"
                ensure_stream_started()
                if text:
                    if shape == "chat":
                        self._sse_data({
                            "id": response_id, "object": "chat.completion.chunk", "created": created,
                            "model": effective_model,
                            "choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}],
                        })
                    else:
                        self._sse_data({
                            "type": "response.output_text.delta",
                            "item_id": "msg_" + response_id[5:],
                            "output_index": 0, "content_index": 0, "delta": text,
                        }, event="response.output_text.delta")
                return True

            received: list[str] = []

            def on_masked_delta(delta: str) -> None:
                received.append(delta)
                piece = restorer.feed(delta)
                if piece:
                    emit_restored(piece)

            try:
                out = cfg.provider.stream_chat(effective_model, masked_messages, on_masked_delta, **provider_params)
            except ProviderError as exc:
                code = str(exc)
                http_code = 429 if code == "provider_rate_limited" else (504 if code == "provider_timeout" else 502)
                safe_code = code if code in ("provider_rate_limited", "provider_timeout") else "provider_unavailable"
                self._audit(cfg, request_id, actor, conversation_id, model, None, http_code, "failed",
                            safe_code, started, counts, masked_sha=masked_sha, path=path, entity_total=entity_total)
                if stream_state["started"]:
                    if shape == "chat":
                        self._sse_data(_error_body(safe_code, "The model provider failed.", "server_error"))
                        self._sse_done()
                    else:
                        self._sse_data({
                            "type": "response.failed",
                            "response": {
                                "id": response_id, "object": "response", "created_at": created,
                                "status": "failed", "model": effective_model, "output": [],
                                "error": {"code": safe_code, "message": "The model provider failed."},
                            },
                        }, event="response.failed")
                else:
                    self._send_json(http_code, _error_body(safe_code, "The model provider failed.", "server_error"), base_headers)
                return
            except Exception:
                self._audit(cfg, request_id, actor, conversation_id, model, None, 502, "failed",
                            "provider_unavailable", started, counts, masked_sha=masked_sha, path=path, entity_total=entity_total)
                if stream_state["started"]:
                    if shape == "chat":
                        self._sse_data(_error_body("provider_unavailable", "The model provider failed.", "server_error"))
                        self._sse_done()
                    else:
                        self._sse_data({
                            "type": "response.failed",
                            "response": {
                                "id": response_id, "object": "response", "created_at": created,
                                "status": "failed", "model": effective_model, "output": [],
                                "error": {"code": "provider_unavailable", "message": "The model provider failed."},
                            },
                        }, event="response.failed")
                else:
                    self._send_json(502, _error_body("provider_unavailable", "The model provider failed.", "server_error"), base_headers)
                return

            if not stream_state["outbound_blocked"]:
                tail = restorer.flush()
                if tail:
                    emit_restored(tail)
            if stream_state["outbound_blocked"]:
                model_used = out.get("model_used") or effective_model
                if model_used == "auto" and cfg.provider.name == "echo":
                    model_used = cfg.echo_model
                self._audit(cfg, request_id, actor, conversation_id, model, model_used, 200, "blocked",
                            "policy_match", started, counts, token_usage=out.get("usage") or {},
                            masked_sha=masked_sha, entity_total=entity_total,
                            guardrail=guard_meta("block", "policy_match", "guardrail.blocked", "outbound_answer"),
                            path=path, extra={"stream_incomplete": True})
                return

            usage = out.get("usage") or {}
            model_used = out.get("model_used") or effective_model
            if model_used == "auto" and cfg.provider.name == "echo":
                model_used = cfg.echo_model
            full_masked = "".join(received)
            try:
                full_restored = cfg.detect.restore(cfg.workspace_id, conversation_id, full_masked, version)["restored_text"]
            except Exception:
                full_restored = full_masked
            ensure_stream_started()
            if shape == "chat":
                final_chunk = {
                    "id": response_id, "object": "chat.completion.chunk", "created": created,
                    "model": model_used,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                }
                if include_usage:
                    final_chunk["usage"] = usage
                self._sse_data(final_chunk)
                if include_usage:
                    self._sse_data({
                        "id": response_id, "object": "chat.completion.chunk", "created": created,
                        "model": model_used, "choices": [], "usage": usage,
                    })
                self._sse_done()
            else:
                response_obj = {
                    "id": response_id, "object": "response", "created_at": created,
                    "status": "completed", "model": model_used,
                    "output": [{
                        "type": "message", "id": "msg_" + response_id[5:], "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": full_restored, "annotations": []}],
                    }],
                    "usage": {
                        "input_tokens": int(usage.get("prompt_tokens") or 0),
                        "output_tokens": int(usage.get("completion_tokens") or 0),
                        "total_tokens": int(usage.get("total_tokens") or 0),
                    },
                    "error": None,
                }
                self._sse_data({"type": "response.completed", "response": response_obj}, event="response.completed")
                if model_body.get("store", True) is not False:
                    self._store_response(response_id, actor, response_obj)
            self._audit(cfg, request_id, actor, conversation_id, model, model_used, 200, "allowed",
                        (guardrail_result or {}).get("reason_code") or None,
                        started, counts, token_usage=usage, masked_sha=masked_sha,
                        entity_total=entity_total, warnings=[stream_state["error"]] if stream_state["error"] else None,
                        guardrail=guard_meta(
                            "allowed", (guardrail_result or {}).get("reason_code"),
                            guardrail_event or "guardrail.allowed", route=route_to_model),
                        path=path)
            return

        # ---- non-streaming path ----
        try:
            out = cfg.provider.chat(effective_model, masked_messages, **provider_params)
        except ProviderError as exc:
            code = str(exc)
            http_code = 429 if code == "provider_rate_limited" else (504 if code == "provider_timeout" else 502)
            safe_code = code if code in ("provider_rate_limited", "provider_timeout") else "provider_unavailable"
            self._audit(cfg, request_id, actor, conversation_id, model, None, http_code, "failed",
                        safe_code, started, counts, masked_sha=masked_sha, path=path, entity_total=entity_total)
            self._send_json(http_code, _error_body(safe_code, "The model provider failed.", "server_error"), base_headers)
            return
        except Exception:
            self._audit(cfg, request_id, actor, conversation_id, model, None, 502, "failed",
                        "provider_unavailable", started, counts, masked_sha=masked_sha, path=path, entity_total=entity_total)
            self._send_json(502, _error_body("provider_unavailable", "The model provider failed.", "server_error"), base_headers)
            return

        content_masked = out.get("content") or ""
        outbound_blocked = False
        outbound_notice: str | None = None
        if cfg.outbound_screening and cfg.guardrails is not None:
            try:
                ogr = cfg.guardrails.screen({
                    "workspace_id": cfg.workspace_id,
                    "conversation_id": conversation_id,
                    "request_id": request_id,
                    "user_id": actor,
                    "stage": "outbound_answer",
                    "trigger": str(self.headers.get("X-ONDS-Trigger") or "user"),
                    "project_id": str(model_body.get("project_id") or "*"),
                    "model": effective_model,
                    "text": content_masked if isinstance(content_masked, str) else "",
                    "content_type": "text/plain",
                })
            except GuardrailError:
                if cfg.guard_fail_mode == "closed":
                    outbound_blocked = True
                    outbound_notice = "Could not check this answer."
                    guardrail_event = "guardrail.failed_closed"
                else:
                    screen_skipped = True
                    guardrail_event = "guardrail.failed_open"
                    ogr = {"decision": "allow"}
            else:
                if ogr.get("decision") == "block":
                    outbound_blocked = True
                    outbound_notice = str(ogr.get("notice") or "This answer was blocked by policy.")
                    guardrail_event = "guardrail.blocked"
        warnings: list[str] = []
        content = content_masked
        if outbound_blocked:
            content = outbound_notice or "This answer was blocked by policy."
            warnings = []
        else:
            try:
                restored = cfg.detect.restore(cfg.workspace_id, conversation_id, content_masked, version)
                content = restored["restored_text"]
                warnings = list(restored.get("warnings") or [])
            except Exception:
                warnings.append("restore_failed")

        model_used = out.get("model_used") or model
        if model_used == "auto" and cfg.provider.name == "echo":
            model_used = cfg.echo_model
        usage = out.get("usage") or {}

        if shape == "chat":
            response = {
                "id": "chatcmpl-" + secrets.token_hex(12),
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model_used,
                "choices": [{
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }],
                "usage": usage,
            }
        else:
            response_id = "resp_" + secrets.token_hex(12)
            response = {
                "id": response_id,
                "object": "response",
                "created_at": int(time.time()),
                "status": "incomplete" if outbound_blocked else "completed",
                "model": model_used,
                "output": [{
                    "type": "message",
                    "id": "msg_" + response_id[5:],
                    "status": "completed" if not outbound_blocked else "incomplete",
                    "role": "assistant",
                    "content": [{"type": "output_text", "text": content, "annotations": []}],
                }],
                "usage": {
                    "input_tokens": int(usage.get("prompt_tokens") or 0),
                    "output_tokens": int(usage.get("completion_tokens") or 0),
                    "total_tokens": int(usage.get("total_tokens") or 0),
                },
                "error": None if not outbound_blocked else {"code": "policy_blocked", "message": content},
            }
            if model_body.get("store", True) is not False and not outbound_blocked:
                self._store_response(response_id, actor, response)

        headers = dict(base_headers)
        if warnings:
            headers["X-ONDS-Warnings"] = ",".join(sorted(set(warnings)))
        if route_to_model:
            headers["X-ONDS-Reroute"] = route_to_model
        if guardrail_result and guardrail_result.get("decision") == "warn":
            headers["X-ONDS-Policy-Warning"] = str(guardrail_result.get("notice") or "")
        if screen_skipped:
            headers["X-OpenNodeShift-Screen"] = "skipped"
        if outbound_blocked:
            headers["X-ONDS-Policy-Blocked"] = "outbound"
        decision_value = "blocked" if outbound_blocked else ("route" if route_to_model else ("warn" if (guardrail_result and guardrail_result.get("decision") == "warn") else "allowed"))
        reason_value = None
        if outbound_blocked:
            reason_value = "policy_match"
        elif guardrail_result:
            reason_value = guardrail_result.get("reason_code")
        audit_event = guardrail_event
        if outbound_blocked:
            audit_event = "guardrail.blocked"
        if screen_skipped and not outbound_blocked and decision_value == "allowed":
            audit_event = "guardrail.failed_open"
        self._audit(cfg, request_id, actor, conversation_id, model, model_used, 200, decision_value, reason_value,
                    started, counts, token_usage=usage, masked_sha=masked_sha,
                    entity_total=entity_total, warnings=sorted(set(warnings)),
                    guardrail=guard_meta(
                        "blocked" if outbound_blocked else (guardrail_result.get("decision") if guardrail_result else "allow"),
                        reason_value, audit_event,
                        "outbound_answer" if outbound_blocked else "inbound_prompt", route_to_model),
                    path=path)
        self._send_json(200, response, headers)

    def _enforce_limits(self, cfg: GatewayConfig, request_id: str, actor: str,
                        conversation_id: str, model: str, started: float, path: str,
                        base_headers: dict[str, str]) -> bool:
        """Rate limit per API key and budget cap. Sends 429 and returns False on stop."""
        now = time.time()
        if cfg.rate_limit_rpm > 0:
            window = [t for t in cfg.rate_buckets.get(actor, []) if now - t < 60.0]
            if len(window) >= cfg.rate_limit_rpm:
                retry_after = max(1, int(60 - (now - window[0])))
                cfg.rate_buckets[actor] = window
                self._audit(cfg, request_id, actor, conversation_id, model, None, 429, "blocked",
                            "rate_limit_exceeded", started, {}, path=path)
                headers = dict(base_headers)
                headers["Retry-After"] = str(retry_after)
                headers["X-RateLimit-Limit"] = str(cfg.rate_limit_rpm)
                headers["X-RateLimit-Remaining"] = "0"
                headers["X-RateLimit-Reset"] = str(retry_after)
                self._send_json(429, _error_body("rate_limit_exceeded", "Too many requests. Try again later.",
                                                 "rate_limit_error"), headers)
                return False
            window.append(now)
            cfg.rate_buckets[actor] = window
        budget = admin.applicable_budget(cfg.budgets, actor, cfg.workspace_id)
        if budget and budget.get("action_at_limit") == "block" and cfg.audit is not None:
            spend = admin.budget_spend(cfg.audit.read_rows(), budget, cfg.workspace_id, now)
            if spend >= float(budget.get("limit") or 0):
                self._audit(cfg, request_id, actor, conversation_id, model, None, 429, "blocked",
                            "budget_exceeded", started, {}, path=path,
                            extra={"budget_id": budget.get("id")})
                headers = dict(base_headers)
                headers["Retry-After"] = str(max(1, int(admin.period_start(str(budget.get("period") or "monthly"), now) + 30 * 86400 - now)))
                body = _error_body("budget_exceeded", f"Budget limit reached for budget {budget.get('id')}.", "rate_limit_error")
                body["error"]["budget_id"] = budget.get("id")
                self._send_json(429, body, headers)
                return False
        return True

    def _store_response(self, response_id: str, actor: str, payload: dict[str, Any]) -> None:
        stored = dict(payload)
        stored["_actor"] = actor
        stored["_stored_at"] = int(time.time())
        self.cfg.stored_responses[response_id] = stored
        # Keep the in-memory store bounded in this MVP.
        if len(self.cfg.stored_responses) > 500:
            oldest = min(self.cfg.stored_responses, key=lambda k: self.cfg.stored_responses[k].get("_stored_at", 0))
            self.cfg.stored_responses.pop(oldest, None)

    def _audit(self, cfg: GatewayConfig, request_id: str, actor: str, conversation_id: str,
               model_requested: str, model_used: str | None, status: int, decision: str,
               reason_code: str | None, started: float, counts: dict[str, int],
               token_usage: dict | None = None, masked_sha: str | None = None,
               entity_total: int | None = None, warnings: list[str] | None = None,
               guardrail: dict[str, Any] | None = None,
               path: str = "/v1/chat/completions",
               extra: dict[str, Any] | None = None) -> None:
        if not cfg.audit and not cfg.usage:
            return
        row = {
            "request_id": request_id,
            "actor": actor,
            "workspace_id": cfg.workspace_id,
            "conversation_id": conversation_id,
            "path": path,
            "model_requested": model_requested,
            "model_used": model_used,
            "status": status,
            "decision": decision,
            "reason_code": reason_code,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            "entity_counts": counts,
            "entity_total": entity_total if entity_total is not None else sum(counts.values()),
            "usage": token_usage or {},
            "masked_request_sha256": masked_sha,
            "warnings": warnings or [],
        }
        if guardrail:
            row["guardrail"] = guardrail
            row["guardrail_decision"] = guardrail.get("decision")
            row["guardrail_category"] = guardrail.get("category")
            row["matched_rules"] = guardrail.get("matched_rules") or []
            row["guardrail_reason_code"] = guardrail.get("reason_code")
            row["route_to_model"] = guardrail.get("route_to_model")
            row["screen_stage"] = guardrail.get("stage")
            row["screen_skipped"] = bool(guardrail.get("screen_skipped"))
            row["guardrail_event"] = guardrail.get("event")
        if extra:
            row.update(extra)
        if cfg.usage:
            try:
                cfg.usage.write(row)
            except Exception as exc:  # pragma: no cover - best effort
                sys.stderr.write(f"[usage] write failed: {exc}\n")
        if cfg.audit:
            cfg.audit.write(row)


def make_server(cfg: GatewayConfig, host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), GatewayHandler)
    server.cfg = cfg  # type: ignore[attr-defined]
    return server
