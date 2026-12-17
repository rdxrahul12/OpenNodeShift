# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""OpenAI-compatible gateway with masking in front and restore behind.

MVP surface: GET /healthz, GET /v1/models, POST /v1/chat/completions.
Every request: auth -> mask all input via the detection service -> provider
call with masked text only -> restore placeholders in the reply -> audit row.
Any detection failure stops the request (fail closed); the provider is never
called with raw text.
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


def _error_body(code: str, message: str, err_type: str = "invalid_request_error",
                param: str | None = None) -> dict[str, Any]:
    return {"error": {"message": message, "type": err_type, "param": param, "code": code}}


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
        if path in ("/api/v1/audit", "/api/v1/roles", "/api/v1/access-matrix"):
            self._handle_admin_get(path)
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

        self._send_json(404, _error_body("not_found", "Not found.", "not_found_error"))

    def do_POST(self):
        path = self.path.split("?")[0]
        if path == "/api/v1/audit/exports":
            self._handle_audit_export_create()
            return
        if path != "/v1/chat/completions":
            self._send_json(404, _error_body("not_found", "Not found.", "not_found_error"))
            return
        self._handle_chat()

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
        if body.get("stream") is True:
            self._send_json(400, _error_body("unsupported_param", "stream is not supported in this build.", param="stream"), base_headers)
            return
        if body.get("n") not in (None, 1):
            self._send_json(400, _error_body("unsupported_param", "n must be 1 in this version.", param="n"), base_headers)
            return

        conversation_id = str(
            body.get("conversation_id")
            or self.headers.get("X-ONDS-Conversation-Id")
            or "default"
        )[:128]
        effective_model = model
        sticky_model = cfg.conversation_routes.get(conversation_id)
        if sticky_model and sticky_model in cfg.allowed_models:
            effective_model = sticky_model
        if cfg.detect is None:
            self._audit(cfg, request_id, actor, conversation_id, model, None, 503, "failed", "detection_unavailable", started, {})
            self._send_json(503, _error_body("detection_unavailable", "Anonymisation is not available. The request was stopped.", "server_error"), base_headers)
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
            if isinstance(body.get("tools"), list):
                masked_tools = []
                for t in body["tools"]:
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
                        masked_sha=masked_hash("|".join(masked_texts)) if masked_texts else None)
            self._send_json(503, _error_body("detection_unavailable", "Anonymisation is not available. The request was stopped.", "server_error"), base_headers)
            return

        # 1.5) Screen masked input with guardrail probes (allow/block/reroute).
        guardrail_result: dict[str, Any] | None = None
        guardrail_event: str | None = None
        screen_skipped = False
        route_to_model: str | None = None
        sanitized_override = False
        if cfg.guardrails is not None:
            trigger = str(self.headers.get("X-ONDS-Trigger") or body.get("trigger") or "user")
            project_id = str(body.get("project_id") or "*")
            user_id = actor
            screen_text = " ".join(masked_texts)
            payload = {
                "workspace_id": cfg.workspace_id,
                "conversation_id": conversation_id,
                "request_id": request_id,
                "user_id": user_id,
                "stage": "inbound_prompt",
                "trigger": trigger,
                "project_id": project_id,
                "model": effective_model,
                "text": screen_text,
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
                                })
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
                            })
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
                                })
                    self._send_json(403, _error_body("policy_blocked", "Route target is not available.", "policy_error"), base_headers)
                    return
                route_to_model = candidate
                effective_model = candidate
                if cfg.route_stickiness:
                    cfg.conversation_routes[conversation_id] = candidate
                guardrail_event = "guardrail.routed"
            if decision == "sanitize" and isinstance(gr.get("sanitized_text"), str):
                # Replace the first user message content when possible.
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
                        "provider_unavailable", started, counts)
            self._send_json(503, _error_body("provider_unavailable", "No model provider is configured.", "server_error"), base_headers)
            return
        params = {k: body.get(k) for k in ("temperature", "top_p", "max_tokens", "stop", "response_format") if k in body}
        if masked_tools:
            params["tools"] = masked_tools
            if "tool_choice" in body:
                params["tool_choice"] = body["tool_choice"]
        try:
            out = cfg.provider.chat(effective_model, masked_messages, **params)
        except ProviderError as exc:
            code = str(exc)
            http_code = 429 if code == "provider_rate_limited" else (504 if code == "provider_timeout" else 502)
            safe_code = code if code in ("provider_rate_limited", "provider_timeout") else "provider_unavailable"
            self._audit(cfg, request_id, actor, conversation_id, model, None, http_code, "failed",
                        safe_code, started, counts, masked_sha=masked_hash("|".join(masked_texts)))
            self._send_json(http_code, _error_body(safe_code, "The model provider failed.", "server_error"), base_headers)
            return
        except Exception:
            self._audit(cfg, request_id, actor, conversation_id, model, None, 502, "failed",
                        "provider_unavailable", started, counts, masked_sha=masked_hash("|".join(masked_texts)))
            self._send_json(502, _error_body("provider_unavailable", "The model provider failed.", "server_error"), base_headers)
            return

        content_masked = out.get("content") or ""
        # 2.5) Optional outbound screening of the masked answer.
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
                    "project_id": str(body.get("project_id") or "*"),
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
                    started, counts, token_usage=usage, masked_sha=masked_hash("|".join(masked_texts)),
                    entity_total=entity_total, warnings=sorted(set(warnings)),
                    guardrail={
                        "decision": "blocked" if outbound_blocked else (guardrail_result.get("decision") if guardrail_result else "allow"),
                        "category": (guardrail_result or {}).get("category"),
                        "matched_rules": (guardrail_result or {}).get("matched_rules") or [],
                        "reason_code": reason_value,
                        "route_to_model": route_to_model,
                        "stage": "outbound_answer" if outbound_blocked else "inbound_prompt",
                        "screen_skipped": screen_skipped,
                        "event": audit_event,
                    })
        self._send_json(200, response, headers)

    def _audit(self, cfg: GatewayConfig, request_id: str, actor: str, conversation_id: str,
               model_requested: str, model_used: str | None, status: int, decision: str,
               reason_code: str | None, started: float, counts: dict[str, int],
               token_usage: dict | None = None, masked_sha: str | None = None,
               entity_total: int | None = None, warnings: list[str] | None = None,
               guardrail: dict[str, Any] | None = None) -> None:
        if not cfg.audit and not cfg.usage:
            return
        row = {
            "request_id": request_id,
            "actor": actor,
            "workspace_id": cfg.workspace_id,
            "conversation_id": conversation_id,
            "path": "/v1/chat/completions",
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
        if cfg.usage:
            try:
                cfg.usage.write(row)
            except Exception as exc:  # pragma: no cover - best effort
                import sys
                sys.stderr.write(f"[usage] write failed: {exc}\n")
        if cfg.audit:
            cfg.audit.write(row)


def make_server(cfg: GatewayConfig, host: str = "127.0.0.1", port: int = 8080) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), GatewayHandler)
    server.cfg = cfg  # type: ignore[attr-defined]
    return server
