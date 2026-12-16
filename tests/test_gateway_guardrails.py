# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Gateway routing through guardrail probes: allow/block/reroute + audit + fail modes."""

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
sys.path.insert(0, os.path.join(ROOT, "services", "guardrails"))
sys.path.insert(0, os.path.join(ROOT, "services", "detect"))

from onds_gateway.audit import AuditLog  # noqa: E402
from onds_gateway.detect_client import DetectClient  # noqa: E402
from onds_gateway.guardrails_client import GuardrailClient  # noqa: E402
from onds_gateway.providers import EchoProvider  # noqa: E402
from onds_gateway.server import GatewayConfig, make_server  # noqa: E402

import app as detect_app  # noqa: E402
import app as guardrails_app  # noqa: E402  (name clash; reload below)

# Fix module name clash by loading guardrails app under alias.
import importlib.util
_spec = importlib.util.spec_from_file_location("guardrails_app_mod",
    os.path.join(ROOT, "services", "guardrails", "app.py"))
guardrails_app_mod = importlib.util.module_from_spec(_spec)
# ensure package importable
sys.path.insert(0, os.path.join(ROOT, "services", "guardrails"))
_spec.loader.exec_module(guardrails_app_mod)

from onds_guardrails.engine import GuardrailEngine, Probe, Rule  # noqa: E402

API_KEY = "onds_sk_test_abc"


def finance_probe():
    rule = Rule(
        id="rul_finance", text="Sharing unreleased financial results",
        category="policy_violation", priority="high",
        keywords=["Q3 revenue"], regex=[r"Q3 revenue"],
        action="route", fallback_model="opend-echo",
        applies_to=["*"], models=["*"], projects=["*"],
    )
    return Probe(id="prb_finance", workspace_id="ws_test", rules=[rule], enabled=True)


class GuardrailGatewayTests(unittest.TestCase):
    def setUp(self):
        self.detect_server = detect_app.make_server("127.0.0.1", 0)
        self.detect_port = self.detect_server.server_address[1]
        self.detect_thread = threading.Thread(target=self.detect_server.serve_forever, daemon=True)
        self.detect_thread.start()

        # Guardrails service with finance probe.
        guardrails_app_mod.ENGINE = GuardrailEngine(probes=[finance_probe()], fail_mode="closed")
        self.gr_server = guardrails_app_mod.make_server("127.0.0.1", 0)
        self.gr_port = self.gr_server.server_address[1]
        self.gr_thread = threading.Thread(target=self.gr_server.serve_forever, daemon=True)
        self.gr_thread.start()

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
            guardrails=GuardrailClient(f"http://127.0.0.1:{self.gr_port}"),
            guard_fail_mode="closed",
        )
        self.gateway_server = make_server(cfg, "127.0.0.1", 0)
        self.port = self.gateway_server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.gw_thread = threading.Thread(target=self.gateway_server.serve_forever, daemon=True)
        self.gw_thread.start()

    def tearDown(self):
        self.gateway_server.shutdown()
        self.gateway_server.server_close()
        self.gr_server.shutdown()
        self.gr_server.server_close()
        self.detect_server.shutdown()
        self.detect_server.server_close()
        self.tmp.cleanup()

    def request(self, body, headers=None):
        h = {"Content-Type": "application/json", "Authorization": "Bearer " + API_KEY}
        if headers:
            h.update(headers)
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(self.base + "/v1/chat/completions", data=data, headers=h, method="POST")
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

    def test_route_decision_reroutes_and_sticks(self):
        code, payload, headers = self.request({
            "model": "auto",
            "messages": [{"role": "user", "content": "Draft a post with Q3 revenue early."}],
        }, headers={"X-ONDS-Conversation-Id": "conv-r"})
        self.assertEqual(code, 200)
        self.assertEqual(payload["model"], "opend-echo")
        self.assertIn("X-ONDS-Reroute", headers)
        # provider called with fallback model
        self.assertEqual(self.recorder[-1]["model"], "opend-echo")
        rows = self.audit_rows()
        self.assertEqual(rows[-1]["decision"], "route")
        self.assertEqual(rows[-1]["guardrail_event"], "guardrail.routed")
        # stickiness: next harmless turn still uses fallback without new flag
        self.request({
            "model": "auto",
            "messages": [{"role": "user", "content": "Hello there."}],
        }, headers={"X-ONDS-Conversation-Id": "conv-r"})
        self.assertEqual(self.recorder[-1]["model"], "opend-echo")

    def test_block_decision_no_provider_call(self):
        # Replace finance probe with block action.
        guardrails_app_mod.ENGINE = GuardrailEngine(probes=[
            Probe(id="p", workspace_id="ws_test", rules=[
                __import__("onds_guardrails.engine", fromlist=["Rule"]).Rule(
                    id="rul_block", text="blocked", category="policy_violation",
                    priority="high", keywords=["secret"], action="block", applies_to=["*"],
                )
            ])
        ], fail_mode="closed")
        before = len(self.recorder)
        code, payload, _ = self.request({
            "model": "auto",
            "messages": [{"role": "user", "content": "This is a secret plan."}],
        })
        self.assertEqual(code, 403)
        self.assertEqual(payload["error"]["code"], "policy_blocked")
        self.assertEqual(len(self.recorder), before)
        rows = self.audit_rows()
        self.assertEqual(rows[-1]["decision"], "blocked")
        self.assertEqual(rows[-1]["guardrail_event"], "guardrail.blocked")

    def test_fail_closed_when_guardrails_down(self):
        # Point gateway at a dead guardrails port.
        cfg = GatewayConfig(
            api_keys=[API_KEY], allowed_models=["auto", "opend-echo"],
            detect=DetectClient(f"http://127.0.0.1:{self.detect_port}"),
            provider=self.provider, audit=AuditLog(self.audit_path),
            workspace_id="ws_test",
            guardrails=GuardrailClient("http://127.0.0.1:1", timeout=0.5),
            guard_fail_mode="closed",
        )
        srv = make_server(cfg, "127.0.0.1", 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            req = urllib.request.Request(
                base + "/v1/chat/completions",
                data=json.dumps({"model": "auto", "messages": [{"role": "user", "content": "hello"}]}).encode(),
                headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 503)
            body = json.loads(ctx.exception.read().decode("utf-8"))
            self.assertEqual(body["error"]["code"], "guard_unavailable")
        finally:
            srv.shutdown()
            srv.server_close()
        rows = self.audit_rows()
        self.assertEqual(rows[-1]["guardrail_event"], "guardrail.failed_closed")

    def test_fail_open_allows_with_skipped_header(self):
        cfg = GatewayConfig(
            api_keys=[API_KEY], allowed_models=["auto", "opend-echo"],
            detect=DetectClient(f"http://127.0.0.1:{self.detect_port}"),
            provider=self.provider, audit=AuditLog(self.audit_path),
            workspace_id="ws_test",
            guardrails=GuardrailClient("http://127.0.0.1:1", timeout=0.5),
            guard_fail_mode="open",
        )
        srv = make_server(cfg, "127.0.0.1", 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            req = urllib.request.Request(
                base + "/v1/chat/completions",
                data=json.dumps({"model": "auto", "messages": [{"role": "user", "content": "hello"}]}).encode(),
                headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(resp.headers.get("X-OpenNodeShift-Screen"), "skipped")
        finally:
            srv.shutdown()
            srv.server_close()
        rows = self.audit_rows()
        self.assertTrue(rows[-1]["screen_skipped"])
        self.assertEqual(rows[-1]["guardrail_event"], "guardrail.failed_open")

    def test_clean_prompt_allowed_audit(self):
        code, payload, _ = self.request({
            "model": "auto",
            "messages": [{"role": "user", "content": "Hello there."}],
        })
        self.assertEqual(code, 200)
        rows = self.audit_rows()
        self.assertEqual(rows[-1]["decision"], "allowed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
