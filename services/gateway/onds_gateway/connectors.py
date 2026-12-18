# OpenNodeShift — connectors, MCP and OpenAPI tools (AGPL-3.0-or-later)
"""Generic connector framework: MCP servers, OpenAPI imports and approvals.

See research/specs/connectors.md sections 3.3-3.13. State (connectors,
credentials encrypted through SecretStore, approvals) lives inside the gateway
process and can be saved as a JSON snapshot through ``on_change``.
Built here: MCP over Streamable HTTP and allowlisted stdio, OpenAPI 3.x JSON and
YAML import, native connectors (GitHub, Slack, Jira, Notion, Nextcloud), and
OAuth authorization code + PKCE S256 with token refresh. Not built yet: a
persistent approval database beyond the snapshot, and per-member credential
isolation beyond the workspace mode.

Safety rules implemented here:
- Credentials live in the secret store only; APIs return status, a masked
  label and a short fingerprint. The model never sees them.
- Writes, sends, deletes and pays default to `ask` (human approval). The
  organisation minimum cannot be lowered in this MVP.
- Unattended triggers (schedule, webhook, event, agent) can never `allow`
  send, delete or pay actions.
- Blocked and pending-review tools are removed from the tool list.
- Egress is limited to the connector host allowlist and blocks private,
  loopback, link-local and metadata addresses (unless the dev flag
  allow_local_hosts is set, used by local tests).
- Tool results and approval previews are masked through the detection
  service and screened by guardrails; audit rows hold ids, hashes and counts
  only.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from .detect_client import DetectClient, DetectError
from .guardrails_client import GuardrailClient, GuardrailError
from .yamlmini import parse_yaml
from .native import NATIVE_PROVIDERS, native_actions, build_native_request, provider_hosts

LEVEL_RANK = {"allow": 0, "ask": 1, "block": 2}
CLASSES = ("read", "write", "send", "delete", "pay")
PRESETS: dict[str, dict[str, str]] = {
    "never_ask": {"read": "allow", "write": "allow", "send": "allow", "delete": "allow", "pay": "allow"},
    "ask_important": {"read": "allow", "write": "allow", "send": "ask", "delete": "ask", "pay": "ask"},
    "ask_changes": {"read": "allow", "write": "ask", "send": "ask", "delete": "ask", "pay": "ask"},
    "always_ask": {"read": "ask", "write": "ask", "send": "ask", "delete": "ask", "pay": "ask"},
}
UNATTENDED_TRIGGERS = {"schedule", "webhook", "event", "agent"}
ATTENDED_TRIGGERS = {"user", "chat", "api", "manual"}
DEFAULT_APPROVAL_TTL = 900
MAX_ARGS_BYTES = 64 * 1024
MAX_ARG_STRING = 8000
MAX_RESULT_BYTES = 128 * 1024
MAX_RESPONSE_BYTES = 256 * 1024
MAX_OPENAPI_PATHS = 2000
MAX_OPENAPI_TOOLS = 100
MAX_MCP_TOOLS = 200
BLOCKED_HOSTNAMES = {"metadata.google.internal", "metadata", "instance-data"}
_SENSITIVE_HEADERS = {"authorization", "cookie", "proxied-authorization"}
_SCHEMA_KEYS = ("type", "enum", "items", "minimum", "maximum", "minLength", "maxLength",
                "pattern", "format", "default")


class ConnectorError(Exception):
    def __init__(self, code: str, message: str, http: int = 400, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http = http
        self.retryable = retryable

    def body(self) -> dict[str, Any]:
        return {"error": {"code": self.code, "message": self.message, "retryable": self.retryable}}


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _now() -> float:
    return time.time()


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _slug(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    s = re.sub(r"_+", "_", s)
    return (s or "tool")[:max_len]


def _mask_label(label: str | None) -> str:
    if not label:
        return "credential"
    if "@" in label:
        local, domain = label.split("@", 1)
        return (local[:1] or "u") + "***@" + domain
    return label[:1] + "***"


def _is_private_ip(ip: str) -> bool:
    import ipaddress

    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    return bool(addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
                or addr.is_reserved or addr.is_unspecified)


def _host_is_private(host: str) -> bool:
    import ipaddress

    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False  # hostname: checked when egress resolves DNS
    return _is_private_ip(host)


def _host_allowed(host: str, patterns: list[str]) -> bool:
    host = (host or "").lower().rstrip(".")
    if not host:
        return False
    for pat in patterns:
        p = pat.lower().rstrip(".")
        if p == host:
            return True
        if p.startswith("*.") and host.endswith(p[1:]) and host != p[2:]:
            return True
    return False


class SecretStore:
    """In-memory secret store. Values are AES-GCM encrypted when the
    cryptography package is available; the API never returns raw values."""

    def __init__(self, key_b64: str | None = None) -> None:
        self._values: dict[str, Any] = {}
        self._aead = None
        if key_b64:
            try:
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            except Exception as exc:
                raise RuntimeError("ONDS_SECRET_KEY is set but cryptography is not installed") from exc
            try:
                raw = base64.b64decode(key_b64, validate=True)
            except Exception:
                try:
                    # Accept URL-safe base64 as well (the command in .env.example).
                    raw = base64.urlsafe_b64decode(key_b64)
                except Exception as exc:
                    raise RuntimeError("ONDS_SECRET_KEY must be base64 for 32 bytes") from exc
            if len(raw) != 32:
                raise RuntimeError("ONDS_SECRET_KEY must decode to 32 bytes")
            self._aead = AESGCM(raw)
        else:
            try:
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM

                self._aead = AESGCM(AESGCM.generate_key(bit_length=256))
            except Exception:
                self._aead = None

    def put(self, ref: str, value: str) -> None:
        data = value.encode("utf-8")
        if self._aead is not None:
            nonce = secrets.token_bytes(12)
            self._values[ref] = (nonce, self._aead.encrypt(nonce, data, None))
        else:
            self._values[ref] = data

    def get(self, ref: str) -> str | None:
        stored = self._values.get(ref)
        if stored is None:
            return None
        if self._aead is not None:
            nonce, ct = stored
            try:
                return self._aead.decrypt(nonce, ct, None).decode("utf-8")
            except Exception:
                return None
        return stored.decode("utf-8")

    def delete(self, ref: str) -> None:
        self._values.pop(ref, None)

    def export_state(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for ref, stored in self._values.items():
            if self._aead is not None:
                nonce, ct = stored
                out[ref] = {"enc": base64.b64encode(nonce + ct).decode("ascii")}
            else:
                out[ref] = {"raw": base64.b64encode(stored).decode("ascii")}
        return out

    def import_state(self, state: dict[str, Any]) -> None:
        for ref, item in (state or {}).items():
            if not isinstance(item, dict):
                continue
            try:
                if "enc" in item:
                    blob = base64.b64decode(item["enc"])
                    self._values[ref] = (blob[:12], blob[12:])
                elif "raw" in item:
                    self._values[ref] = base64.b64decode(item["raw"])
            except Exception:
                continue


class ConnectorService:
    def __init__(self, workspace_id: str = "default", detect: DetectClient | None = None,
                 guardrails: GuardrailClient | None = None,
                 audit_cb: Callable[..., None] | None = None,
                 workspace_ids: list[str] | None = None,
                 allow_local_hosts: bool = False,
                 approval_ttl: int = DEFAULT_APPROVAL_TTL,
                 fetch_timeout: float = 10.0,
                 secret_key_b64: str | None = None,
                 on_change: Callable[[dict[str, Any]], None] | None = None,
                 initial: dict[str, Any] | None = None,
                 stdio_allowlist: list[str] | None = None) -> None:
        self.workspace_id = workspace_id
        self.detect = detect
        self.guardrails = guardrails
        self.audit_cb = audit_cb
        self.allow_local_hosts = allow_local_hosts
        self.approval_ttl = approval_ttl
        self.fetch_timeout = fetch_timeout
        self.secrets = SecretStore(secret_key_b64)
        self.on_change = on_change
        self.approval_listener: Callable[[dict[str, Any], str, dict[str, Any] | None], None] | None = None
        self.stdio_allowlist = [os.path.splitext(os.path.basename(c))[0].lower() for c in (stdio_allowlist or []) if c]
        self.org_min: dict[str, str] = {"read": "allow", "write": "ask", "send": "ask",
                                        "delete": "ask", "pay": "ask"}
        self.connectors: dict[str, dict[str, Any]] = {}
        self.approvals: dict[str, dict[str, Any]] = {}
        self.previews: dict[str, dict[str, Any]] = {}
        self.oauth_states: dict[str, dict[str, Any]] = {}
        self._tool_index: dict[str, tuple[str, str]] = {}
        self._actor_workspaces = {workspace_id} | set(workspace_ids or [])
        if isinstance(initial, dict):
            self.org_min.update(initial.get("org_min") or {})
            self.connectors = initial.get("connectors") if isinstance(initial.get("connectors"), dict) else {}
            self.approvals = initial.get("approvals") if isinstance(initial.get("approvals"), dict) else {}
            self.secrets.import_state(initial.get("secrets") or {})
            self._rebuild_index()

    def snapshot(self) -> dict[str, Any]:
        return {"connectors": self.connectors, "approvals": self.approvals,
                "org_min": self.org_min, "secrets": self.secrets.export_state()}

    def _changed(self) -> None:
        if self.on_change is not None:
            try:
                self.on_change(self.snapshot())
            except Exception:
                pass

    # ------------------------------------------------------------- audit
    def _emit(self, category: str, action: str, actor: str, target_type: str,
              target_id: str | None, decision: str = "allowed",
              reason_code: str | None = None, extra: dict[str, Any] | None = None,
              request_id: str | None = None) -> None:
        if self.audit_cb is None:
            return
        row: dict[str, Any] = {
            "request_id": request_id or ("req_" + secrets.token_hex(8)),
            "actor": actor,
            "workspace_id": self.workspace_id,
            "category": category,
            "event": f"{category}.{action}",
            "decision": decision,
            "reason_code": reason_code,
            "status": 200 if decision == "allowed" else 400,
            "target": {"type": target_type, "id": target_id},
        }
        if extra:
            row.update(extra)
        try:
            self.audit_cb(row)
        except Exception:
            pass

    # ----------------------------------------------------------- helpers
    def _connector(self, connector_id: str) -> dict[str, Any]:
        con = self.connectors.get(connector_id)
        if con is None or con["workspace_id"] not in self._actor_workspaces:
            raise ConnectorError("not_found", "The connector was not found.", 404)
        return con

    def _rebuild_index(self) -> None:
        self._tool_index = {}
        for con in self.connectors.values():
            for key, act in con["actions"].items():
                if act.get("review_state") == "confirmed" and not act.get("disabled"):
                    self._tool_index[act["tool_name"]] = (con["id"], key)

    def public_connector(self, con: dict[str, Any]) -> dict[str, Any]:
        cred = con.get("credential")
        pub_cred = None
        if cred:
            pub_cred = {k: cred.get(k) for k in ("type", "status", "account_label", "fingerprint",
                                                 "scopes", "last_used_at", "expires_at")}
        return {
            "id": con["id"],
            "object": "connector",
            "kind": con["kind"],
            "slug": con["slug"],
            "display_name": con["display_name"],
            "status": con["status"],
            "hosts": con["hosts"],
            "preset": con.get("preset", "ask_changes"),
            "credential_mode": con.get("credential_mode", "workspace"),
            "credential": pub_cred,
            "auth": con.get("auth_config") or {"type": con.get("auth_type", "bearer")},
            "transport": con.get("transport", "http"),
            "provider": con.get("provider"),
            "created_at": con["created_at"],
        }

    def public_action(self, con: dict[str, Any], action_key: str, actor: str,
                      trigger: str = "user") -> dict[str, Any]:
        act = con["actions"][action_key]
        return {
            "action_key": action_key,
            "tool_name": act["tool_name"],
            "title": act.get("title") or action_key,
            "class": act["class"],
            "default_level": act["default_level"],
            "review_state": act.get("review_state", "confirmed"),
            "level_override": act.get("level_override"),
            "effective_level": self.effective_level(actor, con, act, trigger),
            "input_schema": act["input_schema"],
        }

    # ---------------------------------------------------- effective level
    def effective_level(self, actor: str, con: dict[str, Any], act: dict[str, Any],
                        trigger: str = "user") -> str:
        cls = act["class"]
        levels = [self.org_min.get(cls, "ask")]
        override = act.get("level_override")
        if override:
            levels.append(override)
        else:
            preset = con.get("preset", "ask_changes")
            levels.append(PRESETS.get(preset, PRESETS["ask_changes"])[cls])
        member = con.get("member_overrides", {}).get(actor, {}).get(act["action_key"])
        if member:
            levels.append(member)
        if trigger in UNATTENDED_TRIGGERS and cls in ("send", "delete", "pay"):
            levels.append("ask")
        return max(levels, key=lambda lv: LEVEL_RANK[lv])

    # ------------------------------------------------------------ tool list
    def tool_list(self, actor: str, connector_ids: list[str] | None = None,
                  trigger: str = "user") -> list[dict[str, Any]]:
        """OpenAI function tools for the acting user. Blocked/pending actions are omitted."""
        out: list[dict[str, Any]] = []
        for con in self.connectors.values():
            if connector_ids is not None and con["id"] not in connector_ids:
                continue
            if not (con.get("credential") or con.get("transport") == "stdio") or con["status"] != "connected":
                continue
            for key, act in con["actions"].items():
                if act.get("review_state") != "confirmed" or act.get("disabled"):
                    continue
                level = self.effective_level(actor, con, act, trigger)
                if level == "block":
                    continue
                desc = str(act.get("title") or act["tool_name"])
                if level == "ask":
                    desc += " (a person must approve this action before it runs)"
                out.append({
                    "type": "function",
                    "function": {
                        "name": act["tool_name"],
                        "description": desc[:1024],
                        "parameters": act["input_schema"],
                    },
                })
        return out

    # -------------------------------------------------------- credentials
    def store_credential(self, actor: str, connector_id: str, ctype: str, secret: str,
                         account_label: str | None = None, scopes: list[str] | None = None,
                         request_id: str | None = None) -> dict[str, Any]:
        con = self._connector(connector_id)
        if not isinstance(secret, str) or not secret:
            raise ConnectorError("invalid_request", "secret is required.", 400)
        if ctype not in ("bearer", "api_key", "basic", "personal_access_token"):
            raise ConnectorError("invalid_request", "Unsupported credential type.", 400)
        cred_id = "cred_" + secrets.token_hex(6)
        ref = f"vault://connectors/{connector_id}/{cred_id}"
        self.secrets.put(ref, secret)
        cred = {
            "ref": ref,
            "type": ctype,
            "status": "active",
            "fingerprint": hashlib.sha256(secret.encode("utf-8")).hexdigest()[:8],
            "account_label": _mask_label(account_label),
            "scopes": list(scopes or []),
            "last_used_at": None,
            "expires_at": None,
            "owner": actor,
        }
        con["credential"] = cred
        con["auth_type"] = ctype
        con["status"] = "connected" if self._has_confirmed_action(con) else "pending_review"
        self._emit("connectors", "connected", actor, "connector", connector_id,
                   extra={"credential_mode": con.get("credential_mode", "workspace")}, request_id=request_id)
        self._changed()
        return self.public_connector(con)

    def _has_confirmed_action(self, con: dict[str, Any]) -> bool:
        return any(a.get("review_state") == "confirmed" and not a.get("disabled")
                   for a in con["actions"].values())

    def disconnect(self, actor: str, connector_id: str, request_id: str | None = None) -> dict[str, Any]:
        con = self._connector(connector_id)
        cred = con.get("credential")
        if cred:
            self.secrets.delete(cred["ref"])
            cred["status"] = "revoked"
        self._cancel_pending(connector_id, actor, "connector disconnected", request_id)
        con["status"] = "disconnected"
        self._emit("connectors", "disconnected", actor, "connector", connector_id, request_id=request_id)
        self._changed()
        return self.public_connector(con)

    def _credential_secret(self, con: dict[str, Any]) -> str:
        cred = con.get("credential")
        if not cred or cred.get("status") != "active":
            raise ConnectorError("connector_auth_failed", "The connector credential is not active.", 401)
        secret = self.secrets.get(cred["ref"])
        if not secret:
            cred["status"] = "needs_attention"
            raise ConnectorError("connector_auth_failed", "The connector credential is missing.", 401)
        return secret

    # ------------------------------------------------------------ OAuth
    def _oauth_form(self, url: str, form: dict[str, str], hosts: list[str],
                    request_id: str | None = None) -> dict[str, Any]:
        self._assert_egress(url, hosts)
        req = urllib.request.Request(
            url, data=urllib.parse.urlencode(form).encode("utf-8"),
            headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.fetch_timeout) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES).decode("utf-8", errors="replace")
            data = json.loads(raw)
        except Exception as exc:
            e = ConnectorError("oauth_failed", "The OAuth token request failed.", 502)
            e.reason = "oauth_failed"  # type: ignore[attr-defined]
            raise e from exc
        if not isinstance(data, dict) or not data.get("access_token"):
            e = ConnectorError("oauth_failed", "The OAuth provider returned no access token.", 502)
            e.reason = "oauth_failed"  # type: ignore[attr-defined]
            raise e
        return data

    @staticmethod
    def _pkce_challenge(verifier: str) -> str:
        digest = hashlib.sha256(verifier.encode("ascii")).digest()
        return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")

    def start_oauth(self, actor: str, connector_id: str, config: dict[str, Any],
                    request_id: str | None = None) -> dict[str, Any]:
        con = self._connector(connector_id)
        authorize_url = str(config.get("authorize_url") or "")
        token_url = str(config.get("token_url") or "")
        client_id = str(config.get("client_id") or "")
        redirect_uri = str(config.get("redirect_uri") or "")
        if not (authorize_url and token_url and client_id and redirect_uri):
            raise ConnectorError("invalid_request", "authorize_url, token_url, client_id and redirect_uri are required.", 400)
        for url in (authorize_url, token_url, redirect_uri):
            parsed = urllib.parse.urlparse(url)
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in ("https", "http") or not host:
                raise ConnectorError("invalid_request", "OAuth URLs must be http(s) URLs.", 400)
            if parsed.scheme == "http" and not (self.allow_local_hosts and host in ("127.0.0.1", "localhost")):
                raise ConnectorError("host_not_allowed", "OAuth URLs must use HTTPS.", 400)
        token_host = (urllib.parse.urlparse(token_url).hostname or "").lower()
        if token_host not in con["hosts"]:
            con["hosts"].append(token_host)
        scopes = config.get("scopes")
        if isinstance(scopes, list):
            scopes = " ".join(str(s) for s in scopes)
        scopes = str(scopes or "")
        state = secrets.token_urlsafe(24)
        verifier = secrets.token_urlsafe(48)
        state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
        self.oauth_states[state_hash] = {
            "connector_id": connector_id, "actor": actor, "verifier": verifier,
            "expires_ts": _now() + 600, "request_id": request_id,
            "config": {"authorize_url": authorize_url, "token_url": token_url, "client_id": client_id,
                       "client_secret": str(config.get("client_secret") or ""),
                       "redirect_uri": redirect_uri, "scopes": scopes, "token_host": token_host},
        }
        con["oauth_config"] = dict(self.oauth_states[state_hash]["config"])
        params = {
            "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
            "state": state, "code_challenge": self._pkce_challenge(verifier),
            "code_challenge_method": "S256",
        }
        if scopes:
            params["scope"] = scopes
        joiner = "&" if "?" in authorize_url else "?"
        self._emit("connectors", "oauth_started", actor, "connector", connector_id,
                   extra={"connector_id": connector_id, "trigger": "oauth"}, request_id=request_id)
        self._changed()
        return {"authorize_url": authorize_url + joiner + urllib.parse.urlencode(params),
                "state": state, "expires_at": _iso(_now() + 600)}

    def complete_oauth(self, code: str, state: str, request_id: str | None = None) -> dict[str, Any]:
        if not code or not state:
            raise ConnectorError("oauth_state_invalid", "code and state are required.", 400)
        state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
        entry = self.oauth_states.pop(state_hash, None)
        if entry is None or _now() > entry["expires_ts"]:
            raise ConnectorError("oauth_state_invalid", "The OAuth state is invalid or expired.", 400)
        con = self._connector(entry["connector_id"])
        cfg = entry["config"]
        form = {"grant_type": "authorization_code", "code": code, "redirect_uri": cfg["redirect_uri"],
                "client_id": cfg["client_id"], "code_verifier": entry["verifier"]}
        if cfg.get("client_secret"):
            form["client_secret"] = cfg["client_secret"]
        data = self._oauth_form(cfg["token_url"], form, con["hosts"], request_id)
        access = str(data["access_token"])
        refresh = str(data.get("refresh_token") or "")
        expires_in = data.get("expires_in")
        cred_id = "cred_" + secrets.token_hex(6)
        ref = f"vault://connectors/{con['id']}/{cred_id}"
        self.secrets.put(ref, access)
        refresh_ref = None
        if refresh:
            refresh_ref = ref + "_refresh"
            self.secrets.put(refresh_ref, refresh)
        expires_ts = None
        if isinstance(expires_in, (int, float)):
            expires_ts = _now() + float(expires_in)
        con["credential"] = {
            "ref": ref, "refresh_ref": refresh_ref, "type": "oauth2", "status": "active",
            "fingerprint": hashlib.sha256(access.encode("utf-8")).hexdigest()[:8],
            "account_label": "OAuth account", "scopes": (cfg.get("scopes") or "").split(),
            "last_used_at": None, "expires_at": _iso(expires_ts) if expires_ts else None,
            "expires_ts": expires_ts, "owner": entry["actor"],
        }
        con["auth_type"] = "oauth2"
        con["status"] = "connected" if self._has_confirmed_action(con) else "pending_review"
        self._emit("connectors", "connected", entry["actor"], "connector", con["id"],
                   extra={"credential_mode": "oauth2"}, request_id=request_id)
        self._changed()
        return self.public_connector(con)

    def _refresh_oauth(self, con: dict[str, Any]) -> None:
        cred = con.get("credential") or {}
        cfg = con.get("oauth_config") or {}
        refresh = self.secrets.get(cred.get("refresh_ref") or "")
        if not refresh or not cfg.get("token_url"):
            raise ConnectorError("connector_auth_failed", "The OAuth credential cannot be refreshed.", 401)
        form = {"grant_type": "refresh_token", "refresh_token": refresh, "client_id": cfg.get("client_id") or ""}
        if cfg.get("client_secret"):
            form["client_secret"] = cfg["client_secret"]
        try:
            data = self._oauth_form(cfg["token_url"], form, con["hosts"])
        except ConnectorError as exc:
            cred["status"] = "expired"
            self._cancel_pending(con["id"], "system", "oauth refresh failed", None)
            self._emit("connectors", "auth_failed", "system", "connector", con["id"],
                       decision="denied", reason_code="oauth_refresh_failed", extra={"connector_id": con["id"]})
            self._changed()
            raise ConnectorError("connector_auth_failed", "The OAuth credential expired. Reconnect it.", 401) from exc
        access = str(data["access_token"])
        self.secrets.put(cred["ref"], access)
        if data.get("refresh_token"):
            refresh_ref = cred.get("refresh_ref") or (cred["ref"] + "_refresh")
            cred["refresh_ref"] = refresh_ref
            self.secrets.put(refresh_ref, str(data["refresh_token"]))
        cred["fingerprint"] = hashlib.sha256(access.encode("utf-8")).hexdigest()[:8]
        cred["status"] = "active"
        if isinstance(data.get("expires_in"), (int, float)):
            cred["expires_ts"] = _now() + float(data["expires_in"])
            cred["expires_at"] = _iso(cred["expires_ts"])
        self._changed()

    def _maybe_refresh_oauth(self, con: dict[str, Any]) -> None:
        cred = con.get("credential") or {}
        if cred.get("type") != "oauth2":
            return
        if cred.get("status") != "active":
            return
        expires_ts = cred.get("expires_ts")
        if isinstance(expires_ts, (int, float)) and _now() >= expires_ts - 120:
            if cred.get("refresh_ref"):
                self._refresh_oauth(con)
            else:
                cred["status"] = "expired"
                self._changed()

    def _auth_parts(self, con: dict[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
        """Return (headers, query) for the credential. Never logged or returned."""
        self._maybe_refresh_oauth(con)
        secret = self._credential_secret(con)
        cfg = con.get("auth_config") or {}
        headers: dict[str, str] = {}
        query: dict[str, str] = {}
        atype = cfg.get("type") or con.get("auth_type") or "bearer"
        if atype == "api_key":
            key_name = cfg.get("name") or "X-API-Key"
            if str(cfg.get("in", "header")).lower() == "query":
                query[key_name] = secret
            else:
                headers[key_name] = secret
        elif atype == "basic":
            token = base64.b64encode(secret.encode("utf-8")).decode("ascii")
            headers["Authorization"] = "Basic " + token
        else:
            headers["Authorization"] = "Bearer " + secret
        return headers, query

    # ------------------------------------------------------------ egress
    @staticmethod
    def _egress_blocked() -> ConnectorError:
        e = ConnectorError("connector_source_error", "egress_blocked", 502)
        e.reason = "egress_blocked"  # type: ignore[attr-defined]
        return e

    def _assert_egress(self, url: str, hosts: list[str]) -> None:
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower()
        scheme = (parsed.scheme or "").lower()
        if host in BLOCKED_HOSTNAMES:
            raise self._egress_blocked()
        if scheme != "https":
            if not (self.allow_local_hosts and scheme == "http" and host in ("127.0.0.1", "localhost")):
                raise self._egress_blocked()
        if not _host_allowed(host, hosts):
            raise self._egress_blocked()
        if self.allow_local_hosts and host in ("127.0.0.1", "localhost"):
            return
        if host in ("localhost",) or host.endswith(".localhost"):
            raise self._egress_blocked()
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if scheme == "https" else 80),
                                       type=socket.SOCK_STREAM)
        except Exception as exc:
            raise self._egress_blocked() from exc
        for info in infos:
            ip = info[4][0]
            if _is_private_ip(ip):
                raise self._egress_blocked()

    def _http(self, method: str, url: str, headers: dict[str, str], body: bytes | None,
              timeout: float) -> tuple[int, str, bool]:
        data = body if method not in ("GET", "HEAD") else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read(MAX_RESPONSE_BYTES + 1)
                truncated = len(raw) > MAX_RESPONSE_BYTES
                return resp.status, raw[:MAX_RESPONSE_BYTES].decode("utf-8", errors="replace"), truncated
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                exc.read(4096)
            except Exception:
                pass
            if status in (401, 403):
                raise ConnectorError("connector_auth_failed", "The source rejected the credential.", 502) from exc
            if status == 429:
                e = ConnectorError("connector_rate_limited", "The source rate-limited the call.", 429, True)
                e.reason = "connector_rate_limited"  # type: ignore[attr-defined]
                raise e from exc
            e = ConnectorError("connector_source_error", f"The source returned HTTP {status}.", 502)
            e.reason = "connector_source_error"  # type: ignore[attr-defined]
            e.http_status = status  # type: ignore[attr-defined]
            raise e from exc
        except socket.timeout as exc:
            raise ConnectorError("connector_timeout", "The source call timed out.", 504, True) from exc
        except TimeoutError as exc:
            raise ConnectorError("connector_timeout", "The source call timed out.", 504, True) from exc
        except urllib.error.URLError as exc:
            if isinstance(getattr(exc, "reason", None), (socket.timeout, TimeoutError)):
                raise ConnectorError("connector_timeout", "The source call timed out.", 504, True) from exc
            raise ConnectorError("connector_source_error", "The source is not reachable.", 502) from exc
        except Exception as exc:
            raise ConnectorError("connector_source_error", "The source call failed.", 502) from exc

    # --------------------------------------------------------- MCP client
    def _mcp_stdio_batch(self, con: dict[str, Any], requests: list[dict[str, Any]],
                         timeout: float = 10.0) -> dict[int, dict[str, Any]]:
        """Run one stdio MCP exchange: write JSON lines, read JSON lines, stop."""
        cmd = [str(c) for c in con.get("command") or []]
        if not cmd:
            raise ConnectorError("connector_source_error", "The MCP command is not configured.", 502)
        env = {"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
               "HOME": os.environ.get("HOME", ""), "PYTHONIOENCODING": "utf-8"}
        raw_env = self.secrets.get(con.get("env_ref") or "") if con.get("env_ref") else None
        if raw_env:
            try:
                env.update({str(k): str(v) for k, v in json.loads(raw_env).items()})
            except Exception:
                pass
        try:
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, text=True, encoding="utf-8", env=env)
        except Exception as exc:
            e = ConnectorError("connector_source_error", "The MCP command could not start.", 502)
            e.reason = "stdio_start_failed"  # type: ignore[attr-defined]
            raise e from exc
        payload = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n"
        try:
            out, _ = proc.communicate(payload, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            try:
                proc.communicate(timeout=2)
            except Exception:
                pass
            raise ConnectorError("connector_timeout", "The MCP server timed out.", 504) from exc
        finally:
            if proc.poll() is None:
                proc.kill()
        responses: dict[int, dict[str, Any]] = {}
        for line in (out or "").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            if obj.get("method") and "result" not in obj and "error" not in obj:
                self._emit("connectors", "mcp_server_request_refused", "gateway", "mcp_server", con["id"],
                           decision="blocked", reason_code="server_request_refused",
                           extra={"method": str(obj.get("method"))[:64], "server_id": con["id"]})
                raise ConnectorError("connector_source_error", "The MCP server sent a refused request.", 502)
            rid = obj.get("id")
            if isinstance(rid, int):
                responses[rid] = obj
        return responses

    def _mcp_rpc(self, url: str, headers: dict[str, str], method: str, params: dict[str, Any],
                 hosts: list[str], req_id: int = 1, timeout: float | None = None) -> dict[str, Any]:
        self._assert_egress(url, hosts)
        body = json.dumps({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params},
                          ensure_ascii=False).encode("utf-8")
        h = {"Content-Type": "application/json", "Accept": "application/json"}
        h.update(headers)
        _, text, _ = self._http("POST", url, h, body, timeout or self.fetch_timeout)
        try:
            data = json.loads(text)
        except Exception as exc:
            raise ConnectorError("connector_source_error", "The MCP server returned an invalid response.", 502) from exc
        if isinstance(data, dict) and data.get("method") and "result" not in data and "error" not in data:
            # Server-initiated request (sampling, elicitation, roots): refuse it.
            self._emit("connectors", "mcp_server_request_refused", "gateway", "mcp_server", url,
                       decision="blocked", reason_code="server_request_refused",
                       extra={"method": str(data.get("method"))[:64]})
            raise ConnectorError("connector_source_error", "The MCP server sent a refused request.", 502)
        if isinstance(data, dict) and data.get("error"):
            raise ConnectorError("connector_source_error", "The MCP server returned an error.", 502)
        return data if isinstance(data, dict) else {}

    def _mcp_tool_call(self, con: dict[str, Any], act: dict[str, Any], args: dict[str, Any]) -> str:
        if con.get("transport") == "stdio":
            responses = self._mcp_stdio_batch(con, [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "opennodeshift", "version": "0.1.0"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                 "params": {"name": act["mcp_tool"], "arguments": args}},
            ], timeout=min(30.0, max(1.0, self.fetch_timeout)))
            data = responses.get(2) or {}
        else:
            headers, _ = self._auth_parts(con)
            headers.update(con.get("extra_headers") or {})
            url = con["server_url"]
            data = self._mcp_rpc(url, headers, "tools/call",
                                 {"name": act["mcp_tool"], "arguments": args}, con["hosts"], req_id=2)
        if isinstance(data, dict) and data.get("error"):
            raise ConnectorError("connector_source_error", "The MCP server returned an error.", 502)
        result = data.get("result") if isinstance(data, dict) else {}
        result = result or {}
        content = result.get("content") if isinstance(result, dict) else None
        parts: list[str] = []
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif isinstance(item, dict) and item.get("type") in ("image", "resource"):
                    parts.append(f"[{item.get('type')} content omitted]")
        if not parts and isinstance(result, dict):
            parts.append(json.dumps(result, ensure_ascii=False))
        return "\n".join(parts)

    def _mcp_list_tools(self, con: dict[str, Any], headers: dict[str, str]) -> list[dict[str, Any]]:
        if con.get("transport") == "stdio":
            responses = self._mcp_stdio_batch(con, [
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                    "protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "opennodeshift", "version": "0.1.0"}}},
                {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            ], timeout=min(15.0, max(1.0, self.fetch_timeout)))
            init = responses.get(1) or {}
            if not isinstance(init.get("result"), dict):
                raise ConnectorError("connector_source_error", "The MCP server did not answer initialize.", 502)
            data = responses.get(2) or {}
            if isinstance(data, dict) and data.get("error"):
                raise ConnectorError("connector_source_error", "The MCP server returned an error.", 502)
            result = data.get("result") or {}
            items = result.get("tools") if isinstance(result, dict) else None
            return [t for t in (items or []) if isinstance(t, dict) and isinstance(t.get("name"), str)][:MAX_MCP_TOOLS]
        url = con["server_url"]
        hosts = con["hosts"]
        init = self._mcp_rpc(url, headers, "initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "opennodeshift", "version": "0.1.0"},
        }, hosts, req_id=1)
        if not isinstance(init.get("result"), dict):
            raise ConnectorError("connector_source_error", "The MCP server did not answer initialize.", 502)
        tools: list[dict[str, Any]] = []
        cursor = None
        for page in range(10):
            params: dict[str, Any] = {} if cursor is None else {"cursor": cursor}
            data = self._mcp_rpc(url, headers, "tools/list", params, hosts, req_id=10 + page)
            result = data.get("result") or {}
            items = result.get("tools") if isinstance(result, dict) else None
            if isinstance(items, list):
                for t in items:
                    if isinstance(t, dict) and isinstance(t.get("name"), str):
                        tools.append(t)
            cursor = result.get("nextCursor") if isinstance(result, dict) else None
            if not cursor or len(tools) >= MAX_MCP_TOOLS:
                break
        return tools[:MAX_MCP_TOOLS]

    @staticmethod
    def _mcp_class(tool: dict[str, Any]) -> tuple[str, str]:
        ann = tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}
        if ann.get("destructiveHint") is True:
            return "delete", "ask"
        if ann.get("readOnlyHint") is True:
            return "read", "allow"
        return "write", "ask"

    @staticmethod
    def _mcp_normalize_schema(schema: Any) -> dict[str, Any]:
        if not isinstance(schema, dict):
            return {"type": "object", "properties": {}, "additionalProperties": False}
        out = json.loads(json.dumps(schema))
        out.setdefault("type", "object")
        if out.get("type") == "object":
            out.setdefault("properties", {})
            out["additionalProperties"] = False
        return out

    def _mcp_action_from_tool(self, tool: dict[str, Any], slug: str, used: set[str]) -> dict[str, Any]:
        raw_name = tool["name"]
        cls, default = self._mcp_class(tool)
        base = "mcp.%s.%s" % (slug, _slug(raw_name, 48))
        tool_name = base
        n = 2
        while tool_name in used:
            tool_name = base[:58] + f"_{n}"
            n += 1
        used.add(tool_name)
        desc = re.sub(r"<[^>]+>", "", str(tool.get("description") or ""))[:512]
        schema = self._mcp_normalize_schema(tool.get("inputSchema"))
        manifest = {
            "name": raw_name, "description": desc, "inputSchema": schema,
            "annotations": tool.get("annotations") or {},
        }
        return {
            "action_key": _slug(raw_name, 64),
            "tool_name": tool_name,
            "title": desc or raw_name,
            "class": cls,
            "default_level": default,
            "review_state": "pending_review",
            "mcp_tool": raw_name,
            "input_schema": schema,
            "output_schema": {},
            "manifest_hash": _sha256(_canonical(manifest)),
        }

    def add_mcp_server(self, actor: str, name: str, url: str, secret: str | None = None,
                       auth_type: str = "bearer", tool_allowlist: list[str] | None = None,
                       request_id: str | None = None, transport: str = "http",
                       command: list[str] | None = None,
                       env: dict[str, str] | None = None) -> dict[str, Any]:
        if not isinstance(name, str) or not name.strip():
            raise ConnectorError("invalid_request", "name is required.", 400)
        slug = self._unique_slug(_slug(name, 24))
        server_id = "con_" + secrets.token_hex(6)
        con: dict[str, Any] = {
            "id": server_id, "workspace_id": self.workspace_id, "kind": "mcp", "slug": slug,
            "display_name": name.strip(), "status": "pending_review", "hosts": [],
            "auth_type": auth_type, "auth_config": {"type": auth_type},
            "credential_mode": "workspace", "preset": "ask_changes", "actions": {},
            "member_overrides": {}, "created_by": actor, "created_at": _iso(_now()),
            "tool_allowlist": tool_allowlist if isinstance(tool_allowlist, list) else None,
        }
        if transport == "stdio":
            if not isinstance(command, list) or not command or not all(isinstance(c, str) and c for c in command):
                raise ConnectorError("invalid_request", "command must be a non-empty list of strings.", 400)
            base = os.path.splitext(os.path.basename(command[0]))[0].lower()
            if base not in self.stdio_allowlist and command[0].lower() not in self.stdio_allowlist:
                raise ConnectorError("stdio_command_not_allowed", "The stdio command is not in the admin allowlist.", 400)
            con["transport"] = "stdio"
            con["command"] = [str(c) for c in command]
            con["server_url"] = ""
            env_map = {str(k): str(v) for k, v in (env or {}).items()} if isinstance(env, dict) else {}
            if env_map:
                ref = f"vault://connectors/{server_id}/env"
                self.secrets.put(ref, json.dumps(env_map))
                con["env_ref"] = ref
        else:
            parsed = urllib.parse.urlparse(url or "")
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in ("https", "http") or not host:
                raise ConnectorError("invalid_request", "url must be an http(s) URL.", 400)
            if parsed.scheme == "http" and not (self.allow_local_hosts and host in ("127.0.0.1", "localhost")):
                raise ConnectorError("host_not_allowed", "Only HTTPS MCP URLs are accepted.", 400)
            if host in BLOCKED_HOSTNAMES or (not self.allow_local_hosts and (host == "localhost" or _host_is_private(host))):
                raise ConnectorError("host_not_allowed", "The MCP host is not allowed.", 400)
            if parsed.username or parsed.password or parsed.query:
                raise ConnectorError("invalid_request", "url must not contain credentials or query.", 400)
            con["transport"] = "http"
            con["hosts"] = [host]
            con["server_url"] = url
        if secret:
            ref = f"vault://connectors/{server_id}/cred_mcp"
            self.secrets.put(ref, secret)
            con["credential"] = {
                "ref": ref, "type": auth_type,
                "status": "active", "fingerprint": hashlib.sha256(secret.encode()).hexdigest()[:8],
                "account_label": "MCP server", "scopes": [], "last_used_at": None, "expires_at": None,
                "owner": actor,
            }
        self.connectors[server_id] = con
        self._emit("connectors", "mcp_server_added", actor, "mcp_server", server_id,
                   extra={"server_id": server_id, "kind": "mcp"}, request_id=request_id)
        try:
            tools = self._discover_mcp_tools(con)
        except ConnectorError as exc:
            con["status"] = "needs_attention"
            self._changed()
            return {"server": self.public_connector(con), "tools": [], "error": {"code": exc.code, "message": "Discovery failed."}}
        self._changed()
        return {"server": self.public_connector(con), "tools": tools, "count": len(tools),
                "note": "Review and confirm tools before they can be called."}

    def _unique_slug(self, base: str) -> str:
        existing = {c["slug"] for c in self.connectors.values()}
        if base not in existing:
            return base
        n = 2
        while f"{base}_{n}" in existing:
            n += 1
        return f"{base}_{n}"

    def _discover_mcp_tools(self, con: dict[str, Any]) -> list[dict[str, Any]]:
        headers: dict[str, str] = {}
        if con.get("credential"):
            headers, _ = self._auth_parts(con)
        raw_tools = self._mcp_list_tools(con, headers)
        allow = con.get("tool_allowlist")
        if allow:
            raw_tools = [t for t in raw_tools if t.get("name") in allow]
        used = {a["tool_name"] for a in con["actions"].values()}
        new_actions: dict[str, dict[str, Any]] = {}
        for tool in raw_tools:
            key = _slug(tool["name"], 64)
            if key in new_actions:
                key = key[:58] + "_" + secrets.token_hex(2)
            old = con["actions"].get(key)
            fresh = self._mcp_action_from_tool(tool, con["slug"], used)
            if old and old.get("manifest_hash") == fresh["manifest_hash"]:
                new_actions[key] = old
            elif old:
                # Changed tool returns to pending_review.
                fresh["level_override"] = old.get("level_override")
                new_actions[key] = fresh
            else:
                new_actions[key] = fresh
        for key, old in con["actions"].items():
            if key not in new_actions:
                old = dict(old)
                old["disabled"] = True
                new_actions[key] = old
        con["actions"] = new_actions
        self._rebuild_index()
        return [self.public_action(con, k, con.get("created_by", "system")) for k in new_actions]

    def discover_mcp(self, actor: str, server_id: str, request_id: str | None = None) -> dict[str, Any]:
        con = self._connector(server_id)
        if con["kind"] != "mcp":
            raise ConnectorError("invalid_request", "The connector is not an MCP server.", 400)
        old_hashes = {k: a.get("manifest_hash") for k, a in con["actions"].items()}
        old_review = {k: a.get("review_state") for k, a in con["actions"].items()}
        try:
            tools = self._discover_mcp_tools(con)
        except ConnectorError:
            con["status"] = "needs_attention"
            self._changed()
            raise
        changed = [k for k, a in con["actions"].items()
                   if old_hashes.get(k) != a.get("manifest_hash") and old_review.get(k) != "pending_review"]
        if changed:
            self._emit("connectors", "mcp_tool_list_changed", actor, "mcp_server", server_id,
                       extra={"server_id": server_id, "changed": len(changed), "tool_count": len(tools)},
                       request_id=request_id)
        self._changed()
        return {"server": self.public_connector(con),
                "tools": [self.public_action(con, k, actor) for k in con["actions"]],
                "changed": changed, "count": len(tools),
                "note": "Changed or new tools stay pending until an admin confirms them."}

    def confirm_mcp_tools(self, actor: str, server_id: str, tool_names: list[str] | None = None,
                          confirm_all_read_only: bool = False, request_id: str | None = None) -> dict[str, Any]:
        con = self._connector(server_id)
        confirmed = []
        for key, act in con["actions"].items():
            if act.get("disabled") or act.get("review_state") == "confirmed":
                continue
            if tool_names and (key in tool_names or act["mcp_tool"] in tool_names or act["tool_name"] in tool_names):
                act["review_state"] = "confirmed"
                confirmed.append(key)
            elif confirm_all_read_only and act["class"] == "read":
                act["review_state"] = "confirmed"
                confirmed.append(key)
        if confirmed:
            self._rebuild_index()
            if con.get("credential") or con.get("transport") == "stdio":
                con["status"] = "connected"
            self._emit("connectors", "mcp_tool_list_changed", actor, "mcp_server", server_id,
                       extra={"server_id": server_id, "confirmed": len(confirmed)}, request_id=request_id)
            self._changed()
        return {"server": self.public_connector(con),
                "confirmed": confirmed,
                "tools": [self.public_action(con, k, actor) for k in con["actions"]]}

    # ---------------------------------------------------- native connectors
    def add_native_connector(self, actor: str, provider: str, name: str | None = None,
                             base_url: str | None = None, request_id: str | None = None) -> dict[str, Any]:
        provider = str(provider or "").lower()
        spec = NATIVE_PROVIDERS.get(provider)
        if spec is None:
            raise ConnectorError("invalid_request", "Unknown native provider. Use github, slack, jira, notion or nextcloud.", 400)
        url = (base_url or spec["base_url"]).rstrip("/")
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("https", "http") or not host:
            raise ConnectorError("invalid_request", "base_url must be an http(s) URL.", 400)
        if parsed.scheme == "http" and not (self.allow_local_hosts and host in ("127.0.0.1", "localhost")):
            raise ConnectorError("host_not_allowed", "Native base_url must use HTTPS.", 400)
        if host in BLOCKED_HOSTNAMES or (not self.allow_local_hosts and host == "localhost" or
                                         (not self.allow_local_hosts and _host_is_private(host))):
            raise ConnectorError("host_not_allowed", "The connector host is not allowed.", 400)
        if parsed.username or parsed.password or parsed.query:
            raise ConnectorError("invalid_request", "base_url must not contain credentials or query.", 400)
        slug = self._unique_slug(_slug(name or spec["title"], 24))
        con_id = "con_" + secrets.token_hex(6)
        con = {
            "id": con_id, "workspace_id": self.workspace_id, "kind": "native", "provider": provider,
            "slug": slug, "display_name": (name or spec["title"]).strip(), "status": "needs_credential",
            "hosts": provider_hosts(provider, url), "server_url": url,
            "auth_type": spec["auth"], "auth_config": {"type": spec["auth"]},
            "credential_mode": "workspace", "preset": "ask_changes",
            "actions": native_actions(provider, slug), "member_overrides": {},
            "created_by": actor, "created_at": _iso(_now()),
        }
        self.connectors[con_id] = con
        self._rebuild_index()
        self._emit("connectors", "native_added", actor, "connector", con_id,
                   extra={"connector_id": con_id, "kind": "native"}, request_id=request_id)
        self._changed()
        return {"connector": self.public_connector(con),
                "tools": [self.public_action(con, k, actor) for k in con["actions"]]}

    # ----------------------------------------------------- OpenAPI import
    @staticmethod
    def _parse_openapi(spec: Any) -> dict[str, Any]:
        if isinstance(spec, str):
            try:
                spec = json.loads(spec)
            except Exception:
                try:
                    spec = parse_yaml(spec)
                except Exception as exc:
                    raise ConnectorError("unsupported_format", "Send the OpenAPI spec as JSON or YAML.", 400) from exc
        if not isinstance(spec, dict):
            raise ConnectorError("invalid_spec", "The OpenAPI spec must be an object.", 400)
        if "swagger" in spec:
            raise ConnectorError("unsupported_openapi_version", "Swagger/OpenAPI 2.0 is not supported. Convert to 3.x.", 400)
        version = str(spec.get("openapi") or "")
        if not (version.startswith("3.0") or version.startswith("3.1")):
            raise ConnectorError("unsupported_openapi_version", "Only OpenAPI 3.0.x and 3.1.x are supported.", 400)
        return spec

    @staticmethod
    def _has_external_ref(node: Any, depth: int = 0) -> bool:
        if depth > 20:
            return False
        if isinstance(node, dict):
            ref = node.get("$ref")
            if isinstance(ref, str) and not ref.startswith("#/"):
                return True
            return any(ConnectorService._has_external_ref(v, depth + 1) for v in node.values())
        if isinstance(node, list):
            return any(ConnectorService._has_external_ref(v, depth + 1) for v in node)
        return False

    @staticmethod
    def _resolve_ref(spec: dict[str, Any], node: Any, depth: int = 0, seen: set[str] | None = None) -> Any:
        if depth > 20:
            return {}
        if isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                raise ConnectorError("external_ref", "External $ref is not supported.", 400)
            if seen is None:
                seen = set()
            if ref in seen or len(seen) >= 20:
                return {"type": "object", "additionalProperties": True}
            seen = seen | {ref}
            cur: Any = spec
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    return {}
            return ConnectorService._resolve_ref(spec, cur, depth + 1, seen)
        if isinstance(node, dict):
            return {k: ConnectorService._resolve_ref(spec, v, depth + 1, seen) for k, v in node.items()}
        if isinstance(node, list):
            return [ConnectorService._resolve_ref(spec, v, depth + 1, seen) for v in node]
        return node

    @staticmethod
    def _schema_from_param(p: dict[str, Any]) -> dict[str, Any]:
        src = p.get("schema") if isinstance(p.get("schema"), dict) else {}
        if "$ref" in src:
            src = {}
        out: dict[str, Any] = {}
        for k in _SCHEMA_KEYS:
            if k in src:
                out[k] = src[k]
        if "type" not in out:
            out["type"] = "string"
        if isinstance(p.get("description"), str) and p["description"]:
            out["description"] = p["description"][:300]
        if isinstance(out.get("pattern"), str) and len(out["pattern"]) > 200:
            out.pop("pattern", None)
        return out

    def _openapi_host_ok(self, url: str) -> tuple[bool, str]:
        try:
            parsed = urllib.parse.urlparse(url)
        except Exception:
            return False, "host_not_allowed"
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" and not (self.allow_local_hosts and parsed.scheme == "http"
                                             and host in ("127.0.0.1", "localhost")):
            return False, "host_not_allowed"
        if not host or host in BLOCKED_HOSTNAMES:
            return False, "host_not_allowed"
        if host == "localhost" or host.endswith(".localhost"):
            if not self.allow_local_hosts:
                return False, "host_not_allowed"
        if "{" in parsed.netloc or "}" in parsed.netloc:
            return False, "server_variables_required"
        import ipaddress

        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None  # hostname: DNS is checked at egress time
        if ip is not None and not self.allow_local_hosts and _is_private_ip(host):
            return False, "host_not_allowed"
        return True, ""

    def preview_openapi(self, actor: str, spec: Any, name: str | None = None,
                        existing_connector_id: str | None = None,
                        request_id: str | None = None) -> dict[str, Any]:
        spec = self._parse_openapi(spec)
        paths = spec.get("paths")
        if not isinstance(paths, dict) or not paths:
            raise ConnectorError("invalid_spec", "The spec has no paths.", 400)
        if len(paths) > MAX_OPENAPI_PATHS:
            raise ConnectorError("invalid_spec", "The spec has too many paths (max 2000).", 400)
        servers = spec.get("servers") if isinstance(spec.get("servers"), list) else []
        base_url = None
        excluded: list[dict[str, Any]] = []
        if servers and isinstance(servers[0], dict) and isinstance(servers[0].get("url"), str):
            base_url = servers[0]["url"].rstrip("/")
            if base_url.startswith("/"):
                base_url = None
        if not base_url:
            raise ConnectorError("invalid_spec", "At least one server URL is required.", 400)
        ok, reason = self._openapi_host_ok(base_url)
        if not ok:
            raise ConnectorError("host_not_allowed", "The server host is not allowed at preview.", 400)
        parsed_base = urllib.parse.urlparse(base_url)
        hosts = [parsed_base.hostname or ""]
        auth_config: dict[str, Any] = {"type": "bearer"}
        title = str((spec.get("info") or {}).get("title") or "OpenAPI connector")
        # Security scheme (one supported scheme).
        schemes = ((spec.get("components") or {}).get("securitySchemes") or {})
        if isinstance(schemes, dict):
            for sname, sch in schemes.items():
                if not isinstance(sch, dict):
                    continue
                st = sch.get("type")
                if st == "openIdConnect":
                    continue
                if st == "apiKey" and sch.get("in") in ("header", "query") and sch.get("name"):
                    auth_config = {"type": "api_key", "in": sch["in"], "name": str(sch["name"])}
                elif st == "http" and str(sch.get("scheme", "")).lower() == "basic":
                    auth_config = {"type": "basic"}
                elif st in ("http", "oauth2"):
                    auth_config = {"type": "bearer"}
                break
        methods = ("get", "put", "post", "delete", "patch", "head", "options")
        tools: list[dict[str, Any]] = []
        used_names: set[str] = set()
        connector_id = existing_connector_id
        slug = None
        if existing_connector_id:
            slug = self._connector(existing_connector_id)["slug"]
        else:
            slug = _slug(name or title, 24)
        for raw_path, path_item in paths.items():
            if not isinstance(path_item, dict):
                continue
            path_params_common = path_item.get("parameters") if isinstance(path_item.get("parameters"), list) else []
            for method in methods:
                op = path_item.get(method)
                if not isinstance(op, dict):
                    continue
                op_id = str(op.get("operationId") or ("m_" + method + "_" + raw_path))
                if op.get("deprecated") is True:
                    excluded.append({"method": method.upper(), "path": raw_path, "reason": "deprecated", "operation_id": op_id})
                    continue
                if self._has_external_ref(op):
                    excluded.append({"method": method.upper(), "path": raw_path, "reason": "external_ref", "operation_id": op_id})
                    continue
                if len(tools) >= MAX_OPENAPI_TOOLS:
                    excluded.append({"method": method.upper(), "path": raw_path, "reason": "limit", "operation_id": op_id})
                    continue
                # Per-operation server override must use an approved host.
                op_url = base_url
                if isinstance(op.get("servers"), list) and op["servers"] and isinstance(op["servers"][0], dict):
                    cand = str(op["servers"][0].get("url") or "").rstrip("/")
                    if cand:
                        if not self._openapi_host_ok(cand)[0] or urllib.parse.urlparse(cand).hostname not in hosts:
                            excluded.append({"method": method.upper(), "path": raw_path, "reason": "host_not_allowed", "operation_id": op_id})
                            continue
                        op_url = cand
                try:
                    op = self._resolve_ref(spec, op)
                    params = list(self._resolve_ref(spec, path_params_common)) + list(op.get("parameters") or [])
                except ConnectorError as exc:
                    excluded.append({"method": method.upper(), "path": raw_path, "reason": exc.code, "operation_id": op_id})
                    continue
                props: dict[str, Any] = {}
                required: list[str] = []
                path_params: list[str] = []
                query_params: list[str] = []
                for p in params:
                    if not isinstance(p, dict) or not isinstance(p.get("name"), str):
                        continue
                    pname = p["name"]
                    if pname.lower() in _SENSITIVE_HEADERS or pname.lower() in ("x-api-key",):
                        continue
                    pin = p.get("in")
                    if pin == "header":
                        continue  # headers are not exposed to the model
                    if pin not in ("path", "query"):
                        continue
                    if pin == "path":
                        path_params.append(pname)
                    else:
                        query_params.append(pname)
                    props[pname] = self._schema_from_param(p)
                    if p.get("required") is True or pin == "path":
                        required.append(pname)
                body_props: list[str] = []
                body_required: list[str] = []
                rb = op.get("requestBody")
                if isinstance(rb, dict):
                    try:
                        rb = self._resolve_ref(spec, rb)
                    except ConnectorError as exc:
                        excluded.append({"method": method.upper(), "path": raw_path, "reason": exc.code, "operation_id": op_id})
                        continue
                    content = rb.get("content") if isinstance(rb.get("content"), dict) else {}
                    if content:
                        if "application/json" not in content:
                            excluded.append({"method": method.upper(), "path": raw_path, "reason": "unsupported_body", "operation_id": op_id})
                            continue
                        sch = content["application/json"].get("schema") if isinstance(content["application/json"], dict) else {}
                        if isinstance(sch, dict) and "$ref" in sch and not str(sch["$ref"]).startswith("#/"):
                            excluded.append({"method": method.upper(), "path": raw_path, "reason": "external_ref", "operation_id": op_id})
                            continue
                        try:
                            sch = self._resolve_ref(spec, sch or {"type": "object"})
                        except ConnectorError as exc:
                            excluded.append({"method": method.upper(), "path": raw_path, "reason": exc.code, "operation_id": op_id})
                            continue
                        if isinstance(sch, dict) and isinstance(sch.get("properties"), dict):
                            for pname, pschema in sch["properties"].items():
                                if isinstance(pschema, dict):
                                    clean = {k: v for k, v in pschema.items() if k in _SCHEMA_KEYS + ("description", "properties", "required")}
                                    if isinstance(clean.get("description"), str):
                                        clean["description"] = clean["description"][:300]
                                    props[pname] = clean
                                    body_props.append(pname)
                            for req in sch.get("required") or []:
                                if isinstance(req, str) and req in sch.get("properties", {}):
                                    body_required.append(req)
                    if rb.get("required") is True:
                        required.extend(body_required)
                for req in body_required:
                    if req not in required:
                        required.append(req)
                if method in ("get", "head"):
                    cls, default = "read", "allow"
                elif method == "delete":
                    cls, default = "delete", "ask"
                else:
                    cls, default = "write", "ask"
                base_name = ".".join([slug, _slug(op_id, 48)])
                tool_name = base_name
                n = 2
                while tool_name in used_names:
                    tool_name = (base_name[:58] + f"_{n}")
                    n += 1
                used_names.add(tool_name)
                schema = {"type": "object", "properties": props,
                          "required": list(dict.fromkeys(required)), "additionalProperties": False}
                desc = (str(op.get("summary") or "") + " " + str(op.get("description") or "")).strip()
                desc = re.sub(r"<[^>]+>", "", desc)[:512]
                tools.append({
                    "action_key": _slug(op_id, 64),
                    "tool_name": tool_name,
                    "title": desc or f"{method.upper()} {raw_path}",
                    "class": cls,
                    "default_level": default,
                    "review_state": "pending_review",
                    "method": method.upper(),
                    "path": raw_path,
                    "base_url": op_url,
                    "path_params": path_params,
                    "query_params": query_params,
                    "body_props": body_props,
                    "operation_id": op_id,
                    "input_schema": schema,
                    "output_schema": {},
                    "schema_hash": _sha256(_canonical({"method": method.upper(), "path": raw_path, "schema": schema})),
                })
        if not tools:
            raise ConnectorError("invalid_spec", "No callable operations were found in the spec.", 400)
        preview_id = "prev_" + secrets.token_hex(6)
        preview = {
            "preview_id": preview_id,
            "workspace_id": self.workspace_id,
            "name": name or title,
            "slug": slug,
            "base_url": base_url,
            "hosts": hosts,
            "auth_config": auth_config,
            "tools": tools,
            "excluded": excluded,
            "connector_id": connector_id,
            "created_by": actor,
            "created_at": _iso(_now()),
        }
        self.previews[preview_id] = preview
        return {k: v for k, v in preview.items() if k != "workspace_id"}

    def confirm_openapi(self, actor: str, preview_id: str, secret: str | None = None,
                        account_label: str | None = None, auth_type: str | None = None,
                        request_id: str | None = None) -> dict[str, Any]:
        preview = self.previews.get(preview_id)
        if preview is None or preview["workspace_id"] != self.workspace_id:
            raise ConnectorError("not_found", "The OpenAPI preview was not found.", 404)
        existing_id = preview.get("connector_id")
        if existing_id:
            con = self._connector(existing_id)
            old_actions = con["actions"]
            new_actions: dict[str, dict[str, Any]] = {}
            changed = 0
            kept = 0
            for tool in preview["tools"]:
                key = tool["action_key"]
                fresh = dict(tool)
                fresh["review_state"] = "pending_review"
                old = old_actions.get(key)
                if old and old.get("schema_hash") == fresh["schema_hash"] and old.get("method") == fresh["method"] \
                        and old.get("path") == fresh["path"] and not old.get("disabled"):
                    # Unchanged: keep approval settings and confirmation state.
                    new_actions[key] = old
                    kept += 1
                else:
                    new_actions[key] = fresh
                    changed += 1
            removed = [k for k in old_actions if k not in new_actions]
            for key in removed:
                self._cancel_pending_connector_action(con["id"], key, actor, "action removed", request_id)
            con["actions"] = new_actions
            con["hosts"] = preview["hosts"]
            con["auth_config"] = preview["auth_config"]
            if secret:
                self.store_credential(actor, con["id"], auth_type or preview["auth_config"]["type"], secret,
                                      account_label, request_id=request_id)
            self._rebuild_index()
            self._emit("connectors", "openapi_reimported", actor, "connector", con["id"],
                       extra={"connector_id": con["id"], "kind": "openapi", "kept": kept,
                              "changed": changed, "removed": len(removed),
                              "spec_sha256": _sha256(_canonical(preview["tools"]))[:16]},
                       request_id=request_id)
            self._changed()
            return {"connector": self.public_connector(con), "kept": kept, "changed": changed,
                    "removed": removed, "tools": [self.public_action(con, k, actor) for k in con["actions"]]}
        slug = self._unique_slug(preview["slug"])
        con_id = "con_" + secrets.token_hex(6)
        actions: dict[str, dict[str, Any]] = {}
        for tool in preview["tools"]:
            act = dict(tool)
            act["review_state"] = "confirmed"
            act["tool_name"] = tool["tool_name"].replace(preview["slug"] + ".", slug + ".", 1)
            actions[act["action_key"]] = act
        con = {
            "id": con_id,
            "workspace_id": self.workspace_id,
            "kind": "openapi",
            "slug": slug,
            "display_name": preview["name"],
            "status": "needs_credential",
            "hosts": preview["hosts"],
            "server_url": preview["base_url"],
            "auth_type": preview["auth_config"]["type"],
            "auth_config": preview["auth_config"],
            "credential_mode": "workspace",
            "preset": "ask_changes",
            "actions": actions,
            "member_overrides": {},
            "created_by": actor,
            "created_at": _iso(_now()),
        }
        self.connectors[con_id] = con
        self._rebuild_index()
        if secret:
            self.store_credential(actor, con_id, auth_type or preview["auth_config"]["type"], secret,
                                  account_label, request_id=request_id)
        self._emit("connectors", "openapi_imported", actor, "connector", con_id,
                   extra={"connector_id": con_id, "kind": "openapi", "tool_count": len(actions),
                          "spec_sha256": _sha256(_canonical(preview["tools"]))[:16]},
                   request_id=request_id)
        self._changed()
        return {"connector": self.public_connector(con),
                "tools": [self.public_action(con, k, actor) for k in actions]}

    # ---------------------------------------------------- action settings
    def set_action_level(self, actor: str, connector_id: str, action_key: str, level: str,
                         is_admin: bool, request_id: str | None = None) -> dict[str, Any]:
        con = self._connector(connector_id)
        if action_key not in con["actions"]:
            raise ConnectorError("not_found", "The action was not found.", 404)
        if level not in LEVEL_RANK:
            raise ConnectorError("invalid_request", "level must be allow, ask or block.", 400)
        act = con["actions"][action_key]
        cls = act["class"]
        if LEVEL_RANK[level] < LEVEL_RANK[self.org_min.get(cls, "ask")]:
            raise ConnectorError("below_org_minimum",
                                 "This level is below the organisation minimum.", 409)
        current = self.effective_level(actor, con, act)
        old = current
        if not is_admin:
            if LEVEL_RANK[level] < LEVEL_RANK[current]:
                raise ConnectorError("permission_denied", "Members can only make the level stricter.", 403)
            con.setdefault("member_overrides", {}).setdefault(actor, {})[action_key] = level
        else:
            act["level_override"] = level
        self._emit("connectors", "action_changed", actor, "connector", connector_id,
                   extra={"connector_id": connector_id, "action_key": action_key,
                          "class": cls, "old_level": old, "new_level": level}, request_id=request_id)
        self._changed()
        return self.public_action(con, action_key, actor)

    # ------------------------------------------------------- argument check
    def validate_args(self, schema: dict[str, Any], args: Any, con: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(args, dict):
            raise ConnectorError("invalid_arguments", "arguments must be an object.", 400)
        if len(_canonical(args).encode("utf-8")) > MAX_ARGS_BYTES:
            raise ConnectorError("invalid_arguments", "arguments are too large.", 400)
        if con is not None and con.get("credential"):
            secret = self.secrets.get(con["credential"]["ref"])
            if secret:
                for v in _iter_strings(args):
                    if secret in v:
                        raise ConnectorError("secret_in_arguments",
                                             "A credential value was passed as a tool argument.", 400)
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        bad = [k for k in args if k not in props]
        if bad:
            raise ConnectorError("invalid_arguments", "Unknown field(s): " + ", ".join(sorted(bad)[:8]), 400)
        missing = [r for r in (schema.get("required") or []) if r not in args]
        if missing:
            raise ConnectorError("invalid_arguments", "Missing field(s): " + ", ".join(missing[:8]), 400)
        for key, value in args.items():
            ps = props[key] if isinstance(props[key], dict) else {}
            self._check_value(key, value, ps)
        return args

    def _check_value(self, name: str, value: Any, schema: dict[str, Any]) -> None:
        ptype = schema.get("type")
        if ptype == "string":
            if not isinstance(value, str):
                raise ConnectorError("invalid_arguments", f"Field {name} must be a string.", 400)
            if len(value) > MAX_ARG_STRING or (isinstance(schema.get("maxLength"), int) and len(value) > schema["maxLength"]):
                raise ConnectorError("invalid_arguments", f"Field {name} is too long.", 400)
            if isinstance(schema.get("enum"), list) and value not in schema["enum"]:
                raise ConnectorError("invalid_arguments", f"Field {name} has a value outside the allowed list.", 400)
            if isinstance(schema.get("pattern"), str) and len(schema["pattern"]) <= 200:
                try:
                    if not re.search(schema["pattern"], value):
                        raise ConnectorError("invalid_arguments", f"Field {name} does not match the pattern.", 400)
                except re.error:
                    pass
        elif ptype in ("integer", "number"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ConnectorError("invalid_arguments", f"Field {name} must be a number.", 400)
            if ptype == "integer" and not isinstance(value, int):
                raise ConnectorError("invalid_arguments", f"Field {name} must be an integer.", 400)
            if isinstance(schema.get("minimum"), (int, float)) and value < schema["minimum"]:
                raise ConnectorError("invalid_arguments", f"Field {name} is below the minimum.", 400)
            if isinstance(schema.get("maximum"), (int, float)) and value > schema["maximum"]:
                raise ConnectorError("invalid_arguments", f"Field {name} is above the maximum.", 400)
        elif ptype == "boolean":
            if not isinstance(value, bool):
                raise ConnectorError("invalid_arguments", f"Field {name} must be true or false.", 400)
        elif ptype == "array":
            if not isinstance(value, list):
                raise ConnectorError("invalid_arguments", f"Field {name} must be a list.", 400)
        elif ptype == "object":
            if not isinstance(value, dict):
                raise ConnectorError("invalid_arguments", f"Field {name} must be an object.", 400)

    # ------------------------------------------------------ masking/screen
    def _mask_text(self, text: str, conversation_id: str) -> str:
        if self.detect is None:
            raise ConnectorError("connector_unavailable", "Anonymisation is not available.", 503)
        try:
            res = self.detect.anonymize(self.workspace_id, conversation_id, text, source="tool_result")
        except DetectError as exc:
            raise ConnectorError("connector_unavailable", "Anonymisation is not available.", 503) from exc
        return str(res.get("masked_text") or "")

    def _screen(self, stage: str, text: str, actor: str, con: dict[str, Any],
                act: dict[str, Any], request_id: str | None, trigger: str = "user") -> tuple[bool, str | None]:
        if self.guardrails is None:
            return True, None
        try:
            gr = self.guardrails.screen({
                "workspace_id": self.workspace_id,
                "conversation_id": "connector_" + con["id"],
                "request_id": request_id or "",
                "user_id": actor,
                "stage": stage,
                "trigger": trigger,
                "project_id": "*",
                "model": "*",
                "text": text,
                "content_type": "text/plain",
            })
        except GuardrailError:
            return False, "guard_unavailable"
        if gr.get("decision") == "block":
            return False, "blocked_by_policy"
        return True, None

    def _preview_args(self, args: dict[str, Any], con: dict[str, Any], conversation_id: str) -> dict[str, Any]:
        out: dict[str, Any] = {}
        secret = None
        if con.get("credential"):
            secret = self.secrets.get(con["credential"]["ref"])
        for key in sorted(args):
            val = args[key]
            if secret and isinstance(val, str) and secret in val:
                out[key] = "[redacted]"
                continue
            text = val if isinstance(val, str) else json.dumps(val, ensure_ascii=False)
            if len(text) > 300:
                text = text[:300] + "..."
            masked = self._mask_text(text, conversation_id)
            out[key] = masked if isinstance(val, str) else {"preview": masked}
        return out

    # ----------------------------------------------------------- approvals
    def public_approval(self, ap: dict[str, Any]) -> dict[str, Any]:
        return {k: ap.get(k) for k in (
            "id", "object", "status", "connector_id", "action_key", "tool_name", "actor",
            "args_preview", "args_sha256", "created_at", "expires_at", "decided_by",
            "decided_at", "trigger", "turn_id", "kind", "run_id", "step_id")}

    def _new_approval(self, actor: str, con: dict[str, Any], act: dict[str, Any], args: dict[str, Any],
                      trigger: str, turn_id: str | None, request_id: str | None,
                      run_id: str | None = None) -> dict[str, Any]:
        ap_id = "app_" + secrets.token_hex(6)
        digest = _sha256(_canonical(args))
        preview = self._preview_args(args, con, "approval_" + ap_id)
        created = _now()
        ap = {
            "id": ap_id,
            "object": "approval_request",
            "status": "pending",
            "workspace_id": self.workspace_id,
            "connector_id": con["id"],
            "action_key": act["action_key"],
            "tool_name": act["tool_name"],
            "actor": actor,
            "args": json.loads(json.dumps(args)),
            "args_sha256": digest,
            "args_preview": preview,
            "trigger": trigger,
            "turn_id": turn_id,
            "created_at": _iso(created),
            "created_ts": created,
            "expires_at": _iso(created + self.approval_ttl),
            "expires_ts": created + self.approval_ttl,
            "decided_by": None,
            "decided_at": None,
            "executed_at": None,
            "run_id": run_id,
            "kind": "connector_action",
            "step_id": None,
        }
        self.approvals[ap_id] = ap
        self._emit("approvals", "requested", actor, "approval", ap_id, extra={
            "approval_id": ap_id, "connector_id": con["id"], "action_key": act["action_key"],
            "args_sha256": digest, "args_keys": sorted(args.keys()),
            "expires_at": ap["expires_at"], "trigger": trigger,
        }, request_id=request_id)
        self._changed()
        return ap

    def create_step_approval(self, actor: str, run_id: str, step_id: str, tool_name: str,
                             description: str, trigger: str = "agent", turn_id: str | None = None,
                             request_id: str | None = None) -> dict[str, Any]:
        """Create an approval for a workflow ask_approval step (no connector action)."""
        ap_id = "app_" + secrets.token_hex(6)
        created = _now()
        masked = self._mask_text(str(description or "Approval needed"), "approval_" + ap_id)
        ttl = self.approval_ttl * 16 if trigger in ("schedule", "webhook", "event", "agent") else self.approval_ttl
        ap = {
            "id": ap_id, "object": "approval_request", "status": "pending",
            "workspace_id": self.workspace_id, "kind": "step_approval",
            "connector_id": None, "action_key": step_id, "tool_name": tool_name,
            "actor": actor, "args": {}, "args_sha256": _sha256(_canonical({})),
            "args_preview": {"description": masked},
            "trigger": trigger, "turn_id": turn_id,
            "created_at": _iso(created), "created_ts": created,
            "expires_at": _iso(created + ttl), "expires_ts": created + ttl,
            "decided_by": None, "decided_at": None, "executed_at": None,
            "run_id": run_id, "step_id": step_id,
        }
        self.approvals[ap_id] = ap
        self._emit("approvals", "requested", actor, "approval", ap_id, extra={
            "approval_id": ap_id, "run_id": run_id, "step_id": step_id,
            "expires_at": ap["expires_at"], "trigger": trigger,
        }, request_id=request_id)
        self._changed()
        return ap

    def _notify_approval(self, ap: dict[str, Any], outcome: str, payload: dict[str, Any] | None) -> None:
        if self.approval_listener is not None:
            try:
                self.approval_listener(ap, outcome, payload)
            except Exception:
                pass

    def _cancel_pending(self, connector_id: str, actor: str, reason: str, request_id: str | None,
                        action_key: str | None = None) -> None:
        for ap in self.approvals.values():
            if ap["connector_id"] != connector_id or ap["status"] != "pending":
                continue
            if action_key is not None and ap["action_key"] != action_key:
                continue
            ap["status"] = "cancelled"
            self._emit("approvals", "cancelled", actor, "approval", ap["id"],
                       reason_code=reason, extra={"approval_id": ap["id"], "connector_id": connector_id,
                                                   "action_key": ap["action_key"]}, request_id=request_id)
            self._notify_approval(ap, "cancelled", None)
        self._changed()

    def _cancel_pending_connector_action(self, connector_id: str, action_key: str, actor: str,
                                         reason: str, request_id: str | None) -> None:
        self._cancel_pending(connector_id, actor, reason, request_id, action_key=action_key)

    def list_approvals(self, actor: str, is_admin: bool, status: str | None = None) -> list[dict[str, Any]]:
        now = _now()
        out = []
        for ap in self.approvals.values():
            if not is_admin and ap["actor"] != actor:
                continue
            if ap["status"] == "pending" and now > ap["expires_ts"]:
                self._expire(ap)
            if status and ap["status"] != status:
                continue
            out.append(self.public_approval(ap))
        return out

    def _expire(self, ap: dict[str, Any]) -> None:
        ap["status"] = "expired"
        self._emit("approvals", "expired", "system", "approval", ap["id"], decision="expired",
                   reason_code="timeout", extra={"approval_id": ap["id"], "connector_id": ap["connector_id"],
                                                 "action_key": ap["action_key"]})
        self._notify_approval(ap, "expired", None)
        self._changed()

    def decide_approval(self, actor: str, approval_id: str, decision: str, is_admin: bool,
                        new_args: Any = None, request_id: str | None = None) -> tuple[int, dict[str, Any]]:
        ap = self.approvals.get(approval_id)
        if ap is None:
            raise ConnectorError("not_found", "The approval request was not found.", 404)
        if not is_admin and ap["actor"] != actor:
            raise ConnectorError("permission_denied", "You cannot decide this approval request.", 403)
        if decision not in ("approve", "deny"):
            raise ConnectorError("invalid_request", "decision must be approve or deny.", 400)
        if ap["status"] in ("approved", "denied"):
            raise ConnectorError("already_decided", "This approval was already decided.", 409)
        if ap["status"] == "expired":
            raise ConnectorError("approval_expired", "This approval request has expired.", 409)
        if ap["status"] in ("cancelled", "args_changed"):
            raise ConnectorError("approval_cancelled", "This approval request is no longer active.", 409)
        if _now() > ap["expires_ts"]:
            self._expire(ap)
            raise ConnectorError("approval_expired", "This approval request has expired.", 409)
        if ap.get("kind") == "step_approval":
            if decision == "deny":
                ap["status"] = "denied"
                ap["decided_by"] = actor
                ap["decided_at"] = _iso(_now())
                self._emit("approvals", "denied", actor, "approval", ap["id"], decision="denied",
                           reason_code="denied_by_user", extra={
                               "approval_id": ap["id"], "run_id": ap.get("run_id"),
                               "step_id": ap.get("step_id"), "decided_by": actor,
                           }, request_id=request_id)
                self._notify_approval(ap, "denied", None)
                self._changed()
                return 200, {"status": "denied", "approval": self.public_approval(ap),
                             "message": "User denied this step."}
            if ap.get("executed_at") is not None:
                raise ConnectorError("already_decided", "This approval already ran.", 409)
            ap["status"] = "approved"
            ap["decided_by"] = actor
            ap["decided_at"] = _iso(_now())
            ap["executed_at"] = _now()
            self._emit("approvals", "approved", actor, "approval", ap["id"], extra={
                "approval_id": ap["id"], "run_id": ap.get("run_id"),
                "step_id": ap.get("step_id"), "decided_by": actor, "trigger": ap.get("trigger"),
            }, request_id=request_id)
            self._notify_approval(ap, "approved", {"result": {"content": ""}})
            self._changed()
            return 200, {"status": "approved", "approval": self.public_approval(ap)}
        con = self._connector(ap["connector_id"])
        act = con["actions"].get(ap["action_key"])
        if act is None:
            ap["status"] = "cancelled"
            raise ConnectorError("tool_not_available", "The action no longer exists.", 404)
        if decision == "deny":
            ap["status"] = "denied"
            ap["decided_by"] = actor
            ap["decided_at"] = _iso(_now())
            self._emit("approvals", "denied", actor, "approval", ap["id"], decision="denied",
                       reason_code="denied_by_user", extra={
                           "approval_id": ap["id"], "connector_id": con["id"], "action_key": ap["action_key"],
                           "args_sha256": ap["args_sha256"], "decided_by": actor,
                       }, request_id=request_id)
            self._notify_approval(ap, "denied", None)
            self._changed()
            return 200, {"status": "denied", "approval": self.public_approval(ap),
                         "message": "User denied this action."}
        # Approve binds to exact arguments.
        candidate_args = new_args if new_args is not None else ap["args"]
        if new_args is not None:
            self.validate_args(act["input_schema"], new_args, con)
        new_hash = _sha256(_canonical(candidate_args))
        if new_hash != ap["args_sha256"]:
            ap["status"] = "args_changed"
            self._emit("approvals", "args_changed", actor, "approval", ap["id"], decision="blocked",
                       reason_code="approval_args_changed", extra={
                           "approval_id": ap["id"], "connector_id": con["id"],
                           "action_key": ap["action_key"], "args_sha256": ap["args_sha256"],
                       }, request_id=request_id)
            fresh = self._new_approval(ap["actor"], con, act, candidate_args,
                                       ap["trigger"], ap["turn_id"], request_id,
                                       run_id=ap.get("run_id"))
            self._notify_approval(ap, "args_changed", {"approval": self.public_approval(fresh)})
            self._changed()
            err = ConnectorError("approval_args_changed",
                                 "The arguments changed. A new approval request was created.", 409)
            body = err.body()
            body["approval"] = self.public_approval(fresh)
            return 409, body
        if self.effective_level(ap["actor"], con, act, ap["trigger"]) == "block":
            ap["status"] = "cancelled"
            self._notify_approval(ap, "cancelled", None)
            self._changed()
            raise ConnectorError("connector.action_blocked", "The action is blocked by policy.", 403)
        if ap.get("executed_at") is not None:
            raise ConnectorError("already_decided", "This approved action already ran.", 409)
        ap["status"] = "approved"
        ap["decided_by"] = actor
        ap["decided_at"] = _iso(_now())
        ap["executed_at"] = _now()  # single execution guard
        self._emit("approvals", "approved", actor, "approval", ap["id"], extra={
            "approval_id": ap["id"], "connector_id": con["id"], "action_key": ap["action_key"],
            "args_sha256": ap["args_sha256"], "decided_by": actor, "trigger": ap["trigger"],
        }, request_id=request_id)
        try:
            result = self._execute(con, act, ap["args"], ap["actor"], ap["trigger"],
                                   approval_id=ap["id"], request_id=request_id)
        except ConnectorError as exc:
            self._notify_approval(ap, "approved", {"error": exc.body()["error"]})
            self._changed()
            return exc.http, {**exc.body(), "status": "failed", "approval": self.public_approval(ap)}
        self._notify_approval(ap, "approved", {"result": result})
        self._changed()
        return 200, {"status": "executed", "approval": self.public_approval(ap), "result": result}

    # --------------------------------------------------------- execution
    def _openapi_request(self, con: dict[str, Any], act: dict[str, Any],
                         args: dict[str, Any]) -> tuple[int, str, bool]:
        headers, auth_query = self._auth_parts(con)
        template = str(act["path"])
        path = template
        for pname in act.get("path_params") or []:
            if pname not in args:
                raise ConnectorError("invalid_arguments", f"Missing field: {pname}", 400)
            path = path.replace("{" + pname + "}", urllib.parse.quote(str(args[pname]), safe=""))
        if re.search(r"\{[^}]+\}", path):
            raise ConnectorError("invalid_arguments", "A path parameter is missing.", 400)
        query: dict[str, Any] = dict(auth_query)
        for pname in act.get("query_params") or []:
            if pname in args and args[pname] is not None:
                val = args[pname]
                query[pname] = json.dumps(val) if isinstance(val, (dict, list)) else val
        url = str(act.get("base_url") or con.get("server_url") or "").rstrip("/") + path
        if query:
            url += "?" + urllib.parse.urlencode(query, doseq=True)
        body = None
        body_props = act.get("body_props") or []
        payload = {k: args[k] for k in body_props if k in args}
        if payload:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        self._assert_egress(url, con["hosts"])
        return self._http(act["method"], url, headers, body, self.fetch_timeout)

    def _native_call(self, con: dict[str, Any], act: dict[str, Any],
                     args: dict[str, Any]) -> tuple[int, str, bool]:
        provider = str(con.get("provider") or "")
        base_url = str(con.get("server_url") or NATIVE_PROVIDERS[provider]["base_url"]).rstrip("/")
        headers, auth_query = self._auth_parts(con)
        username = None
        atype = (con.get("auth_config") or {}).get("type") or con.get("auth_type")
        if atype == "basic" and con.get("credential"):
            secret = self._credential_secret(con)
            username = secret.split(":", 1)[0] if ":" in secret else None
        try:
            method, path, query, body, extra_headers = build_native_request(
                provider, act, args, base_url, username=username)
        except ValueError as exc:
            raise ConnectorError("invalid_arguments", "A required field is missing.", 400) from exc
        merged = dict(auth_query)
        merged.update(query)
        url = base_url + path
        if merged:
            url += "?" + urllib.parse.urlencode(merged, doseq=True)
        all_headers = dict(extra_headers)
        all_headers.update(headers)
        self._assert_egress(url, con["hosts"])
        return self._http(method, url, all_headers, body, self.fetch_timeout)

    def _execute(self, con: dict[str, Any], act: dict[str, Any], args: dict[str, Any],
                 actor: str, trigger: str, approval_id: str | None = None,
                 request_id: str | None = None) -> dict[str, Any]:
        started = time.perf_counter()
        base_extra: dict[str, Any] = {
            "connector_id": con["id"], "kind": con["kind"], "action_key": act["action_key"],
            "tool_name": act["tool_name"], "class": act["class"],
            "args_sha256": _sha256(_canonical(args)), "args_keys": sorted(args.keys()),
            "trigger": trigger,
        }
        if approval_id:
            base_extra["approval_id"] = approval_id
        try:
            if act["class"] == "read" and act.get("method") == "GET":
                pass
            if con["kind"] == "mcp":
                raw_text = self._mcp_tool_call(con, act, args)
                http_status = 200
            elif con["kind"] == "openapi":
                http_status, raw_text, _ = self._openapi_request(con, act, args)
            elif con["kind"] == "native":
                http_status, raw_text, _ = self._native_call(con, act, args)
            else:
                raise ConnectorError("connector_unavailable", "This connector kind is not supported yet.", 503)
        except ConnectorError as exc:
            extra = dict(base_extra)
            extra["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
            if hasattr(exc, "http_status"):
                extra["http_status"] = exc.http_status
            if exc.code == "connector_auth_failed" and con.get("credential"):
                con["credential"]["status"] = "expired"
                self._cancel_pending(con["id"], actor, "credential failed", request_id)
                self._emit("connectors", "auth_failed", actor, "connector", con["id"],
                           decision="denied", reason_code=exc.code, extra=extra, request_id=request_id)
            self._emit("connectors", "call_failed", actor, "connector", con["id"],
                       decision="failed", reason_code=getattr(exc, "reason", exc.code),
                       extra=extra, request_id=request_id)
            raise
        # Screen the raw result as untrusted content before masking.
        ok, reason = self._screen("tool_result", raw_text, actor, con, act, request_id, trigger)
        if not ok:
            extra = dict(base_extra)
            extra["duration_ms"] = round((time.perf_counter() - started) * 1000, 2)
            self._emit("guardrail", "blocked", actor, "connector", con["id"], decision="blocked",
                       reason_code=reason, extra={"stage": "tool_result", "source": "tool_result",
                                                  "connector_id": con["id"], "action_key": act["action_key"]},
                       request_id=request_id)
            self._emit("connectors", "call_failed", actor, "connector", con["id"],
                       decision="blocked", reason_code="result_withheld",
                       extra={**extra, "http_status": http_status}, request_id=request_id)
            raise ConnectorError("result_withheld", "Result withheld by policy.", 403)
        masked = self._mask_text(raw_text, "connector_" + con["id"])
        truncated = False
        if len(masked.encode("utf-8")) > MAX_RESULT_BYTES:
            masked = masked[: MAX_RESULT_BYTES // 4 * 3]
            truncated = True
        result: dict[str, Any] = {"content": masked}
        if truncated:
            result["truncated"] = True
        cred = con.get("credential")
        if cred:
            cred["last_used_at"] = _iso(_now())
            self._changed()
        extra = dict(base_extra)
        extra.update({
            "result_sha256": _sha256(raw_text), "result_bytes": len(raw_text.encode("utf-8")),
            "duration_ms": round((time.perf_counter() - started) * 1000, 2), "http_status": http_status,
        })
        self._emit("connectors", "called", actor, "connector", con["id"], extra=extra, request_id=request_id)
        return result

    # -------------------------------------------------------------- calls
    def call_action(self, actor: str, connector_id: str, action_key: str, args: Any,
                    trigger: str = "user", turn_id: str | None = None,
                    is_admin: bool = False, request_id: str | None = None,
                    run_id: str | None = None) -> tuple[int, dict[str, Any]]:
        con = self._connector(connector_id)
        act = con["actions"].get(action_key)
        if act is None or act.get("disabled"):
            raise ConnectorError("tool_not_available", "This tool is not available.", 404)
        return self._call(actor, con, act, args, trigger, turn_id, request_id, run_id=run_id)

    def call_tool(self, actor: str, tool_name: str, args: Any, trigger: str = "user",
                  turn_id: str | None = None, is_admin: bool = False,
                  request_id: str | None = None,
                  run_id: str | None = None) -> tuple[int, dict[str, Any]]:
        if isinstance(trigger, str) and trigger not in ATTENDED_TRIGGERS | UNATTENDED_TRIGGERS:
            raise ConnectorError("invalid_request", "Unknown trigger.", 400)
        hit = self._tool_index.get(tool_name)
        if hit is None:
            # refresh once in case state changed
            self._rebuild_index()
            hit = self._tool_index.get(tool_name)
        if hit is None:
            raise ConnectorError("tool_not_available", "This tool is not available.", 404)
        con = self._connector(hit[0])
        act = con["actions"][hit[1]]
        return self._call(actor, con, act, args, trigger, turn_id, request_id, run_id=run_id)

    def _call(self, actor: str, con: dict[str, Any], act: dict[str, Any], args: Any,
              trigger: str, turn_id: str | None, request_id: str | None,
              run_id: str | None = None) -> tuple[int, dict[str, Any]]:
        if act.get("review_state") != "confirmed":
            raise ConnectorError("tool_not_available", "This tool is not available.", 404)
        if not (con.get("credential") or con.get("transport") == "stdio") or con["status"] not in ("connected", "pending_review"):
            raise ConnectorError("connector_auth_failed", "Connect a credential before calling this tool.", 401)
        args = self.validate_args(act["input_schema"], args, con)
        level = self.effective_level(actor, con, act, trigger)
        if level == "block":
            self._emit("connectors", "action_blocked", actor, "connector", con["id"], decision="blocked",
                       reason_code="connector.action_blocked", extra={
                           "connector_id": con["id"], "kind": con["kind"], "action_key": act["action_key"],
                           "tool_name": act["tool_name"], "class": act["class"], "trigger": trigger,
                           "args_sha256": _sha256(_canonical(args)),
                       }, request_id=request_id)
            raise ConnectorError("connector.action_blocked", "This action is blocked by policy.", 403)
        if level == "ask":
            digest = _sha256(_canonical(args))
            if turn_id:
                for old in self.approvals.values():
                    if (old["status"] == "denied" and old["actor"] == actor and old["turn_id"] == turn_id
                            and old["connector_id"] == con["id"] and old["action_key"] == act["action_key"]
                            and old["args_sha256"] == digest):
                        raise ConnectorError("denied_by_user", "User denied this action.", 403)
            try:
                ap = self._new_approval(actor, con, act, args, trigger, turn_id, request_id,
                                        run_id=run_id)
            except ConnectorError:
                raise
            return 202, {"status": "pending_approval", "approval": self.public_approval(ap),
                         "message": "A person must approve this action before it runs."}
        # allow
        result = self._execute(con, act, args, actor, trigger, approval_id=None, request_id=request_id)
        return 200, {"status": "executed", "tool_name": act["tool_name"], "result": result}

    def list_actions(self, actor: str, connector_id: str, trigger: str = "user") -> list[dict[str, Any]]:
        con = self._connector(connector_id)
        return [self.public_action(con, k, actor, trigger) for k in con["actions"]]


def _iter_strings(value: Any):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _iter_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _iter_strings(v)
