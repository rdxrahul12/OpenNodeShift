# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Tests for rate limits, budgets, usage summary and provider adapters."""

from __future__ import annotations

import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_gateway import ADMIN_KEY, API_KEY, GatewayTestBase  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "services", "gateway"))
from onds_gateway.adapters import AnthropicProvider, GoogleProvider  # noqa: E402
from onds_gateway.audit import AuditLog  # noqa: E402
from onds_gateway.detect_client import DetectClient  # noqa: E402
from onds_gateway.server import GatewayConfig, make_server  # noqa: E402

RAW = "Email Sarah Malik at Acme Holdings about Emirates ID 784-1988-1234567-1."


class LimitsTests(GatewayTestBase):
    def admin(self, path, method="GET", body=None):
        headers = {"Content-Type": "application/json", "Authorization": "Bearer " + ADMIN_KEY}
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def chat(self, text="Hello there"):
        return self.request("/v1/chat/completions", "POST", {
            "model": "auto", "messages": [{"role": "user", "content": text}],
        })

    def make_gateway(self, **overrides):
        cfg = GatewayConfig(
            api_keys=[API_KEY], allowed_models=["auto", "opend-echo"],
            detect=DetectClient(f"http://127.0.0.1:{self.detect_port}"),
            provider=self.provider, audit=AuditLog(self.audit_path), workspace_id="ws_test",
            **overrides,
        )
        srv = make_server(cfg, "127.0.0.1", 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, cfg

    def test_rate_limit_blocks_with_429_and_headers(self):
        srv, _ = self.make_gateway(rate_limit_rpm=2)
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            data = json.dumps({"model": "auto", "messages": [{"role": "user", "content": "hi"}]}).encode()
            headers = {"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"}
            codes = []
            last_headers = None
            for _ in range(3):
                req = urllib.request.Request(base + "/v1/chat/completions", data=data, headers=headers, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        codes.append(resp.status)
                except urllib.error.HTTPError as exc:
                    codes.append(exc.code)
                    last_headers = dict(exc.headers)
                    body = json.loads(exc.read().decode("utf-8"))
                    self.assertEqual(body["error"]["code"], "rate_limit_exceeded")
            self.assertEqual(codes, [200, 200, 429])
            self.assertIsNotNone(last_headers)
            self.assertIn("Retry-After", last_headers)
            self.assertEqual(last_headers["X-RateLimit-Limit"], "2")
            self.assertEqual(last_headers["X-RateLimit-Remaining"], "0")
            row = self.audit_rows()[-1]
            self.assertEqual(row["reason_code"], "rate_limit_exceeded")
            self.assertEqual(row["status"], 429)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_budget_crud_and_block(self):
        code, budget = self.admin("/api/v1/budgets", "POST", {
            "scope": "workspace", "period": "monthly", "metric": "tokens",
            "limit": 4, "action_at_limit": "block",
        })
        self.assertEqual(code, 201)
        self.assertTrue(budget["id"].startswith("bdg_"))
        budget_id = budget["id"]

        code, listing = self.admin("/api/v1/budgets")
        self.assertEqual(code, 200)
        self.assertEqual([b["id"] for b in listing["data"]], [budget_id])

        # First chat is allowed (spend starts at 0), second is stopped after spending.
        code, _, _ = self.chat("Hi")
        self.assertEqual(code, 200)
        code, payload, headers = self.chat("Hi again")
        self.assertEqual(code, 429)
        self.assertEqual(payload["error"]["code"], "budget_exceeded")
        self.assertEqual(payload["error"]["budget_id"], budget_id)

        code, updated = self.admin("/api/v1/budgets/" + budget_id, "PATCH", {"limit": 100000})
        self.assertEqual(code, 200)
        self.assertEqual(updated["limit"], 100000)
        code, _, _ = self.chat("Now allowed")
        self.assertEqual(code, 200)

        code, deleted = self.admin("/api/v1/budgets/" + budget_id, "DELETE")
        self.assertEqual(code, 200)
        self.assertTrue(deleted["deleted"])
        code, _ = self.admin("/api/v1/budgets/" + budget_id, "DELETE")
        self.assertEqual(code, 404)

    def test_budget_validation(self):
        code, payload = self.admin("/api/v1/budgets", "POST", {"limit": -1})
        self.assertEqual(code, 400)
        self.assertEqual(payload["error"]["code"], "invalid_request")
        code, payload = self.admin("/api/v1/budgets", "POST", {"metric": "usd", "limit": 5, "period": "daily"})
        self.assertEqual(code, 400)

    def test_usage_summary_group_by_model_and_user(self):
        self.chat(RAW)
        self.chat(RAW)
        code, summary = self.admin("/api/v1/usage?group_by=model")
        self.assertEqual(code, 200)
        self.assertEqual(summary["object"], "usage_summary")
        self.assertEqual(summary["totals"]["requests"], 2)
        self.assertGreater(summary["totals"]["total_tokens"], 0)
        self.assertEqual(summary["groups"][0]["key"], "opend-echo")
        code, by_user = self.admin("/api/v1/usage?group_by=user")
        self.assertEqual(code, 200)
        self.assertTrue(by_user["groups"][0]["key"].startswith("key_"))
        # No raw PII in usage output.
        self.assertNotIn("Sarah", json.dumps(summary))
        code, _ = self.admin("/api/v1/usage?group_by=bogus")
        self.assertEqual(code, 400)


class FakeUpstream(BaseHTTPRequestHandler):
    requests_seen: list = []
    response_payload: dict = {}

    def log_message(self, fmt, *args):
        pass

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(length)
        FakeUpstream.requests_seen.append({"path": self.path, "headers": dict(self.headers), "body": json.loads(raw)})
        body = json.dumps(FakeUpstream.response_payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class AdapterTests(GatewayTestBase):
    def start_fake(self, payload):
        FakeUpstream.requests_seen = []
        FakeUpstream.response_payload = payload
        srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeUpstream)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv, f"http://127.0.0.1:{srv.server_address[1]}"

    def run_with_provider(self, provider):
        cfg = GatewayConfig(
            api_keys=[API_KEY], allowed_models=["auto"],
            detect=DetectClient(f"http://127.0.0.1:{self.detect_port}"),
            provider=provider, audit=AuditLog(self.audit_path), workspace_id="ws_test",
        )
        srv = make_server(cfg, "127.0.0.1", 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            req = urllib.request.Request(
                base + "/v1/chat/completions",
                data=json.dumps({"model": "auto", "messages": [
                    {"role": "system", "content": "Be brief."},
                    {"role": "user", "content": RAW},
                ]}).encode(),
                headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_anthropic_adapter_masks_before_upstream_and_restores(self):
        fake, fake_url = self.start_fake({
            "model": "claude-test",
            "content": [{"type": "text", "text": "Reply to <PERSON_1> at <ORGANIZATION_1>."}],
            "usage": {"input_tokens": 20, "output_tokens": 11},
        })
        try:
            provider = AnthropicProvider(api_key="sk-ant-test", base_url=fake_url,
                                         model_map={"auto": "claude-test"})
            status, payload = self.run_with_provider(provider)
            self.assertEqual(status, 200)
            self.assertEqual(payload["model"], "claude-test")
            content = payload["choices"][0]["message"]["content"]
            self.assertIn("Sarah Malik", content)
            self.assertIn("Acme Holdings", content)
            sent = FakeUpstream.requests_seen[0]
            self.assertEqual(sent["path"], "/messages")
            lowered_headers = {k.lower(): v for k, v in sent["headers"].items()}
            self.assertEqual(lowered_headers.get("x-api-key"), "sk-ant-test")
            user_text = sent["body"]["messages"][-1]["content"]
            self.assertIn("<PERSON_1>", user_text)
            self.assertNotIn("Sarah Malik", user_text)
            self.assertEqual(sent["body"]["system"], "Be brief.")
            self.assertEqual(payload["usage"]["total_tokens"], 31)
        finally:
            fake.shutdown()
            fake.server_close()

    def test_google_adapter_masks_before_upstream_and_restores(self):
        fake, fake_url = self.start_fake({
            "candidates": [{"content": {"parts": [{"text": "Call <PHONE_1> about <PERSON_1>."}]}}],
            "usageMetadata": {"promptTokenCount": 15, "candidatesTokenCount": 9, "totalTokenCount": 24},
        })
        try:
            provider = GoogleProvider(api_key="goog-test", base_url=fake_url,
                                      model_map={"auto": "gemini-test"})
            status, payload = self.run_with_provider(provider)
            self.assertEqual(status, 200)
            content = payload["choices"][0]["message"]["content"]
            self.assertIn("Sarah Malik", content)
            sent = FakeUpstream.requests_seen[0]
            self.assertIn("/models/gemini-test:generateContent", sent["path"])
            self.assertIn("key=goog-test", sent["path"])
            user_text = sent["body"]["contents"][-1]["parts"][0]["text"]
            self.assertIn("<PERSON_1>", user_text)
            self.assertNotIn("Sarah Malik", user_text)
            self.assertEqual(payload["usage"]["total_tokens"], 24)
        finally:
            fake.shutdown()
            fake.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
