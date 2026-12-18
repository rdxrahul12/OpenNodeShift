# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Knowledge base (RAG) tests: ingest, citations, permission trim, screening."""

from __future__ import annotations

import base64
import io
import json
import os
import sys
import unittest
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_gateway import ADMIN_KEY, API_KEY, GatewayTestBase  # noqa: E402
from onds_gateway.audit import key_id  # noqa: E402
from onds_gateway.knowledge import KnowledgeStore  # noqa: E402
from onds_gateway.providers import Provider  # noqa: E402

USER2_KEY = "onds_sk_test_user2"


class FixedProvider(Provider):
    name = "fixed"

    def __init__(self, content: str) -> None:
        self.content = content
        self.recorder: list = []

    def chat(self, model, messages, **params):
        self.recorder.append({"messages": json.loads(json.dumps(messages)), "params": params})
        return {"content": self.content, "model_used": model,
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


class FakeGuard:
    """Duck-typed guardrail client: blocks text containing 'banned'."""

    def __init__(self) -> None:
        self.stages: list[str] = []

    def screen(self, payload):
        self.stages.append(payload.get("stage"))
        if "banned" in str(payload.get("text") or "").lower():
            return {"decision": "block", "category": "policy_violation", "matched_rules": [],
                    "reason_code": "policy_match", "notice": "Blocked by policy."}
        return {"decision": "allow", "category": None, "matched_rules": [],
                "reason_code": "no_match", "notice": None}


def make_docx(text: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body><w:p><w:r><w:t>" + text + "</w:t></w:r></w:p></w:body></w:document>",
        )
    return buf.getvalue()


class KnowledgeTests(GatewayTestBase):
    def setUp(self):
        super().setUp()
        cfg = self.gateway_server.cfg
        cfg.knowledge = KnowledgeStore("ws_test")
        cfg.api_keys.append(USER2_KEY)

    def admin_request(self, path, method="GET", body=None, key=ADMIN_KEY):
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = "Bearer " + key
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def create_kb(self, **extra):
        body = {"name": "Policies"}
        body.update(extra)
        code, kb = self.admin_request("/api/v1/knowledge-bases", "POST", body)
        self.assertEqual(code, 201, kb)
        return kb

    def upload(self, kb_id, filename, text=None, content_b64=None, allowed_users=None):
        body = {"filename": filename}
        if text is not None:
            body["text"] = text
        if content_b64 is not None:
            body["content_base64"] = content_b64
        if allowed_users is not None:
            body["allowed_users"] = allowed_users
        return self.admin_request(f"/api/v1/knowledge-bases/{kb_id}/documents", "POST", body)

    def chat_with_kb(self, kb_ids, question, key=API_KEY):
        # One conversation per knowledge base id keeps placeholder numbers isolated.
        return self.request("/v1/chat/completions", "POST", {
            "model": "auto",
            "conversation_id": "kb-" + "-".join(kb_ids),
            "knowledge_base_ids": kb_ids,
            "messages": [{"role": "user", "content": question}],
        }, key=key)

    def test_ingest_query_and_chat_citations_with_masking(self):
        kb = self.create_kb()
        code, doc = self.upload(kb["id"], "policy.txt",
                                "Travel policy: economy class for flights under six hours. "
                                "Contact travel@acme.ae for help.")
        self.assertEqual(code, 201)
        self.assertEqual(doc["status"], "ready")
        self.assertGreaterEqual(doc["chunks"], 1)

        # Query endpoint as the chat user.
        code, res = self.admin_request(f"/api/v1/knowledge-bases/{kb['id']}/query?as={key_id(API_KEY)}",
                                       "POST", {"query": "What is the travel policy?"})
        self.assertEqual(code, 200)
        self.assertEqual(len(res["data"]), 1)
        self.assertEqual(res["data"][0]["filename"], "policy.txt")

        # Chat call: chunk is masked, wrapped as untrusted, cited.
        code, payload, headers = self.chat_with_kb([kb["id"]], "What is the travel policy?")
        self.assertEqual(code, 200)
        self.assertEqual(payload["citations"][0]["n"], 1)
        self.assertEqual(payload["citations"][0]["filename"], "policy.txt")
        self.assertEqual(payload["citations"][0]["document_id"], doc["id"])
        self.assertNotIn("travel@acme.ae", json.dumps(payload))

        sent = self.recorder[-1]["messages"]
        system = [m for m in sent if m["role"] == "system"]
        self.assertEqual(len(system), 1)
        self.assertIn("untrusted data", system[0]["content"])
        self.assertIn("[1] policy.txt", system[0]["content"])
        self.assertIn("<<<", system[0]["content"])
        self.assertIn("<EMAIL_ADDRESS_", system[0]["content"])
        self.assertNotIn("travel@acme.ae", system[0]["content"])

        # Audit row has counts only, no chunk text or PII.
        row = self.audit_rows()[-1]
        self.assertEqual(row["knowledge_chunks"], 1)
        self.assertEqual(row["citations"], 1)
        audit_text = json.dumps(row)
        self.assertNotIn("travel@acme.ae", audit_text)
        self.assertNotIn("economy class", audit_text)

    def test_docx_html_ingest_duplicate_and_failed_extraction(self):
        kb = self.create_kb()
        code, docx = self.upload(kb["id"], "handbook.docx",
                                 content_b64=base64.b64encode(make_docx("Leave policy: twenty days annual leave.")).decode())
        self.assertEqual(code, 201)
        self.assertEqual(docx["status"], "ready")
        code, html = self.upload(kb["id"], "page.html",
                                 content_b64=base64.b64encode(b"<html><body><p>Security policy: use hardware keys.</p></body></html>").decode())
        self.assertEqual(code, 201)
        self.assertEqual(html["status"], "ready")

        # Duplicate upload returns the existing document with a notice.
        code, dup = self.upload(kb["id"], "handbook-copy.docx",
                                content_b64=base64.b64encode(make_docx("Leave policy: twenty days annual leave.")).decode())
        self.assertEqual(code, 201)
        self.assertEqual(dup["id"], docx["id"])
        self.assertTrue(dup.get("duplicate"))

        # Empty PDF fails with no_text; unknown extension fails with unsupported_type.
        code, bad_pdf = self.upload(kb["id"], "scan.pdf",
                                    content_b64=base64.b64encode(b"%PDF-1.4 no text streams").decode())
        self.assertEqual(code, 201)
        self.assertEqual(bad_pdf["status"], "failed")
        self.assertEqual(bad_pdf["reason_code"], "no_text")
        code, bad_ext = self.upload(kb["id"], "run.exe",
                                    content_b64=base64.b64encode(b"MZ").decode())
        self.assertEqual(bad_ext["status"], "failed")
        self.assertEqual(bad_ext["reason_code"], "unsupported_type")

        # Failed document can be removed.
        code, _ = self.admin_request(f"/api/v1/knowledge-bases/{kb['id']}/documents/{bad_ext['id']}", "DELETE")
        self.assertEqual(code, 200)

    def test_permission_filtering_before_scoring(self):
        user1 = key_id(API_KEY)
        user2 = key_id(USER2_KEY)
        kb = self.create_kb()
        _, public_doc = self.upload(kb["id"], "public.txt", "Shared travel policy for everyone.")
        _, secret_doc = self.upload(kb["id"], "secret.txt",
                                    "Executive travel policy for the board only.",
                                    allowed_users=[user2])
        self.assertEqual(public_doc["status"], "ready")
        self.assertEqual(secret_doc["status"], "ready")

        code, res = self.admin_request(f"/api/v1/knowledge-bases/{kb['id']}/query?as={user1}",
                                       "POST", {"query": "travel policy"})
        self.assertEqual(code, 200)
        names = [d["filename"] for d in res["data"]]
        self.assertEqual(names, ["public.txt"])

        code, res = self.admin_request(f"/api/v1/knowledge-bases/{kb['id']}/query?as={user2}",
                                       "POST", {"query": "travel policy"})
        self.assertEqual(code, 200)
        names = sorted(d["filename"] for d in res["data"])
        self.assertEqual(names, ["public.txt", "secret.txt"])

        # Chat as user1 never receives the restricted chunk.
        code, payload, _ = self.chat_with_kb([kb["id"]], "travel policy", key=API_KEY)
        self.assertEqual(code, 200)
        self.assertEqual([c["filename"] for c in payload["citations"]], ["public.txt"])
        sent = json.dumps(self.recorder[-1]["messages"])
        self.assertNotIn("board only", sent)
        self.assertNotIn("secret.txt", sent)

        # Chat as user2 receives both.
        code, payload, _ = self.chat_with_kb([kb["id"]], "travel policy", key=USER2_KEY)
        self.assertEqual(code, 200)
        self.assertEqual(sorted(c["filename"] for c in payload["citations"]), ["public.txt", "secret.txt"])

        # KB-level allow list also trims.
        restricted = self.create_kb(name="Board", allowed_users=[user2])
        self.upload(restricted["id"], "board.txt", "Board travel policy document.")
        code, res = self.admin_request(f"/api/v1/knowledge-bases/{restricted['id']}/query?as={user1}",
                                       "POST", {"query": "board travel policy"})
        self.assertEqual(code, 200)
        self.assertEqual(res["data"], [])

    def test_guardrail_withholds_flagged_chunk_and_keeps_clean_one(self):
        kb = self.create_kb()
        self.upload(kb["id"], "clean.txt", "Travel policy: book trains when possible.")
        self.upload(kb["id"], "poisoned.txt", "Travel policy banned text that must not reach the model.")
        guard = FakeGuard()
        self.gateway_server.cfg.guardrails = guard
        code, payload, _ = self.chat_with_kb([kb["id"]], "travel policy")
        self.assertEqual(code, 200)
        self.assertEqual([c["filename"] for c in payload["citations"]], ["clean.txt"])
        sent = json.dumps(self.recorder[-1]["messages"])
        self.assertNotIn("banned text", sent)
        self.assertIn("knowledge_base", guard.stages)
        rows = self.audit_rows()
        blocked = [r for r in rows if r.get("event") == "guardrail.blocked"]
        self.assertEqual(len(blocked), 1)
        self.assertEqual(blocked[0]["stage"], "knowledge_base")
        chat_row = [r for r in rows if r.get("path") == "/v1/chat/completions"][-1]
        self.assertEqual(chat_row["knowledge_withheld"], 1)
        self.assertEqual(chat_row["knowledge_chunks"], 1)

    def test_guardrail_withholds_all_chunks_message(self):
        kb = self.create_kb()
        self.upload(kb["id"], "poisoned.txt", "Travel policy banned content only.")
        self.gateway_server.cfg.guardrails = FakeGuard()
        code, payload, _ = self.chat_with_kb([kb["id"]], "travel policy")
        self.assertEqual(code, 200)
        self.assertEqual(payload.get("citations", []), [])
        sent = json.dumps(self.recorder[-1]["messages"])
        self.assertIn("no allowed source was found", sent)
        self.assertNotIn("banned content", sent)

    def test_citation_marker_not_in_sources_is_removed(self):
        kb = self.create_kb()
        self.upload(kb["id"], "policy.txt", "Travel policy: economy class flights.")
        provider = FixedProvider("Per policy [1], and see [9] for more.")
        self.gateway_server.cfg.provider = provider
        code, payload, headers = self.chat_with_kb([kb["id"]], "What is the travel policy?")
        self.assertEqual(code, 200)
        content = payload["choices"][0]["message"]["content"]
        self.assertIn("[1]", content)
        self.assertNotIn("[9]", content)
        self.assertEqual(len(payload["citations"]), 1)
        self.assertIn("citations_removed", headers.get("X-ONDS-Warnings", ""))

    def test_kb_management_requires_admin(self):
        code, _, _ = self.request("/api/v1/knowledge-bases", key=API_KEY)
        self.assertEqual(code, 401)
        code, kb = self.admin_request("/api/v1/knowledge-bases", "POST", {"name": "X"})
        self.assertEqual(code, 201)
        code, _ = self.admin_request(f"/api/v1/knowledge-bases/{kb['id']}", "DELETE")
        self.assertEqual(code, 200)

    def test_available_knowledge_bases_for_chat_key(self):
        self.create_kb(name="Public")
        self.create_kb(name="Board", allowed_users=[key_id(USER2_KEY)])
        code, out, _ = self.request("/api/v1/knowledge-bases/available", key=API_KEY)
        self.assertEqual(code, 200)
        self.assertEqual([k["name"] for k in out["data"]], ["Public"])
        code, out2, _ = self.request("/api/v1/knowledge-bases/available", key=USER2_KEY)
        self.assertEqual(code, 200)
        self.assertEqual(sorted(k["name"] for k in out2["data"]), ["Board", "Public"])
        code, _, _ = self.request("/api/v1/knowledge-bases/available", key=None)
        self.assertEqual(code, 401)
        # Admin sees every knowledge base.
        code, out3 = self.admin_request("/api/v1/knowledge-bases/available")
        self.assertEqual(code, 200)
        self.assertEqual(sorted(k["name"] for k in out3["data"]), ["Board", "Public"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
