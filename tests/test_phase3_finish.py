# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Phase 3 completion tests: YAML, native connectors, stdio MCP, OAuth,
projects, persistence, agents, triggers, approvals and output checks."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_gateway import ADMIN_KEY, API_KEY, GatewayTestBase  # noqa: E402
from test_connectors import ToolCallProvider  # noqa: E402
from onds_gateway.audit import key_id  # noqa: E402
from onds_gateway.agents import AgentService  # noqa: E402
from onds_gateway.connectors import ConnectorError, ConnectorService  # noqa: E402
from onds_gateway.knowledge import KnowledgeStore  # noqa: E402
from onds_gateway.persistence import StateStore  # noqa: E402
from onds_gateway.projects import ProjectStore  # noqa: E402
from onds_gateway.providers import EchoProvider, Provider, ProviderError  # noqa: E402
from onds_gateway.yamlmini import parse_yaml  # noqa: E402

DB_URL = (
    os.environ.get("ONDS_TEST_DATABASE_URL")
    or os.environ.get("ONDS_DATABASE_URL")
    or os.environ.get("DATABASE_URL")
)
try:
    import psycopg  # noqa: F401

    _PSYCOPG = True
except Exception:
    _PSYCOPG = False


class MockState:
    def __init__(self) -> None:
        self.calls: list[dict] = []


MOCK = MockState()


class MockHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self, raw: bytes = b"") -> dict:
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except Exception:
            data = raw.decode("utf-8", errors="replace")
        row = {"method": self.command, "path": self.path, "auth": self.headers.get("Authorization"),
               "body": data, "content_type": self.headers.get("Content-Type")}
        MOCK.calls.append(row)
        return row

    def do_GET(self):
        self._record()
        path = self.path.split("?")[0]
        if path.startswith("/repos/acme/app/issues/"):
            self._send(200, {"number": path.rsplit("/", 1)[-1], "title": "Existing issue"})
        elif path.startswith("/repos/acme/app"):
            self._send(200, {"full_name": "acme/app"})
        elif path == "/api/projects":
            self._send(200, {"projects": [{"id": "p1", "name": "OPS"}]})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length) if length else b""
        row = self._record(raw)
        path = self.path.split("?")[0]
        if path == "/oauth/token":
            form = urllib.parse.parse_qs(str(row["body"]))
            if form.get("grant_type") == ["refresh_token"]:
                self._send(200, {"access_token": "access-refreshed", "token_type": "Bearer", "expires_in": 3600})
            else:
                if form.get("code") != ["good-code"] or not form.get("code_verifier"):
                    self._send(400, {"error": "invalid_grant"})
                    return
                self._send(200, {"access_token": "access-1", "refresh_token": "refresh-1",
                                 "token_type": "Bearer", "expires_in": 3600})
        elif path == "/repos/acme/app/issues":
            self._send(201, {"number": 9, "title": (row["body"] or {}).get("title")})
        else:
            self._send(404, {"error": "not found"})


YAML_SPEC = """
openapi: 3.0.3
info:
  title: Mock YAML API
  version: "1"
servers:
  - url: http://127.0.0.1:9/api
paths:
  /projects:
    get:
      operationId: listProjects
      summary: List projects
      responses:
        '200':
          description: ok
  /issues:
    post:
      operationId: createIssue
      summary: Create issue
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                title:
                  type: string
              required:
                - title
      responses:
        '201':
          description: ok
"""

STDIO_SCRIPT = r'''
import sys, json
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    rid = req.get("id")
    method = req.get("method")
    if method == "initialize":
        res = {"protocolVersion": "2025-06-18", "serverInfo": {"name": "local-stdio"}}
    elif method == "tools/list":
        res = {"tools": [{"name": "echo_tool", "description": "Echo text",
                          "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}},
                                          "required": ["text"]},
                          "annotations": {"readOnlyHint": True}}]}
    elif method == "tools/call":
        text = (req.get("params") or {}).get("arguments", {}).get("text", "")
        res = {"content": [{"type": "text", "text": "stdin says " + str(text)}]}
    else:
        res = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": res}) + "\n")
    sys.stdout.flush()
'''


class ScriptedProvider(Provider):
    name = "scripted"

    def __init__(self, fn):
        self.fn = fn
        self.recorder: list = []

    def chat(self, model, messages, **params):
        self.recorder.append({"model": model, "messages": json.loads(json.dumps(messages))})
        return self.fn(model, messages, params)


class Phase3FinishBase(GatewayTestBase):
    def setUp(self):
        global MOCK
        MOCK = MockState()
        self.mock_server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        self.mock_port = self.mock_server.server_address[1]
        threading.Thread(target=self.mock_server.serve_forever, daemon=True).start()
        self.mock_base = f"http://127.0.0.1:{self.mock_port}"
        super().setUp()
        cfg = self.gateway_server.cfg
        cfg.connectors = ConnectorService(
            "ws_test", detect=cfg.detect, guardrails=None, audit_cb=cfg.audit.write,
            allow_local_hosts=True, stdio_allowlist=[sys.executable],
        )
        cfg.knowledge = KnowledgeStore("ws_test")
        cfg.projects = ProjectStore("ws_test")

    def tearDown(self):
        self.mock_server.shutdown()
        self.mock_server.server_close()
        super().tearDown()

    def admin(self, path, method="GET", body=None, key=ADMIN_KEY, headers=None):
        h = {"Content-Type": "application/json"}
        if key:
            h["Authorization"] = "Bearer " + key
        if headers:
            h.update(headers)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, {"raw": raw}

    def post_raw(self, path, raw: bytes, headers: dict):
        req = urllib.request.Request(self.base + path, data=raw, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw_resp = exc.read().decode("utf-8")
            try:
                return exc.code, json.loads(raw_resp)
            except Exception:
                return exc.code, {"raw": raw_resp}

    def add_github(self):
        code, out = self.admin("/api/v1/connectors/native", "POST", {
            "provider": "github", "name": "Mock GitHub", "base_url": self.mock_base,
        })
        self.assertEqual(code, 201, out)
        cid = out["connector"]["id"]
        code, con = self.admin(f"/api/v1/connectors/{cid}/connect", "POST",
                               {"type": "bearer", "secret": "ghp_test_secret", "account_label": "bot@example.com"})
        self.assertEqual(code, 200, con)
        return cid, out["tools"]

    def make_agents(self, provider):
        cfg = self.gateway_server.cfg
        agents = AgentService(
            workspace_id="ws_test", provider=provider, detect=cfg.detect, guardrails=None,
            knowledge=cfg.knowledge, connectors=cfg.connectors, projects=cfg.projects,
            allowed_models=["auto", "opend-echo"], audit_cb=cfg.audit.write,
        )
        cfg.connectors.approval_listener = agents.on_approval
        cfg.agents = agents
        return agents

    def create_agent(self, fields):
        code, out = self.admin("/api/v1/agents", "POST", {"name": "Test Agent", **fields})
        self.assertEqual(code, 201, out)
        return out


class ConnectorFinishTests(Phase3FinishBase):
    def test_yaml_openapi_preview_and_confirm(self):
        text = YAML_SPEC.replace("http://127.0.0.1:9", self.mock_base)
        parsed = parse_yaml(text)
        self.assertEqual(parsed["openapi"], "3.0.3")
        self.assertEqual(parsed["paths"]["/projects"]["get"]["operationId"], "listProjects")
        code, out = self.admin("/api/v1/connectors/openapi/preview", "POST", {
            "spec": text, "name": "YAML API"})
        self.assertEqual(code, 200, out)
        keys = {t["action_key"] for t in out["tools"]}
        self.assertEqual(keys, {"listprojects", "createissue"})
        code, conf = self.admin("/api/v1/connectors/openapi/confirm", "POST",
                                {"preview_id": out["preview_id"], "secret": "yaml-key", "auth_type": "bearer"})
        self.assertEqual(code, 201, conf)
        self.assertEqual(conf["connector"]["kind"], "openapi")
        self.assertEqual(len(conf["tools"]), 2)
        code, bad = self.admin("/api/v1/connectors/openapi/preview", "POST",
                               {"spec": "just some text", "name": "Bad"})
        self.assertEqual(code, 400)
        self.assertEqual(bad["error"]["code"], "unsupported_format")

    def test_native_github_read_and_write_approval(self):
        cid, tools = self.add_github()
        actions = {t["action_key"]: t for t in tools}
        self.assertIn("issues.create", actions)
        self.assertEqual(actions["issues.create"]["default_level"], "ask")
        code, payload, _ = self.request(
            f"/api/v1/connectors/{cid}/actions/issues.get/call", "POST",
            {"arguments": {"owner": "acme", "repo": "app", "number": "7"}})
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["status"], "executed")
        self.assertIn("Existing issue", payload["result"]["content"])
        gets = [c for c in MOCK.calls if c["method"] == "GET" and c["path"] == "/repos/acme/app/issues/7"]
        self.assertEqual(len(gets), 1)
        self.assertEqual(gets[0]["auth"], "Bearer ghp_test_secret")

        code, payload, _ = self.request(
            f"/api/v1/connectors/{cid}/actions/issues.create/call", "POST",
            {"arguments": {"owner": "acme", "repo": "app", "title": "Fix login"}})
        self.assertEqual(code, 202, payload)
        self.assertEqual(payload["status"], "pending_approval")
        ap = payload["approval"]
        self.assertFalse([c for c in MOCK.calls if c["method"] == "POST"])
        code, res = self.admin(f"/api/v1/approvals/{ap['id']}/decide", "POST", {"decision": "approve"})
        self.assertEqual(code, 200, res)
        self.assertEqual(res["status"], "executed")
        posts = [c for c in MOCK.calls if c["method"] == "POST" and c["path"] == "/repos/acme/app/issues"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["body"]["title"], "Fix login")
        self.assertNotIn("ghp_test_secret", json.dumps(self.audit_rows()))

    def test_mcp_stdio_allowlist_discovery_and_call(self):
        cfg = self.gateway_server.cfg
        script = os.path.join(self.tmp.name, "mcp_stdio.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(STDIO_SCRIPT)
        cfg.connectors.stdio_allowlist = []
        code, denied = self.admin("/api/v1/mcp-servers", "POST", {
            "name": "Local Stdio", "transport": "stdio", "command": [sys.executable, script]})
        self.assertEqual(code, 400)
        self.assertEqual(denied["error"]["code"], "stdio_command_not_allowed")
        cfg.connectors.stdio_allowlist = ["python"]
        code, out = self.admin("/api/v1/mcp-servers", "POST", {
            "name": "Local Stdio", "transport": "stdio", "command": [sys.executable, script]})
        self.assertEqual(code, 201, out)
        sid = out["server"]["id"]
        self.assertEqual(out["server"]["transport"], "stdio")
        self.assertEqual([t["action_key"] for t in out["tools"]], ["echo_tool"])
        code, conf = self.admin(f"/api/v1/mcp-servers/{sid}/tools/confirm", "POST",
                                {"confirm_all_read_only": True})
        self.assertEqual(code, 200, conf)
        self.assertEqual(conf["server"]["status"], "connected")
        code, payload, _ = self.request(
            f"/api/v1/connectors/{sid}/actions/echo_tool/call", "POST",
            {"arguments": {"text": "hello stdio"}})
        self.assertEqual(code, 200, payload)
        self.assertIn("says hello stdio", payload["result"]["content"])

    def test_oauth_start_callback_and_call(self):
        spec = {
            "openapi": "3.0.3", "info": {"title": "OAuth API", "version": "1"},
            "servers": [{"url": self.mock_base + "/api"}],
            "paths": {"/projects": {"get": {"operationId": "listProjects", "responses": {"200": {"description": "ok"}}}}},
        }
        code, prev = self.admin("/api/v1/connectors/openapi/preview", "POST", {"spec": spec, "name": "OAuth API"})
        self.assertEqual(code, 200, prev)
        code, conf = self.admin("/api/v1/connectors/openapi/confirm", "POST",
                                {"preview_id": prev["preview_id"], "auth_type": "oauth2"})
        self.assertEqual(code, 201, conf)
        cid = conf["connector"]["id"]
        code, start = self.admin(f"/api/v1/connectors/{cid}/oauth/start", "POST", {
            "authorize_url": self.mock_base + "/authorize",
            "token_url": self.mock_base + "/oauth/token",
            "client_id": "client-1", "client_secret": "client-secret",
            "redirect_uri": self.base + "/api/v1/connectors/oauth/callback",
            "scopes": ["read"],
        })
        self.assertEqual(code, 200, start)
        q = urllib.parse.parse_qs(urllib.parse.urlparse(start["authorize_url"]).query)
        self.assertEqual(q["code_challenge_method"], ["S256"])
        self.assertEqual(q["response_type"], ["code"])
        self.assertTrue(q["code_challenge"][0])
        state = q["state"][0]
        # Bad state fails closed.
        code, bad = self.admin("/api/v1/connectors/oauth/callback?code=good-code&state=wrong", key=None)
        self.assertEqual(code, 400)
        self.assertEqual(bad["error"]["code"], "oauth_state_invalid")
        # New state, valid callback through the public route (no auth header).
        code, start2 = self.admin(f"/api/v1/connectors/{cid}/oauth/start", "POST", {
            "authorize_url": self.mock_base + "/authorize",
            "token_url": self.mock_base + "/oauth/token",
            "client_id": "client-1", "redirect_uri": self.base + "/api/v1/connectors/oauth/callback",
        })
        state2 = urllib.parse.parse_qs(urllib.parse.urlparse(start2["authorize_url"]).query)["state"][0]
        code, done = self.admin(f"/api/v1/connectors/oauth/callback?code=good-code&state={state2}", key=None)
        self.assertEqual(code, 200, done)
        self.assertEqual(done["connector"]["credential"]["type"], "oauth2")
        self.assertEqual(done["connector"]["status"], "connected")
        # The connector call now uses the OAuth bearer token.
        code, payload, _ = self.request(f"/api/v1/connectors/{cid}/actions/listprojects/call", "POST", {"arguments": {}})
        self.assertEqual(code, 200, payload)
        calls = [c for c in MOCK.calls if c["path"] == "/api/projects"]
        self.assertEqual(calls[0]["auth"], "Bearer access-1")
        # Refresh path: expire the token and call again.
        svc = self.gateway_server.cfg.connectors
        svc.connectors[cid]["credential"]["expires_ts"] = time.time() - 10
        code, payload, _ = self.request(f"/api/v1/connectors/{cid}/actions/listprojects/call", "POST", {"arguments": {}})
        self.assertEqual(code, 200, payload)
        calls = [c for c in MOCK.calls if c["path"] == "/api/projects"]
        self.assertEqual(calls[-1]["auth"], "Bearer access-refreshed")
        self.assertNotIn("access-1", json.dumps(self.audit_rows()))
        self.assertNotIn("refresh-1", json.dumps(self.audit_rows()))


class ProjectAndPersistenceTests(Phase3FinishBase):
    def test_project_chat_instructions_model_and_kb_scope(self):
        code, kb = self.admin("/api/v1/knowledge-bases", "POST", {"name": "Ops KB"})
        self.assertEqual(code, 201, kb)
        code, _ = self.admin(f"/api/v1/knowledge-bases/{kb['id']}/documents", "POST", {
            "filename": "policy.md", "text": "Refund approval rule: a manager approval code is required."})
        self.assertEqual(code, 201)
        code, other = self.admin("/api/v1/knowledge-bases", "POST", {"name": "Other KB"})
        code, _ = self.admin(f"/api/v1/knowledge-bases/{other['id']}/documents", "POST", {
            "filename": "other.md", "text": "Refund approval rule: a manager approval code is required."})
        code, project = self.admin("/api/v1/projects", "POST", {
            "name": "Support", "instructions": "PROJECT_RULE_ANSWER_BRIEFLY",
            "default_model": "opend-echo", "kb_ids": [kb["id"]],
        }, key=API_KEY)
        self.assertEqual(code, 201, project)
        code, out = self.admin(f"/api/v1/projects/{project['id']}", "PATCH", {"description": "Helpdesk"})
        self.assertEqual(code, 200, out)
        self.assertEqual(out["description"], "Helpdesk")
        self.recorder.clear()
        code, payload, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "project_id": project["id"],
            "messages": [{"role": "user", "content": "What is the refund approval rule?"}],
        })
        self.assertEqual(code, 200, payload)
        self.assertEqual(payload["model"], "opend-echo")
        self.assertTrue(payload.get("citations"), payload)
        sent = json.dumps(self.recorder[0]["messages"])
        self.assertIn("PROJECT_RULE_ANSWER_BRIEFLY", sent)
        self.assertIn("manager approval code", sent)
        self.assertNotIn("other.md", sent)
        self.assertEqual(len(payload["citations"]), 1)


class SqlitePersistenceTests(Phase3FinishBase):
    def test_sqlite_snapshot_roundtrip(self):
        db = os.path.join(self.tmp.name, "state.sqlite")
        store = StateStore(sqlite_path=db)
        key = base64.b64encode(b"1" * 32).decode("ascii")
        conns = ConnectorService("ws_test", allow_local_hosts=True, secret_key_b64=key,
                                 on_change=lambda d: store.save("connectors", d))
        conns.add_native_connector("admin_x", "github", "Persisted GitHub")
        cid = next(iter(conns.connectors))
        conns.store_credential("admin_x", cid, "bearer", "secret-token-123")
        kbs = KnowledgeStore("ws_test", on_change=lambda d: store.save("knowledge", d))
        kbs.create_kb("admin_x", "Persisted KB")
        projects = ProjectStore("ws_test", on_change=lambda d: store.save("projects", d))
        projects.create("admin_x", "Persisted Project")
        agents = AgentService("ws_test", provider=EchoProvider(), on_change=lambda d: store.save("agents", d))
        agents.create_agent("admin_x", {"name": "Persisted Agent"})

        store2 = StateStore(sqlite_path=db)
        conns2 = ConnectorService("ws_test", allow_local_hosts=True, secret_key_b64=key,
                                  initial=store2.load("connectors"))
        self.assertIn(cid, conns2.connectors)
        self.assertEqual(conns2._credential_secret(conns2.connectors[cid]), "secret-token-123")
        kbs2 = KnowledgeStore("ws_test", initial=store2.load("knowledge"))
        self.assertEqual([k["name"] for k in kbs2.list_kbs()], ["Persisted KB"])
        projects2 = ProjectStore("ws_test", initial=store2.load("projects"))
        self.assertEqual([p["name"] for p in projects2.list_for("admin_x", True)], ["Persisted Project"])
        agents2 = AgentService("ws_test", provider=EchoProvider(), initial=store2.load("agents"))
        self.assertEqual([a["name"] for a in agents2.list_agents("admin_x", True)], ["Persisted Agent"])


@unittest.skipUnless(DB_URL and _PSYCOPG, "Postgres not available")
class PostgresPhase3Tests(Phase3FinishBase):
    def _cleanup(self, *namespaces):
        try:
            with psycopg.connect(DB_URL, autocommit=True) as conn:
                for ns in namespaces:
                    conn.execute("DELETE FROM onds_state WHERE namespace = %s", (ns,))
        except Exception:
            pass

    def test_postgres_schema_upsert_and_namespace_isolation(self):
        ns = "p3_test_" + uuid.uuid4().hex
        other = ns + "_other"
        try:
            state = StateStore(database_url=DB_URL, namespace=ns)
            # The migration creates the table and is safe to run again.
            with psycopg.connect(DB_URL) as conn:
                cols = dict(conn.execute(
                    "SELECT column_name, udt_name FROM information_schema.columns "
                    "WHERE table_name = 'onds_state'").fetchall())
            self.assertEqual(set(cols), {"namespace", "key", "data", "updated_at"})
            self.assertEqual(cols["data"], "jsonb")
            StateStore(database_url=DB_URL, namespace=ns)
            self.assertIsNone(state.load("missing"))
            state.save("snapshot", {"a": 1, "items": ["x"], "nested": {"ok": True}})
            state.save("snapshot", {"a": 2, "items": ["y"], "nested": {"ok": False}})
            again = StateStore(database_url=DB_URL, namespace=ns)
            self.assertEqual(again.load("snapshot"), {"a": 2, "items": ["y"], "nested": {"ok": False}})
            isolated = StateStore(database_url=DB_URL, namespace=other)
            self.assertIsNone(isolated.load("snapshot"))
            isolated.save("snapshot", {"a": 99})
            self.assertEqual(again.load("snapshot")["a"], 2)
        finally:
            self._cleanup(ns, other)

    def test_postgres_snapshots_agents_approval_and_secret_decryption(self):
        ns = "p3_e2e_" + uuid.uuid4().hex
        key = base64.b64encode(b"p" * 32).decode("ascii")
        wrong_key = base64.b64encode(b"q" * 32).decode("ascii")
        cfg = self.gateway_server.cfg
        try:
            state = StateStore(database_url=DB_URL, namespace=ns)
            knowledge = KnowledgeStore("ws_test", on_change=lambda d: state.save("knowledge", d),
                                       initial=state.load("knowledge"))
            connectors = ConnectorService(
                "ws_test", detect=cfg.detect, guardrails=None, audit_cb=cfg.audit.write,
                allow_local_hosts=True, secret_key_b64=key,
                on_change=lambda d: state.save("connectors", d), initial=state.load("connectors"))
            projects = ProjectStore("ws_test", on_change=lambda d: state.save("projects", d),
                                    initial=state.load("projects"))
            cfg.knowledge, cfg.connectors, cfg.projects = knowledge, connectors, projects

            code, kb = self.admin("/api/v1/knowledge-bases", "POST", {"name": "PG KB"})
            self.assertEqual(code, 201, kb)
            code, _ = self.admin(f"/api/v1/knowledge-bases/{kb['id']}/documents", "POST", {
                "filename": "pg.md", "text": "Postgres persistence stores snapshots as JSONB."})
            self.assertEqual(code, 201)
            code, project = self.admin("/api/v1/projects", "POST", {
                "name": "PG Project", "instructions": "PG_RULE", "kb_ids": [kb["id"]]}, key=API_KEY)
            self.assertEqual(code, 201, project)

            cid, tools = self.add_github()
            issues_create = {t["action_key"]: t for t in tools}["issues.create"]
            tool_name = issues_create["tool_name"]
            provider = ToolCallProvider(tool_name, {"owner": "acme", "repo": "app", "title": "PG issue"})
            agents = AgentService(
                "ws_test", provider=provider, detect=cfg.detect, guardrails=None,
                knowledge=knowledge, connectors=connectors, projects=projects,
                allowed_models=["auto", "opend-echo"], audit_cb=cfg.audit.write,
                on_change=lambda d: state.save("agents", d), initial=state.load("agents"))
            connectors.approval_listener = agents.on_approval
            cfg.agents = agents

            agent = self.create_agent({"instructions": "Create the issue.", "model_ref": "opend-echo",
                                       "tools_json": [tool_name]})
            code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {},
                                   headers={"Idempotency-Key": "pg-manual-1"})
            self.assertEqual(code, 200, out)
            run_id = out["run_id"]
            ap_id = out["run"]["approval_id"]
            self.assertEqual(out["run"]["status"], "waiting_approval", out)
            self.assertTrue(ap_id)
            code, trig = self.admin(f"/api/v1/agents/{agent['id']}/triggers", "POST", {
                "kind": "webhook",
                "payload_schema": {"type": "object", "required": ["repo"],
                                   "properties": {"repo": {"type": "string"}}},
            })
            self.assertEqual(code, 201, trig)
            wh_secret, wh_token = trig["secret"], trig["endpoint_token"]

            # Snapshot rows in Postgres must not hold connector or webhook secrets in plaintext.
            with psycopg.connect(DB_URL) as conn:
                rows = dict(conn.execute(
                    "SELECT key, data::text FROM onds_state WHERE namespace = %s", (ns,)).fetchall())
            self.assertIn("connectors", rows)
            self.assertIn("agents", rows)
            self.assertNotIn("ghp_test_secret", rows["connectors"])
            self.assertNotIn("ghp_test_secret", rows["agents"])
            self.assertNotIn(wh_secret, rows["agents"])
            self.assertIn("\"enc\"", rows["connectors"])

            # Simulate a gateway restart: rebuild every store from the Postgres snapshots.
            state2 = StateStore(database_url=DB_URL, namespace=ns)
            connectors2 = ConnectorService(
                "ws_test", detect=cfg.detect, guardrails=None, audit_cb=cfg.audit.write,
                allow_local_hosts=True, secret_key_b64=key, initial=state2.load("connectors"),
                on_change=lambda d: state2.save("connectors", d))
            knowledge2 = KnowledgeStore("ws_test", initial=state2.load("knowledge"))
            projects2 = ProjectStore("ws_test", initial=state2.load("projects"))
            agents2 = AgentService(
                "ws_test", provider=provider, detect=cfg.detect, guardrails=None,
                knowledge=knowledge2, connectors=connectors2, projects=projects2,
                allowed_models=["auto", "opend-echo"], audit_cb=cfg.audit.write,
                initial=state2.load("agents"), on_change=lambda d: state2.save("agents", d))
            connectors2.approval_listener = agents2.on_approval

            self.assertEqual(connectors2._credential_secret(connectors2.connectors[cid]), "ghp_test_secret")
            self.assertEqual([k["name"] for k in knowledge2.list_kbs()], ["PG KB"])
            self.assertEqual([d["filename"] for d in knowledge2.list_documents(kb["id"])], ["pg.md"])
            self.assertEqual([p["name"] for p in projects2.list_for(key_id(API_KEY), False)], ["PG Project"])
            self.assertEqual(agents2.runs[run_id]["status"], "waiting_approval")
            self.assertTrue(agents2.runs[run_id]["root_run_id"])

            # Pending approval survives the restart and resumes the persisted run.
            code, res = connectors2.decide_approval(
                "admin_x", ap_id, "approve", True)
            self.assertEqual(code, 200, res)
            self.assertEqual(agents2.runs[run_id]["status"], "succeeded", agents2.runs[run_id])
            self.assertEqual(state2.load("agents")["runs"][run_id]["status"], "succeeded")
            posts = [c for c in MOCK.calls if c["method"] == "POST" and c["path"] == "/repos/acme/app/issues"]
            self.assertEqual(len(posts), 1)
            self.assertEqual(posts[0]["auth"], "Bearer ghp_test_secret")

            # The webhook trigger secret decrypts after restart and accepts a signed delivery.
            raw = json.dumps({"repo": "acme/app"}).encode("utf-8")
            ts = int(time.time())
            sig = hmac.new(wh_secret.encode(), (str(ts) + ".").encode() + raw, hashlib.sha256).hexdigest()
            code, hook = agents2.handle_webhook(wh_token, raw, {
                "Content-Type": "application/json", "X-ONDS-Signature": f"t={ts}, v1={sig}",
                "X-ONDS-Delivery": "pg-delivery-1"}, now_ts=ts)
            self.assertEqual(code, 200, hook)
            self.assertFalse(hook.get("duplicate"))
            hook_run = agents2.runs[hook["run_id"]]
            self.assertEqual(hook_run["status"], "waiting_approval", hook_run)
            self.assertEqual(hook_run["idempotency_key"], "pg-delivery-1")

            # A wrong key fails closed: the credential cannot be decrypted.
            bad = ConnectorService("ws_test", allow_local_hosts=True, secret_key_b64=wrong_key,
                                   initial=state2.load("connectors"))
            with self.assertRaises(ConnectorError) as cm:
                bad._credential_secret(bad.connectors[cid])
            self.assertEqual(cm.exception.code, "connector_auth_failed")
            bad_agents = AgentService("ws_test", provider=provider, initial=state2.load("agents"),
                                      secret_key_b64=wrong_key)
            bad_trig = next(t for t in bad_agents.triggers.values() if t["kind"] == "webhook")
            self.assertIsNone(bad_agents.secrets.get(bad_trig["secret_ref"]))
        finally:
            self._cleanup(ns)


class AgentTests(Phase3FinishBase):
    def test_agent_manual_run_idempotency_and_versioning(self):
        self.make_agents(EchoProvider())
        agent = self.create_agent({"instructions": "Say hello.", "model_ref": "opend-echo"})
        self.assertEqual(agent["active_version"], 1)
        code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {},
                               headers={"Idempotency-Key": "manual-key-1"})
        self.assertEqual(code, 200, out)
        run = out["run"]
        self.assertEqual(run["status"], "succeeded", run)
        self.assertTrue(run["output"].startswith("Masked echo:"))
        self.assertEqual(out["duplicate"], False)
        code, again = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {},
                                 headers={"Idempotency-Key": "manual-key-1"})
        self.assertEqual(code, 200)
        self.assertEqual(again["run_id"], out["run_id"])
        self.assertEqual(again["duplicate"], True)
        code, ver = self.admin(f"/api/v1/agents/{agent['id']}", "PATCH", {"instructions": "Say goodbye."})
        self.assertEqual(code, 200, ver)
        self.assertEqual(ver["active_version"], 2)
        self.assertEqual(ver["instructions"], "Say goodbye.")
        code, runs = self.admin(f"/api/v1/agents/{agent['id']}/runs")
        self.assertEqual(code, 200)
        self.assertEqual(len(runs["data"]), 1)
        self.assertEqual(runs["stats"]["succeeded"], 1)
        code, detail = self.admin(f"/api/v1/runs/{out['run_id']}")
        self.assertEqual(code, 200, detail)
        self.assertEqual(detail["agent_id"], agent["id"])
        code, templates = self.admin("/api/v1/agent-templates")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(templates["data"]), 3)
        # Audit rows contain ids and hashes, not instruction or payload text.
        audit_text = json.dumps(self.audit_rows())
        self.assertNotIn("Say hello", audit_text)
        self.assertIn("automations.run_succeeded", audit_text)

    def test_agent_tool_approval_resumes_or_denies_run(self):
        cid, tools = self.add_github()
        tool_name = {t["action_key"]: t for t in tools}["issues.create"]["tool_name"]
        provider = ToolCallProvider(tool_name, {"owner": "acme", "repo": "app", "title": "Agent issue"})
        agents = self.make_agents(provider)
        agent = self.create_agent({"instructions": "Create the issue.", "model_ref": "opend-echo",
                                   "tools_json": [tool_name]})
        code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {})
        self.assertEqual(code, 200, out)
        run = out["run"]
        self.assertEqual(run["status"], "waiting_approval", run)
        ap_id = run["approval_id"]
        self.assertTrue(ap_id)
        self.assertFalse([c for c in MOCK.calls if c["method"] == "POST"])
        code, res = self.admin(f"/api/v1/approvals/{ap_id}/decide", "POST", {"decision": "approve"})
        self.assertEqual(code, 200, res)
        code, detail = self.admin(f"/api/v1/runs/{run['id']}")
        self.assertEqual(detail["status"], "succeeded", detail)
        self.assertIn("9", detail["output"])
        self.assertEqual(len([c for c in MOCK.calls if c["method"] == "POST"]), 1)

        # Second run denied: waiting -> failed approval_denied.
        code, out2 = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {})
        run2 = out2["run"]
        self.assertEqual(run2["status"], "waiting_approval")
        code, denied = self.admin(f"/api/v1/approvals/{run2['approval_id']}/decide", "POST", {"decision": "deny"})
        self.assertEqual(code, 200, denied)
        code, detail2 = self.admin(f"/api/v1/runs/{run2['id']}")
        self.assertEqual(detail2["status"], "failed")
        self.assertEqual(detail2["error_code"], "approval_denied")

    def test_output_check_failure_and_auto_pause(self):
        def fn(model, messages, params):
            last = str(messages[-1].get("content") or "")
            if "Requirement:" in last:
                return {"content": json.dumps({"pass": False, "failures": ["owner missing"]}),
                        "usage": {"total_tokens": 5}}
            return {"content": "draft output", "usage": {"total_tokens": 5}}

        self.make_agents(ScriptedProvider(fn))
        agent = self.create_agent({
            "instructions": "Write a report.", "model_ref": "opend-echo",
            "output_check": {"requirement": "Every item has an owner", "max_attempts": 2},
        })
        code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {})
        self.assertEqual(code, 200, out)
        run = out["run"]
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["error_code"], "output_check_failed")
        self.assertEqual(len(run["output_check_attempts"]), 2)
        self.assertEqual(run.get("output"), "draft output")
        # Two more failures reach the consecutive failure threshold and pause the agent.
        for _ in range(2):
            code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {})
            self.assertEqual(out["run"]["status"], "failed")
        code, ag = self.admin(f"/api/v1/agents/{agent['id']}")
        self.assertEqual(ag["status"], "paused")
        self.assertEqual(ag["paused_reason"], "consecutive_failures")
        code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {})
        self.assertEqual(out["run"]["status"], "skipped")
        self.assertEqual(out["run"]["error_code"], "agent_paused")
        code, resumed = self.admin(f"/api/v1/agents/{agent['id']}/resume", "POST", {})
        self.assertEqual(code, 200)
        self.assertEqual(resumed["status"], "active")
        self.assertEqual(resumed["consecutive_failures"], 0)

    def test_webhook_signature_replay_schema_and_idempotency(self):
        self.make_agents(EchoProvider())
        agent = self.create_agent({"instructions": "Handle the webhook.", "model_ref": "opend-echo"})
        code, trig = self.admin(f"/api/v1/agents/{agent['id']}/triggers", "POST", {
            "kind": "webhook", "max_body_bytes": 1024,
            "payload_schema": {"type": "object", "required": ["repo"],
                               "properties": {"repo": {"type": "string", "maxLength": 50}}},
        })
        self.assertEqual(code, 201, trig)
        # Secret is only returned once.
        secret = trig["secret"]
        token = trig["endpoint_token"]
        self.assertNotIn("secret", trig["trigger"])
        code, listed = self.admin(f"/api/v1/agents/{agent['id']}/triggers")
        self.assertNotIn(secret, json.dumps(listed))
        raw = json.dumps({"repo": "acme/app"}).encode("utf-8")

        def signed(body: bytes, t: int, key: str = secret) -> str:
            sig = hmac.new(key.encode(), (str(t) + ".").encode() + body, hashlib.sha256).hexdigest()
            return f"t={t}, v1={sig}"

        now = int(time.time())
        hdrs = {"Content-Type": "application/json", "X-ONDS-Signature": signed(raw, now),
                "X-ONDS-Delivery": "delivery-1"}
        code, out = self.post_raw(f"/api/hooks/{token}", raw, hdrs)
        self.assertEqual(code, 200, out)
        self.assertEqual(out["duplicate"], False)
        run_id = out["run_id"]
        code, again = self.post_raw(f"/api/hooks/{token}", raw, hdrs)
        self.assertEqual(code, 200)
        self.assertEqual(again["run_id"], run_id)
        self.assertEqual(again["duplicate"], True)
        # Bad signature.
        code, bad = self.post_raw(f"/api/hooks/{token}", raw, {
            "Content-Type": "application/json", "X-ONDS-Signature": signed(raw, now, "wrong-secret")})
        self.assertEqual(code, 401)
        self.assertEqual(bad["error"]["code"], "webhook_signature_invalid")
        # Replay window.
        old_t = now - 600
        code, replay = self.post_raw(f"/api/hooks/{token}", raw, {
            "Content-Type": "application/json", "X-ONDS-Signature": signed(raw, old_t)})
        self.assertEqual(code, 401)
        self.assertEqual(replay["error"]["code"], "webhook_replay")
        # Body limit and schema mismatch.
        big = json.dumps({"repo": "x" * 2000}).encode("utf-8")
        code, too_big = self.post_raw(f"/api/hooks/{token}", big, {
            "Content-Type": "application/json", "X-ONDS-Signature": signed(big, now)})
        self.assertEqual(code, 413)
        wrong = json.dumps({"repo": 5}).encode("utf-8")
        code, mismatch = self.post_raw(f"/api/hooks/{token}", wrong, {
            "Content-Type": "application/json", "X-ONDS-Signature": signed(wrong, now + 100)})
        self.assertEqual(code, 422)
        self.assertEqual(mismatch["error"]["code"], "invalid_payload")
        events = [r.get("event") for r in self.audit_rows()]
        self.assertIn("automations.webhook_rejected", events)
        # Rotated secret: old secret accepted in the overlap, new secret too.
        code, rot = self.admin(f"/api/v1/agents/{agent['id']}/triggers/{trig['trigger']['id']}/rotate-secret",
                               "POST", {"overlap_seconds": 60})
        self.assertEqual(code, 200, rot)
        raw2 = json.dumps({"repo": "acme/other"}).encode("utf-8")
        code, ok_old = self.post_raw(f"/api/hooks/{token}", raw2, {
            "Content-Type": "application/json", "X-ONDS-Signature": signed(raw2, now + 1, secret),
            "Idempotency-Key": "delivery-2"})
        self.assertEqual(code, 200, ok_old)
        code, ok_new = self.post_raw(f"/api/hooks/{token}", raw2, {
            "Content-Type": "application/json", "X-ONDS-Signature": signed(raw2, now + 1, rot["secret"]),
            "Idempotency-Key": "delivery-3"})
        self.assertEqual(code, 200, ok_new)

    def test_schedule_trigger_validation_fire_and_misfire(self):
        agents = self.make_agents(EchoProvider())
        agent = self.create_agent({"instructions": "Scheduled job.", "model_ref": "opend-echo"})
        code, bad = self.admin(f"/api/v1/agents/{agent['id']}/triggers", "POST",
                               {"kind": "schedule", "cron": "* * * * *", "timezone": "Not/AZone"})
        self.assertEqual(code, 400)
        self.assertEqual(bad["error"]["code"], "invalid_timezone")
        code, trig = self.admin(f"/api/v1/agents/{agent['id']}/triggers", "POST",
                                {"kind": "schedule", "cron": "* * * * *", "timezone": "UTC"})
        self.assertEqual(code, 201, trig)
        tid = trig["trigger"]["id"]
        stored = agents.triggers[tid]
        fire_ts = stored["next_fire_ts"]
        # On-time tick runs once; a second tick at the same time does nothing.
        fired = agents.tick_schedules(fire_ts + 30)
        self.assertEqual(len(fired), 1, fired)
        self.assertEqual(fired[0]["status"], "succeeded", fired)
        self.assertEqual(agents.tick_schedules(fire_ts + 30), [])
        # A late tick more than 15 minutes after the fire time records a skipped run.
        stored["next_fire_ts"] = time.time() - 3600
        stored["next_fire_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stored["next_fire_ts"]))
        fired = agents.tick_schedules()
        self.assertEqual(len(fired), 1, fired)
        self.assertEqual(fired[0]["status"], "skipped")
        self.assertEqual(fired[0]["error_code"], "run_skipped_missed")

    def test_event_trigger_and_loop_protection(self):
        agents = self.make_agents(EchoProvider())
        agent = self.create_agent({"instructions": "On meeting.", "model_ref": "opend-echo"})
        code, trig = self.admin(f"/api/v1/agents/{agent['id']}/triggers", "POST",
                                {"kind": "event", "event_types": ["meeting.processed"]})
        self.assertEqual(code, 201, trig)
        code, out = self.admin("/api/v1/events/meeting.processed", "POST",
                               {"payload": {"meeting": "weekly"}, "event_id": "evt-1"})
        self.assertEqual(code, 200, out)
        self.assertEqual(out["data"][0]["status"], "succeeded", out)
        # Repeating the same (agent, event) on one chain is blocked.
        looped = agents.emit_event("meeting.processed", {"meeting": "weekly"},
                                   root_run_id="run_root", hop_count=1,
                                   visited=[f"{agent['id']}:meeting.processed"])
        self.assertEqual(looped[0]["status"], "blocked", looped)
        self.assertEqual(looped[0]["error_code"], "event_loop_blocked")
        events = [r.get("event") for r in self.audit_rows()]
        self.assertIn("automations.event_loop_blocked", events)


if __name__ == "__main__":
    unittest.main()
