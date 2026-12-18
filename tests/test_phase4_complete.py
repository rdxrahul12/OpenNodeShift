# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Phase 4 completion tests: ingest tokens, background queue, diarisation,
due-date parsing, calendar export, semantic search, chat bots, PWA static files."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import sys
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_gateway import API_KEY, ADMIN_KEY, GatewayTestBase  # noqa: E402
from test_meetings import API_KEY as M_API_KEY, WAV, RAW_ID, RAW_EMAIL, MeetingsBase  # noqa: E402
from test_phase3_finish import ScriptedProvider  # noqa: E402
from onds_gateway.bots import BotError, BotService  # noqa: E402
from onds_gateway.meetings import parse_due_date  # noqa: E402


class Phase4MeetingsTests(MeetingsBase):
    def fetch(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)

    def test_ingest_tokens_drop_zone_upload(self):
        code, tok = self.request("/api/v1/meetings/ingest-tokens", "POST", {"name": "Drop box"})
        self.assertEqual(code, 201, tok)
        self.assertTrue(tok["token"].startswith("onds_ing_"))
        self.assertEqual(tok["name"], "Drop box")
        token = tok["token"]

        code, listing = self.request("/api/v1/meetings/ingest-tokens")
        self.assertEqual(code, 200)
        self.assertEqual(len(listing["data"]), 1)
        self.assertNotIn(token, json.dumps(listing))
        self.assertNotIn("token_hash", json.dumps(listing))

        code, out = self.request(
            "/api/v1/meetings/ingest", "POST",
            {"title": "Via token", "filename": "drop.wav", "language_hint": "en",
             "content_base64": __import__("base64").b64encode(WAV).decode("ascii")},
            key=None, headers={"X-ONDS-Ingest-Token": token})
        self.assertEqual(code, 201, out)
        self.assertEqual(out["source"], "ingest")
        self.assertEqual(out["status"], "ready")

        code, bad = self.request(
            "/api/v1/meetings/ingest", "POST",
            {"title": "Bad", "content_base64": __import__("base64").b64encode(WAV).decode("ascii")},
            key=None, headers={"X-ONDS-Ingest-Token": "onds_ing_wrong"})
        self.assertEqual(code, 401, bad)
        self.assertEqual(bad["error"]["code"], "ingest_token_invalid")

        code, revoked = self.request(f"/api/v1/meetings/ingest-tokens/{tok['id']}", "DELETE")
        self.assertEqual(code, 200, revoked)
        self.assertTrue(revoked["revoked"])
        code, again = self.request(
            "/api/v1/meetings/ingest", "POST",
            {"title": "Revoked", "content_base64": __import__("base64").b64encode(WAV).decode("ascii")},
            key=None, headers={"X-ONDS-Ingest-Token": token})
        self.assertEqual(code, 401, again)

        audit_text = self.audit_text()
        self.assertNotIn(token, audit_text)
        self.assertIn("meetings.ingest_token_created", audit_text)
        self.assertIn("meetings.ingest_token_used", audit_text)

    def test_background_queue_and_worker(self):
        code, queued = self.upload_json(title="Queued", enqueue=True, force=True)
        self.assertEqual(code, 202, queued)
        self.assertEqual(queued["status"], "queued")
        self.assertEqual(queued["segment_count"], 0)

        code, denied = self.request("/api/v1/meetings/queue/run", "POST", {})
        self.assertEqual(code, 403, denied)
        code, run = self.admin("/api/v1/meetings/queue/run", "POST", {"limit": 5})
        self.assertEqual(code, 200, run)
        self.assertEqual(run["count"], 1, run)
        self.assertEqual(run["processed"][0]["meeting_id"], queued["id"])
        self.assertEqual(run["processed"][0]["status"], "ready")

        code, detail = self.request(f"/api/v1/meetings/{queued['id']}")
        self.assertEqual(code, 200, detail)
        self.assertEqual(detail["status"], "ready")
        self.assertEqual(detail["segment_count"], 3)
        self.assertIn("meetings.queue_started", {r.get("event") for r in self.audit_rows()})

    def test_diarisation_due_dates_and_calendar_export(self):
        self.assertEqual(parse_due_date("2026-12-25", 0), "2026-12-25")
        base = 1796893200  # 2026-12-10T09:00:00Z, a Thursday
        self.assertEqual(parse_due_date("tomorrow", base), "2026-12-11")
        self.assertEqual(parse_due_date("next week", base), "2026-12-17")
        self.assertEqual(parse_due_date("in 3 days", base), "2026-12-13")
        self.assertEqual(parse_due_date("Friday", base), "2026-12-11")
        self.assertEqual(parse_due_date("Thursday", base), "2026-12-17")
        self.assertIsNone(parse_due_date("sometime soon", base))
        self.assertIsNone(parse_due_date("", base))

        self.whisper_state.segments = [
            {"start": 0.0, "end": 3.0, "text": "First speaker opens the budget meeting today.", "avg_logprob": -0.1},
            {"start": 5.0, "end": 8.0, "text": "Second speaker answers about the budget review.", "avg_logprob": -0.1},
        ]
        code, m = self.upload_json(title="Diarised", started_at="2026-12-10T09:00:00Z",
                                   diarise=True, force=True)
        self.assertEqual(code, 201, m)
        self.assertEqual(m["diarisation"], "gap")
        code, tr = self.request(f"/api/v1/meetings/{m['id']}/transcript")
        self.assertEqual([s["speaker_label"] for s in tr["data"]], ["SPEAKER_1", "SPEAKER_2"])
        item = m["action_items"][0]
        self.assertEqual(item["due_text"], "Thursday")
        self.assertEqual(item["due_at"], "2026-12-17")

        code, item2 = self.request(f"/api/v1/meetings/{m['id']}/action-items/{item['id']}", "PATCH",
                                   {"due_text": "tomorrow"})
        self.assertEqual(code, 200, item2)
        self.assertEqual(item2["due_at"], "2026-12-11")

        code, body, headers = self.fetch(f"/api/v1/meetings/{m['id']}/calendar.ics",
                                         {"Authorization": "Bearer " + M_API_KEY})
        self.assertEqual(code, 200, body)
        self.assertIn("text/calendar", headers.get("Content-Type", ""))
        ics = body.decode("utf-8")
        self.assertIn("BEGIN:VCALENDAR", ics)
        self.assertIn("BEGIN:VEVENT", ics)
        self.assertIn("SUMMARY:Diarised", ics)
        self.assertIn("BEGIN:VTODO", ics)
        self.assertIn("DUE;VALUE=DATE:20261211", ics)
        self.assertIn("meetings.calendar_exported", {r.get("event") for r in self.audit_rows()})

    def test_semantic_and_hybrid_search(self):
        code, m = self.upload_json(title="Semantic", force=True)
        self.assertEqual(code, 201, m)
        code, kw = self.request("/api/v1/meetings/search?q=budget")
        self.assertEqual(code, 200)
        self.assertEqual(len(kw["data"]), 2)
        code, sem = self.request("/api/v1/meetings/search?mode=semantic&q=" +
                                 urllib.parse.quote("updated budget sheet finance team"))
        self.assertEqual(code, 200, sem)
        self.assertEqual(sem["mode"], "semantic")
        self.assertGreaterEqual(len(sem["data"]), 1)
        self.assertIn("score", sem["data"][0])
        self.assertIn("budget sheet", sem["data"][0]["snippet"])
        top = sem["data"][0]["snippet"]
        self.assertNotIn(RAW_ID, top)
        self.assertNotIn(RAW_EMAIL, top)
        code, hyb = self.request("/api/v1/meetings/search?mode=hybrid&q=budget")
        self.assertEqual(code, 200)
        self.assertGreaterEqual(len(hyb["data"]), 2)
        code, bad = self.request("/api/v1/meetings/search?mode=bogus&q=budget")
        self.assertEqual(code, 400, bad)


class Phase4StaticAndBotHttpTests(GatewayTestBase):
    def fetch(self, path):
        try:
            with urllib.request.urlopen(self.base + path, timeout=10) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)

    def test_pwa_static_files(self):
        code, manifest, headers = self.fetch("/manifest.webmanifest")
        self.assertEqual(code, 200)
        self.assertIn("manifest", headers.get("Content-Type", ""))
        data = json.loads(manifest.decode("utf-8"))
        self.assertEqual(data["name"], "OpenNodeShift")
        self.assertEqual(data["start_url"], "/")
        self.assertEqual(data["icons"][0]["src"], "/icon.svg")
        code, sw, headers = self.fetch("/sw.js")
        self.assertEqual(code, 200)
        self.assertIn("javascript", headers.get("Content-Type", ""))
        self.assertIn("CACHE", sw.decode("utf-8"))
        code, icon, headers = self.fetch("/icon.svg")
        self.assertEqual(code, 200)
        self.assertIn("svg", headers.get("Content-Type", ""))
        code, page, _ = self.fetch("/meetings")
        self.assertEqual(code, 200)
        html = page.decode("utf-8")
        self.assertIn("manifest.webmanifest", html)
        self.assertIn("drop-zone", html)
        self.assertIn("sw.js", html)

    def test_bots_http_endpoints(self):
        provider_seen = []
        provider = ScriptedProvider(lambda model, messages, params: (
            provider_seen.append(messages),
            {"content": "Reply " + str(messages[-1]["content"]), "model_used": model})[1])
        cfg = self.gateway_server.cfg
        cfg.bots = BotService(
            workspace_id="ws_test", provider=provider, detect=cfg.detect,
            audit_cb=cfg.audit.write, model="auto",
            telegram_secret="tg-secret", telegram_allowed_users="42",
            slack_signing_secret="slack-secret", slack_allowed_users="U1",
            teams_secret="teams-secret", teams_allowed_users="u1")

        code, res, _ = self.request(
            "/api/v1/bots/telegram/tg-secret", "POST",
            {"message": {"text": f"Mail {RAW_EMAIL}", "from": {"id": 42}, "chat": {"id": 7}}},
            key=None)
        self.assertEqual(code, 200, res)
        self.assertIn(RAW_EMAIL, res["reply"])
        self.assertNotIn(RAW_EMAIL, json.dumps(provider_seen[-1]))
        code, denied, _ = self.request(
            "/api/v1/bots/telegram/tg-secret", "POST",
            {"message": {"text": "hi", "from": {"id": 99}, "chat": {"id": 7}}}, key=None)
        self.assertEqual(code, 403, denied)
        code, wrong, _ = self.request(
            "/api/v1/bots/telegram/wrong", "POST",
            {"message": {"text": "hi", "from": {"id": 42}, "chat": {"id": 7}}}, key=None)
        self.assertEqual(code, 401, wrong)

        slack_body = {"type": "event_callback", "event": {
            "type": "message", "user": "U1", "channel": "C1", "text": "Hello from Slack"}}
        raw = json.dumps(slack_body).encode("utf-8")
        ts = str(int(time.time()))
        sig = "v0=" + hmac.new(b"slack-secret", f"v0:{ts}:".encode() + raw, hashlib.sha256).hexdigest()
        req = urllib.request.Request(
            self.base + "/api/v1/bots/slack", data=raw, method="POST",
            headers={"Content-Type": "application/json", "X-Slack-Request-Timestamp": ts,
                     "X-Slack-Signature": sig})
        with urllib.request.urlopen(req, timeout=10) as resp:
            out = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(out["reply"], "Reply Hello from Slack")

        code, teams, _ = self.request(
            "/api/v1/bots/teams", "POST",
            {"type": "message", "text": "Hello from Teams", "from": {"id": "u1"},
             "conversation": {"id": "conv1"}},
            key=None, headers={"Authorization": "Bearer teams-secret"})
        self.assertEqual(code, 200, teams)
        self.assertEqual(teams["reply"], "Reply Hello from Teams")


class BotServiceTests(unittest.TestCase):
    def setUp(self):
        import app as detect_app
        from onds_gateway.detect_client import DetectClient
        self.detect_server = detect_app.make_server("127.0.0.1", 0)
        port = self.detect_server.server_address[1]
        import threading
        threading.Thread(target=self.detect_server.serve_forever, daemon=True).start()
        self.detect = DetectClient(f"http://127.0.0.1:{port}")
        self.provider_seen = []
        self.http_calls = []

        def fn(model, messages, params):
            self.provider_seen.append(messages)
            return {"content": "Reply " + messages[-1]["content"], "model_used": model}

        def http_post(url, payload, timeout=10.0, headers=None):
            self.http_calls.append((url, payload, headers))
            return {"ok": True}

        self.audit = []
        self.svc = BotService(
            workspace_id="ws_test", provider=ScriptedProvider(fn), detect=self.detect,
            audit_cb=self.audit.append, telegram_secret="tg", telegram_bot_token="BOT",
            telegram_allowed_users="42", slack_signing_secret="ss", slack_bot_token="xoxb",
            slack_allowed_users="U1", teams_secret="ts", teams_reply_url="https://reply.example/hook",
            teams_allowed_users="u1", http_post=http_post)

    def tearDown(self):
        self.detect_server.shutdown()
        self.detect_server.server_close()

    def test_telegram_allowlist_masking_and_send(self):
        res = self.svc.handle_telegram("tg", {"message": {
            "text": f"ID {RAW_ID}", "from": {"id": 42}, "chat": {"id": 5}}})
        self.assertIn(RAW_ID, res["reply"])
        self.assertTrue(res["sent"])
        self.assertTrue(self.http_calls[0][0].endswith("/botBOT/sendMessage"))
        sent = json.dumps(self.provider_seen[0])
        self.assertNotIn(RAW_ID, sent)
        self.assertIn("<", sent)
        with self.assertRaises(BotError) as ctx:
            self.svc.handle_telegram("bad", {"message": {"text": "x", "from": {"id": 42}, "chat": {"id": 5}}})
        self.assertEqual(ctx.exception.http, 401)
        none_allowed = BotService(workspace_id="ws_test", provider=ScriptedProvider(lambda *a: {}),
                                  detect=self.detect, telegram_secret="tg")
        with self.assertRaises(BotError) as ctx2:
            none_allowed.handle_telegram("tg", {"message": {"text": "x", "from": {"id": 42}, "chat": {"id": 5}}})
        self.assertEqual(ctx2.exception.code, "user_not_allowed")
        not_configured = BotService(workspace_id="ws_test", provider=None, detect=self.detect)
        with self.assertRaises(BotError) as ctx3:
            not_configured.handle_telegram("tg", {})
        self.assertEqual(ctx3.exception.code, "bot_not_configured")

    def test_slack_signature_challenge_replay_and_fail_closed(self):
        raw = json.dumps({"type": "url_verification", "challenge": "abc"}).encode()
        ts = str(int(time.time()))
        sig = "v0=" + hmac.new(b"ss", f"v0:{ts}:".encode() + raw, hashlib.sha256).hexdigest()
        self.assertEqual(self.svc.handle_slack(
            {"X-Slack-Request-Timestamp": ts, "X-Slack-Signature": sig}, raw), {"challenge": "abc"})
        old_ts = str(int(time.time()) - 900)
        old_sig = "v0=" + hmac.new(b"ss", f"v0:{old_ts}:".encode() + raw, hashlib.sha256).hexdigest()
        with self.assertRaises(BotError) as ctx:
            self.svc.handle_slack({"X-Slack-Request-Timestamp": old_ts, "X-Slack-Signature": old_sig}, raw)
        self.assertEqual(ctx.exception.http, 401)
        msg = json.dumps({"type": "event_callback", "event": {
            "type": "message", "user": "U1", "channel": "C9", "text": f"Hi {RAW_EMAIL}"}}).encode()
        ts2 = str(int(time.time()))
        sig2 = "v0=" + hmac.new(b"ss", f"v0:{ts2}:".encode() + msg, hashlib.sha256).hexdigest()
        out = self.svc.handle_slack({"X-Slack-Request-Timestamp": ts2, "X-Slack-Signature": sig2}, msg)
        self.assertIn(RAW_EMAIL, out["reply"])
        self.assertTrue(out["sent"])
        self.assertNotIn(RAW_EMAIL, json.dumps(self.provider_seen[-1]))

        no_detect = BotService(workspace_id="ws_test", provider=ScriptedProvider(lambda *a: {"content": "x"}),
                               detect=None, slack_signing_secret="ss", slack_allowed_users="U1")
        ts3 = str(int(time.time()))
        sig3 = "v0=" + hmac.new(b"ss", f"v0:{ts3}:".encode() + msg, hashlib.sha256).hexdigest()
        with self.assertRaises(BotError) as ctx2:
            no_detect.handle_slack({"X-Slack-Request-Timestamp": ts3, "X-Slack-Signature": sig3}, msg)
        self.assertEqual(ctx2.exception.http, 503)
        self.assertIn("bots.slack.denied", {r["event"] for r in self.audit})

    def test_teams_bearer_and_reply(self):
        out = self.svc.handle_teams("Bearer ts", {
            "type": "message", "text": "Hello Teams", "from": {"id": "u1"},
            "conversation": {"id": "conv"}})
        self.assertEqual(out["reply"], "Reply Hello Teams")
        self.assertTrue(out["sent"])
        self.assertEqual(self.http_calls[-1][0], "https://reply.example/hook")
        with self.assertRaises(BotError) as ctx:
            self.svc.handle_teams("Bearer wrong", {"type": "message", "text": "x", "from": {"id": "u1"}})
        self.assertEqual(ctx.exception.http, 401)
        with self.assertRaises(BotError) as ctx2:
            self.svc.handle_teams("Bearer ts", {"type": "message", "text": "x", "from": {"id": "other"}})
        self.assertEqual(ctx2.exception.code, "user_not_allowed")


if __name__ == "__main__":
    unittest.main()
