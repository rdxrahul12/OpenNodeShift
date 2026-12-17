# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Tests for /v1/responses, stored responses and SSE streaming."""

from __future__ import annotations

import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_gateway import API_KEY, GatewayTestBase  # noqa: E402

RAW = "Email Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about Emirates ID 784-1988-1234567-1."


class ResponsesTests(GatewayTestBase):
    def test_responses_non_stream_masks_and_restores(self):
        code, payload, _ = self.request("/v1/responses", "POST", {
            "model": "auto",
            "instructions": "Be brief.",
            "input": RAW,
        })
        self.assertEqual(code, 200)
        self.assertEqual(payload["object"], "response")
        self.assertEqual(payload["status"], "completed")
        self.assertIsNone(payload["error"])
        self.assertTrue(payload["id"].startswith("resp_"))
        text = payload["output"][0]["content"][0]["text"]
        self.assertIn("Sarah Malik", text)
        self.assertIn("784-1988-1234567-1", text)
        self.assertGreater(payload["usage"]["total_tokens"], 0)

        # Provider saw only masked text (plus the system instruction).
        sent = self.recorder[-1]["messages"]
        self.assertEqual(sent[0]["role"], "system")
        self.assertEqual(sent[0]["content"], "Be brief.")
        user = sent[-1]["content"]
        self.assertIn("<PERSON_1>", user)
        self.assertIn("<EMAIL_ADDRESS_1>", user)
        self.assertIn("<EMIRATES_ID_1>", user)
        for leak in ("Sarah Malik", "sarah.malik@", "Acme Holdings", "784-1988-1234567-1"):
            self.assertNotIn(leak, user)

        # Audit row for the responses path.
        row = self.audit_rows()[-1]
        self.assertEqual(row["path"], "/v1/responses")
        self.assertEqual(row["status"], 200)
        self.assertEqual(row["decision"], "allowed")
        self.assertNotIn("Sarah", json.dumps(row))

    def test_responses_input_items_and_tools(self):
        code, payload, _ = self.request("/v1/responses", "POST", {
            "model": "auto",
            "input": [
                {"role": "user", "content": [{"type": "input_text", "text": "Call fatima@example.ae"}]},
            ],
            "tools": [{
                "type": "function",
                "name": "send_mail",
                "description": "Send mail. Owner fatima@example.ae",
                "parameters": {"type": "object", "properties": {}},
            }],
        })
        self.assertEqual(code, 200)
        sent = self.recorder[-1]
        content = sent["messages"][0]["content"]
        self.assertNotIn("fatima@example.ae", content)
        self.assertIn("<EMAIL_ADDRESS_", content)
        tool_desc = sent["params"]["tools"][0]["function"]["description"]
        self.assertNotIn("fatima@example.ae", tool_desc)
        self.assertIn("<EMAIL_ADDRESS_", tool_desc)

    def test_responses_stored_get_and_delete(self):
        code, payload, _ = self.request("/v1/responses", "POST", {"model": "auto", "input": "Hello there"})
        self.assertEqual(code, 200)
        rid = payload["id"]
        code, fetched, _ = self.request("/v1/responses/" + rid)
        self.assertEqual(code, 200)
        self.assertEqual(fetched["id"], rid)
        code, deleted, _ = self.request("/v1/responses/" + rid, method="DELETE")
        self.assertEqual(code, 200)
        self.assertTrue(deleted["deleted"])
        code, _, _ = self.request("/v1/responses/" + rid)
        self.assertEqual(code, 404)
        # store: false does not keep the response.
        code, payload, _ = self.request("/v1/responses", "POST", {"model": "auto", "input": "Hello", "store": False})
        self.assertEqual(code, 200)
        code, _, _ = self.request("/v1/responses/" + payload["id"])
        self.assertEqual(code, 404)

    def test_responses_requires_auth_and_model(self):
        code, payload, _ = self.request("/v1/responses", "POST", {"model": "auto", "input": "hi"}, key=None)
        self.assertEqual(code, 401)
        code, payload, _ = self.request("/v1/responses", "POST", {"model": "nope", "input": "hi"})
        self.assertEqual(code, 404)
        code, payload, _ = self.request("/v1/responses", "POST", {"model": "auto"})
        self.assertEqual(code, 400)

    def _stream(self, path, body):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(body).encode("utf-8"),
            headers={"Authorization": "Bearer " + API_KEY, "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/event-stream", resp.headers.get("Content-Type", ""))
            raw = resp.read().decode("utf-8")
        events = []
        for block in raw.split("\n\n"):
            block = block.strip()
            if not block:
                continue
            lines = block.split("\n")
            event = None
            data = None
            for line in lines:
                if line.startswith("event: "):
                    event = line[7:]
                elif line.startswith("data: "):
                    data = line[6:]
            events.append((event, data))
        return events

    def test_chat_stream_restores_across_chunks_and_audits(self):
        events = self._stream("/v1/chat/completions", {
            "model": "auto", "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "user", "content": RAW}],
        })
        self.assertEqual(events[-1][1], "[DONE]")
        chunks = []
        usage_chunk = None
        for _, data in events[:-1]:
            obj = json.loads(data)
            self.assertEqual(obj["object"], "chat.completion.chunk")
            if obj.get("choices"):
                chunk = obj["choices"][0]["delta"].get("content")
                if chunk:
                    chunks.append(chunk)
            if obj.get("usage"):
                usage_chunk = obj["usage"]
        full = "".join(chunks)
        self.assertIn("Sarah Malik", full)
        self.assertIn("sarah.malik@acme-holdings.com", full)
        self.assertIn("784-1988-1234567-1", full)
        self.assertNotIn("<PERSON_1>", full)
        self.assertIsNotNone(usage_chunk)
        self.assertGreater(usage_chunk["total_tokens"], 0)

        # Provider saw only masked text.
        sent = self.recorder[-1]["messages"][0]["content"]
        self.assertNotIn("Sarah Malik", sent)
        self.assertIn("<PERSON_1>", sent)

        row = self.audit_rows()[-1]
        self.assertEqual(row["status"], 200)
        self.assertEqual(row["decision"], "allowed")
        self.assertNotIn("stream_incomplete", row)

    def test_responses_stream_events_and_stored(self):
        events = self._stream("/v1/responses", {
            "model": "auto", "stream": True, "input": RAW,
        })
        names = [e[0] for e in events]
        self.assertIn("response.created", names)
        self.assertIn("response.completed", names)
        self.assertEqual(names[0], "response.created")
        self.assertEqual(names[-1], "response.completed")
        deltas = []
        completed = None
        for name, data in events:
            obj = json.loads(data)
            if name == "response.output_text.delta":
                deltas.append(obj["delta"])
            if name == "response.completed":
                completed = obj["response"]
        full = "".join(deltas)
        self.assertIn("Sarah Malik", full)
        self.assertNotIn("<PERSON_1>", full)
        completed_text = completed["output"][0]["content"][0]["text"]
        self.assertEqual(completed_text, full)
        self.assertEqual(completed["status"], "completed")
        # Stored by default: GET works.
        code, fetched, _ = self.request("/v1/responses/" + completed["id"])
        self.assertEqual(code, 200)
        self.assertEqual(fetched["id"], completed["id"])

    def test_models_get_one(self):
        code, payload, _ = self.request("/v1/models/auto")
        self.assertEqual(code, 200)
        self.assertEqual(payload["id"], "auto")
        code, _, _ = self.request("/v1/models/missing")
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
