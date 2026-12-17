# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Admin API tests: roles, access matrix, audit query and export."""

from __future__ import annotations

import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_gateway import ADMIN_KEY, API_KEY, GatewayTestBase  # noqa: E402


class AdminTests(GatewayTestBase):
    def admin_request(self, path, method="GET", body=None, key=ADMIN_KEY):
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                ctype = resp.headers.get("Content-Type", "")
                try:
                    return resp.status, json.loads(raw), ctype
                except Exception:
                    return resp.status, raw, ctype
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                payload = json.loads(raw)
            except Exception:
                payload = {"raw": raw}
            return exc.code, payload, ""

    def make_chat_rows(self, n=2):
        for i in range(n):
            code, _, _ = self.request("/v1/chat/completions", "POST", {
                "model": "auto",
                "messages": [{"role": "user", "content": f"Email Sarah Malik about item {i}."}],
            })
            self.assertEqual(code, 200)

    def test_roles_and_access_matrix(self):
        code, roles, _ = self.admin_request("/api/v1/roles")
        self.assertEqual(code, 200)
        ids = [r["id"] for r in roles["data"]]
        for expected in ("owner", "org_admin", "workspace_admin", "collaborator", "auditor", "finance"):
            self.assertIn(expected, ids)
        code, matrix, _ = self.admin_request("/api/v1/access-matrix")
        self.assertEqual(code, 200)
        self.assertIn("audit.view", matrix["permissions"])
        by_role = {r["role_id"]: r["permissions"] for r in matrix["roles"]}
        self.assertTrue(by_role["owner"]["audit.export"])
        self.assertTrue(by_role["auditor"]["audit.view"])
        self.assertTrue(by_role["auditor"]["audit.export"])
        self.assertFalse(by_role["collaborator"]["audit.view"])
        self.assertFalse(by_role["collaborator"]["members.ban"])

    def test_admin_requires_admin_key(self):
        code, payload, _ = self.admin_request("/api/v1/audit", key=None)
        self.assertEqual(code, 401)
        self.assertEqual(payload["error"]["code"], "invalid_api_key")
        self.assertIn("request_id", payload)
        # A normal chat key is not an admin key.
        code, _, _ = self.admin_request("/api/v1/roles", key=API_KEY)
        self.assertEqual(code, 401)

    def test_audit_query_filters_and_paginates(self):
        self.make_chat_rows(3)
        code, page, _ = self.admin_request("/api/v1/audit?limit=2")
        self.assertEqual(code, 200)
        self.assertEqual(len(page["data"]), 2)
        self.assertTrue(page["has_more"])
        self.assertEqual(page["next_cursor"], "2")
        code, page2, _ = self.admin_request("/api/v1/audit?limit=2&cursor=2")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(page2["data"]), 1)
        self.assertFalse(page2["has_more"])
        self.assertIsNone(page2["next_cursor"])
        code, filtered, _ = self.admin_request("/api/v1/audit?decision=allowed&limit=100")
        self.assertEqual(code, 200)
        self.assertTrue(all(r["decision"] == "allowed" for r in filtered["data"]))
        # No raw PII in the audit query output.
        dumped = json.dumps(filtered)
        self.assertNotIn("Sarah", dumped)
        self.assertNotIn("sarah", dumped.lower())

    def test_audit_export_json_and_csv_are_audited(self):
        self.make_chat_rows(1)
        code, job, _ = self.admin_request("/api/v1/audit/exports", "POST", {"format": "json"})
        self.assertEqual(code, 201)
        self.assertEqual(job["status"], "ready")
        self.assertGreaterEqual(job["row_count"], 1)
        export_id = job["id"]
        code, payload, ctype = self.admin_request(job["download_url"])
        self.assertEqual(code, 200)
        self.assertIn("application/json", ctype)
        self.assertIn("data", payload)
        self.assertNotIn("Sarah", json.dumps(payload))

        code, job2, _ = self.admin_request("/api/v1/audit/exports", "POST", {"format": "csv"})
        self.assertEqual(code, 201)
        code, csv_text, ctype = self.admin_request(job2["download_url"])
        self.assertEqual(code, 200)
        self.assertIn("text/csv", ctype)
        self.assertIn("request_id", csv_text)
        self.assertNotIn("Sarah", csv_text)

        # Export creation and download are recorded in the audit log.
        rows = self.audit_rows()
        paths = [r.get("path") for r in rows]
        self.assertIn("/api/v1/audit/exports", paths)
        self.assertIn("/api/v1/audit/exports/" + export_id, paths)

    def test_audit_export_validation_and_missing(self):
        code, payload, _ = self.admin_request("/api/v1/audit/exports", "POST", {"format": "xml"})
        self.assertEqual(code, 400)
        self.assertEqual(payload["error"]["code"], "invalid_request")
        code, payload, _ = self.admin_request("/api/v1/audit/exports/exp_missing")
        self.assertEqual(code, 404)
        code, payload, _ = self.admin_request("/api/v1/audit?limit=abc")
        self.assertEqual(code, 400)

    def test_admin_disabled_without_admin_keys(self):
        import threading
        from onds_gateway.audit import AuditLog
        from onds_gateway.providers import EchoProvider
        from onds_gateway.server import GatewayConfig, make_server

        cfg = GatewayConfig(
            api_keys=[API_KEY], allowed_models=["auto", "opend-echo"],
            provider=EchoProvider(), audit=AuditLog(self.audit_path), workspace_id="ws_test",
        )
        srv = make_server(cfg, "127.0.0.1", 0)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{srv.server_address[1]}/api/v1/roles",
                headers={"Authorization": "Bearer " + ADMIN_KEY},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 403)
            body = json.loads(ctx.exception.read().decode("utf-8"))
            self.assertEqual(body["error"]["code"], "admin_disabled")
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
