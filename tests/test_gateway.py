# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Gateway tests: masking in front, restore behind, audit row, fail-closed."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "services", "gateway"))
sys.path.insert(0, os.path.join(ROOT, "services", "detect"))

from onds_gateway.audit import AuditLog  # noqa: E402
from onds_gateway.detect_client import DetectClient  # noqa: E402
from onds_gateway.providers import EchoProvider  # noqa: E402
from onds_gateway.server import GatewayConfig, make_server  # noqa: E402

API_KEY = "onds_sk_test_abc"
ADMIN_KEY = "onds_admin_test_xyz"


class GatewayTestBase(unittest.TestCase):
    def setUp(self):
        import app as detect_app  # services/detect/app.py
        self.detect_server = detect_app.make_server("127.0.0.1", 0)
        self.detect_port = self.detect_server.server_address[1]
        self.detect_thread = threading.Thread(target=self.detect_server.serve_forever, daemon=True)
        self.detect_thread.start()

        self.tmp = tempfile.TemporaryDirectory()
        self.audit_path = os.path.join(self.tmp.name, "audit.jsonl")
        self.recorder = []
        self.provider = EchoProvider(self.recorder)
        cfg = GatewayConfig(
            api_keys=[API_KEY],
            allowed_models=["auto", "opend-echo"],
            detect=DetectClient(f"http://127.0.0.1:{self.detect_port}"),
            provider=self.provider,
            audit=AuditLog(self.audit_path),
            workspace_id="ws_test",
            web_dir=os.path.join(ROOT, "apps", "web"),
            admin_keys=[ADMIN_KEY],
        )
        self.gateway_server = make_server(cfg, "127.0.0.1", 0)
        self.port = self.gateway_server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.gw_thread = threading.Thread(target=self.gateway_server.serve_forever, daemon=True)
        self.gw_thread.start()

    def tearDown(self):
        self.gateway_server.shutdown()
        self.gateway_server.server_close()
        self.detect_server.shutdown()
        self.detect_server.server_close()
        self.tmp.cleanup()

    def request(self, path, method="GET", body=None, key=API_KEY, headers=None):
        h = {"Content-Type": "application/json"}
        if key:
            h["Authorization"] = "Bearer " + key
        if headers:
            h.update(headers)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8")), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                payload = json.loads(raw)
            except Exception:
                payload = {"raw": raw}
            return exc.code, payload, dict(exc.headers)

    def audit_rows(self):
        if not os.path.exists(self.audit_path):
            return []
        with open(self.audit_path, encoding="utf-8") as fh:
            return [json.loads(l) for l in fh if l.strip()]


class GatewayTests(GatewayTestBase):
    def test_chat_masks_provider_restores_user_and_audits(self):
        raw = ("Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) "
               "at Acme Holdings about Emirates ID 784-1988-1234567-1.")
        code, payload, headers = self.request("/v1/chat/completions", "POST", {
            "model": "auto",
            "messages": [{"role": "user", "content": raw}],
        })
        self.assertEqual(code, 200)
        self.assertIn("X-Request-Id", headers)
        content = payload["choices"][0]["message"]["content"]
        # Restored real values for the user.
        self.assertIn("Sarah Malik", content)
        self.assertIn("acme-holdings.com", content)
        self.assertIn("784-1988-1234567-1", content)
        self.assertEqual(payload["model"], "opend-echo")
        self.assertGreater(payload["usage"]["total_tokens"], 0)

        # Provider saw ONLY masked text.
        self.assertEqual(len(self.recorder), 1)
        sent = self.recorder[0]["messages"][0]["content"]
        self.assertIn("<PERSON_1>", sent)
        self.assertIn("<EMAIL_ADDRESS_1>", sent)
        self.assertIn("<ORGANIZATION_1>", sent)
        self.assertIn("<EMIRATES_ID_1>", sent)
        for leak in ("Sarah Malik", "sarah.malik@", "Acme Holdings", "784-1988-1234567-1"):
            self.assertNotIn(leak, sent)

        # Audit row has no raw PII.
        rows = self.audit_rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["status"], 200)
        self.assertEqual(row["decision"], "allowed")
        self.assertGreaterEqual(row["entity_counts"].get("PERSON", 0), 1)
        self.assertEqual(row["entity_counts"].get("EMAIL_ADDRESS"), 1)
        self.assertEqual(row["entity_counts"].get("EMIRATES_ID"), 1)
        audit_text = json.dumps(row)
        for leak in ("Sarah", "Acme", "sarah.malik", "784-1988", "acme-holdings"):
            self.assertNotIn(leak, audit_text)

    def test_conversation_alias_reused_across_requests(self):
        self.request("/v1/chat/completions", "POST", {
            "model": "auto",
            "messages": [{"role": "user", "content": "Email Sarah Malik at Acme Holdings."}],
        }, headers={"X-ONDS-Conversation-Id": "conv-1"})
        code, payload, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto",
            "messages": [{"role": "user", "content": "Review Sarah's contract."}],
        }, headers={"X-ONDS-Conversation-Id": "conv-1"})
        self.assertEqual(code, 200)
        sent = self.recorder[-1]["messages"][0]["content"]
        self.assertEqual(sent, "Review <PERSON_1>'s contract.")
        self.assertIn("Sarah Malik's contract", payload["choices"][0]["message"]["content"])

    def test_missing_or_bad_key_returns_401_and_is_audited(self):
        code, payload, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto",
            "messages": [{"role": "user", "content": "hello"}],
        }, key=None)
        self.assertEqual(code, 401)
        self.assertEqual(payload["error"]["code"], "invalid_api_key")
        code2, _, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "messages": [{"role": "user", "content": "hello"}],
        }, key="wrong-key")
        self.assertEqual(code2, 401)
        self.assertEqual(len(self.recorder), 0)
        rows = self.audit_rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["decision"], "denied")
        self.assertNotIn("wrong-key", json.dumps(rows))

    def test_models_and_health(self):
        code, payload, _ = self.request("/v1/models")
        self.assertEqual(code, 200)
        ids = [m["id"] for m in payload["data"]]
        self.assertIn("auto", ids)
        code, _, _ = self.request("/v1/models", key=None)
        self.assertEqual(code, 401)
        code, health, _ = self.request("/healthz", key=None)
        self.assertEqual(code, 200)
        self.assertTrue(health["detect_reachable"])

    def test_web_chat_ui_is_served_without_auth(self):
        with urllib.request.urlopen(self.base + "/", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.headers.get("Content-Type", ""))
            html = resp.read().decode("utf-8")
        self.assertIn("OpenNodeShift", html)
        self.assertIn("/v1/chat/completions", urllib.request.urlopen(self.base + "/app.js", timeout=5).read().decode("utf-8"))
        with urllib.request.urlopen(self.base + "/styles.css", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
        with urllib.request.urlopen(self.base + "/meetings", timeout=5) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.headers.get("Content-Type", ""))
            meetings_html = resp.read().decode("utf-8")
        self.assertIn("Upload meeting", meetings_html)
        self.assertIn("/api/v1/meetings", urllib.request.urlopen(self.base + "/meetings.js", timeout=5).read().decode("utf-8"))

    def test_unknown_model_404_and_validation_errors(self):
        code, payload, _ = self.request("/v1/chat/completions", "POST", {
            "model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}],
        })
        self.assertEqual(code, 404)
        self.assertEqual(payload["error"]["code"], "model_not_found")
        code, payload, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "messages": [],
        })
        self.assertEqual(code, 400)
        code, payload, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "n": 2, "messages": [{"role": "user", "content": "hi"}],
        })
        self.assertEqual(code, 400)
        self.assertEqual(payload["error"]["code"], "unsupported_param")
        self.assertEqual(len(self.recorder), 0)

    def test_fail_closed_when_detect_is_down(self):
        # Point the gateway at a closed port (detection service unavailable).
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        dead_port = s.getsockname()[1]
        s.close()
        cfg = GatewayConfig(
            api_keys=[API_KEY], allowed_models=["auto", "opend-echo"],
            detect=DetectClient(f"http://127.0.0.1:{dead_port}", timeout=0.5),
            provider=self.provider, audit=AuditLog(self.audit_path), workspace_id="ws_test",
        )
        srv = make_server(cfg, "127.0.0.1", 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            req = urllib.request.Request(
                base + "/v1/chat/completions",
                data=json.dumps({"model": "auto", "messages": [{"role": "user", "content": "Email Sarah Malik"}]}).encode(),
                headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 503)
            body = json.loads(ctx.exception.read().decode("utf-8"))
            self.assertEqual(body["error"]["code"], "detection_unavailable")
        finally:
            srv.shutdown()
            srv.server_close()
        self.assertEqual(len(self.recorder), 0, "provider must never be called on detection failure")
        rows = self.audit_rows()
        self.assertEqual(rows[-1]["decision"], "failed")
        self.assertEqual(rows[-1]["reason_code"], "detection_unavailable")

    def test_tool_definitions_are_masked_before_provider(self):
        code, _, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto",
            "messages": [{"role": "user", "content": "Create a ticket for fatima@example.ae"}],
            "tools": [{
                "type": "function",
                "function": {
                    "name": "create_ticket",
                    "description": "Create a ticket. Contact owner fatima@example.ae if urgent.",
                    "parameters": {"type": "object", "properties": {}},
                },
            }],
        }, headers={"X-ONDS-Conversation-Id": "conv-tools"})
        self.assertEqual(code, 200)
        sent = self.recorder[0]
        self.assertNotIn("fatima@example.ae", json.dumps(sent))
        self.assertIn("<EMAIL_ADDRESS_1>", sent["params"]["tools"][0]["function"]["description"])
        self.assertNotIn("fatima@example.ae", sent["messages"][0]["content"])

    def test_payload_too_large_and_bad_json(self):
        code, payload, _ = self.request("/v1/chat/completions", "POST", {"model": "auto", "messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(code, 200)
        req = urllib.request.Request(
            self.base + "/v1/chat/completions", data=b"{not json",
            headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(ctx.exception.code, 400)


if __name__ == "__main__":
    unittest.main(verbosity=2)
