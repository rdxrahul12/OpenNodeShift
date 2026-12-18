# OpenNodeShift — tests (AGPL-3.0-or-later)
"""Phase 3 completion tests: workflow steps, sub-agents, chat slash commands,
worker queue leases, retries, checkpoint resume and the vector table store."""

from __future__ import annotations

import json
import os
import sys
import time
import unittest
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_phase3_finish as tpf  # noqa: E402
from test_phase3_finish import (  # noqa: E402
    DB_URL,
    Phase3FinishBase,
    ScriptedProvider,
    _PSYCOPG,
)
from onds_gateway.agents import AgentService  # noqa: E402
from onds_gateway.knowledge import KnowledgeStore  # noqa: E402
from onds_gateway.vectors import SQLiteVectorStore  # noqa: E402


class Phase3CompleteBase(Phase3FinishBase):
    def mock_calls(self):
        return tpf.MOCK.calls


class WorkflowTests(Phase3CompleteBase):
    def test_workflow_agent_task_approval_tool_and_emit(self):
        cid, tools = self.add_github()
        tool_name = {t["action_key"]: t for t in tools}["issues.get"]["tool_name"]

        def fn(model, messages, params):
            sys_text = " ".join(str(m.get("content") or "") for m in messages
                                if m.get("role") == "system")
            if "Collect data" in sys_text:
                return {"content": "collected draft", "usage": {"total_tokens": 3}}
            return {"content": "reviewed", "usage": {"total_tokens": 2}}

        agents = self.make_agents(ScriptedProvider(fn))
        code, agent = self.admin("/api/v1/agents", "POST", {
            "name": "Workflow Agent", "instructions": "Workflow agent.", "model_ref": "opend-echo",
            "tools_json": [tool_name],
            "workflow_steps": [
                {"id": "collect", "name": "Collect", "kind": "agent_task", "instructions": "Collect data"},
                {"id": "approve", "name": "Approve step", "kind": "ask_approval",
                 "instructions": "Approve the draft.", "next_on_deny": "review"},
                {"id": "fetch", "name": "Fetch issue", "kind": "tool", "action": tool_name,
                 "args_json": {"owner": "acme", "repo": "app", "number": "7"}},
                {"id": "notify", "name": "Notify", "kind": "emit", "event_type": "automation.completed"},
                {"id": "review", "name": "Review", "kind": "agent_task", "instructions": "Review denied draft"},
            ],
        })
        self.assertEqual(code, 201, agent)
        self.assertEqual(len(agent["workflow_steps"]), 5)
        aid = agent["id"]

        code, out = self.admin(f"/api/v1/agents/{aid}/run", "POST", {})
        self.assertEqual(code, 200, out)
        run = out["run"]
        self.assertEqual(run["status"], "waiting_approval", run)
        ap_id = run["approval_id"]
        self.assertTrue(ap_id)
        code, approvals = self.admin("/api/v1/approvals?status=pending")
        self.assertEqual(code, 200)
        pending = next(a for a in approvals["data"] if a["id"] == ap_id)
        self.assertEqual(pending["step_id"], "approve")
        self.assertEqual(pending["kind"], "step_approval")
        self.assertEqual(pending["run_id"], run["id"])
        events_before = len(agents.events)

        code, res = self.admin(f"/api/v1/approvals/{ap_id}/decide", "POST", {"decision": "approve"})
        self.assertEqual(code, 200, res)
        code, detail = self.admin(f"/api/v1/runs/{run['id']}")
        self.assertEqual(detail["status"], "succeeded", detail)
        self.assertIn("collected draft", detail["output"])
        self.assertEqual(len(agents.events), events_before + 1)
        gets = [c for c in self.mock_calls()
                if c["method"] == "GET" and c["path"] == "/repos/acme/app/issues/7"]
        self.assertEqual(len(gets), 1)
        kinds = [s.get("kind") for s in detail["steps"]]
        self.assertIn("agent_task", kinds)
        self.assertIn("approval", kinds)
        self.assertIn("tool", kinds)
        self.assertIn("emit", kinds)
        self.assertNotIn("Approve the draft", json.dumps(self.audit_rows()))

    def test_workflow_deny_routes_to_next_on_deny(self):
        def fn(model, messages, params):
            return {"content": "reviewed by human step", "usage": {"total_tokens": 1}}

        agents = self.make_agents(ScriptedProvider(fn))
        code, agent = self.admin("/api/v1/agents", "POST", {
            "name": "Deny Workflow", "instructions": "Workflow agent.", "model_ref": "opend-echo",
            "workflow_steps": [
                {"id": "approve", "name": "Approve step", "kind": "ask_approval",
                 "instructions": "Approve this.", "next_on_deny": "review"},
                {"id": "notify", "name": "Notify", "kind": "emit", "event_type": "automation.completed"},
                {"id": "review", "name": "Review", "kind": "agent_task", "instructions": "Review the denial."},
            ],
        })
        self.assertEqual(code, 201, agent)
        events_before = len(agents.events)
        code, out = self.admin(f"/api/v1/agents/{agent['id']}/run", "POST", {})
        run = out["run"]
        self.assertEqual(run["status"], "waiting_approval", run)
        code, denied = self.admin(f"/api/v1/approvals/{run['approval_id']}/decide", "POST",
                                  {"decision": "deny"})
        self.assertEqual(code, 200, denied)
        code, detail = self.admin(f"/api/v1/runs/{run['id']}")
        self.assertEqual(detail["status"], "succeeded", detail)
        self.assertIn("reviewed by human step", detail["output"])
        self.assertEqual(len(agents.events), events_before)


class QueueAndResumeTests(Phase3CompleteBase):
    def _agent_service(self, provider, **kwargs):
        cfg = self.gateway_server.cfg
        agents = AgentService(
            workspace_id="ws_test", provider=provider, detect=cfg.detect, guardrails=None,
            knowledge=cfg.knowledge, connectors=cfg.connectors, projects=cfg.projects,
            allowed_models=["auto", "opend-echo"], audit_cb=cfg.audit.write,
            retry_backoffs=kwargs.pop("retry_backoffs", (0.0, 0.0)), **kwargs)
        cfg.connectors.approval_listener = agents.on_approval
        cfg.agents = agents
        return agents

    def test_interrupted_run_resume_from_checkpoint(self):
        cid, tools = self.add_github()
        tool_name = {t["action_key"]: t for t in tools}["issues.get"]["tool_name"]
        calls = {"n": 0}

        def crasher(model, messages, params):
            calls["n"] += 1
            if calls["n"] == 1:
                return {"content": "", "tool_calls": [{
                    "id": "call_1", "type": "function",
                    "function": {"name": tool_name,
                                 "arguments": json.dumps({"owner": "acme", "repo": "app", "number": "7"})}}],
                    "usage": {"total_tokens": 1}}
            raise KeyboardInterrupt()

        agents = self._agent_service(ScriptedProvider(crasher))
        agent = agents.create_agent("admin_x", {"name": "Reader", "instructions": "Read the issue.",
                                                "model_ref": "opend-echo", "tools_json": [tool_name]})
        with self.assertRaises(KeyboardInterrupt):
            agents.run_agent("admin_x", agent["id"], trigger="manual")
        run = next(r for r in agents.runs.values() if r["agent_id"] == agent["id"])
        self.assertEqual(run["status"], "running")
        self.assertEqual(len([c for c in self.mock_calls() if c["path"] == "/repos/acme/app/issues/7"]), 1)

        # Restart from the snapshot: the running run is flagged interrupted.
        snap = json.loads(json.dumps(agents.snapshot()))
        resumed_provider = ScriptedProvider(
            lambda model, messages, params: {"content": "resumed final", "usage": {"total_tokens": 1}})
        agents2 = self._agent_service(resumed_provider, initial=snap, lease_seconds=300)
        self.assertEqual(agents2.runs[run["id"]]["status"], "interrupted")
        self.assertEqual(agents2.runs[run["id"]]["error_code"], "worker_stopped")
        self.assertEqual(agents2.runs[run["id"]]["interrupted_reason"], "restart")

        code, out = self.admin(f"/api/v1/runs/{run['id']}/resume", "POST", {})
        self.assertEqual(code, 200, out)
        self.assertEqual(out["status"], "succeeded", out)
        self.assertEqual(out["output"], "resumed final")
        self.assertEqual(out["resumed_count"], 1)
        # The read tool ran once before the crash and was not replayed on resume.
        self.assertEqual(len([c for c in self.mock_calls() if c["path"] == "/repos/acme/app/issues/7"]), 1)
        # The restored message history carried the saved tool result to the model.
        last_messages = resumed_provider.recorder[0]["messages"]
        self.assertTrue(any(m.get("role") == "tool" and "Existing issue" in str(m.get("content"))
                            for m in last_messages))
        events = [r.get("event") for r in self.audit_rows()]
        self.assertIn("automations.run_interrupted", events)
        self.assertIn("automations.run_resumed", events)
        self.assertNotIn("Existing issue", json.dumps(self.audit_rows()))

        # Resuming a finished run is rejected.
        code, again = self.admin(f"/api/v1/runs/{run['id']}/resume", "POST", {})
        self.assertEqual(code, 409)
        self.assertEqual(again["error"]["code"], "not_resumable")

    def test_side_effect_state_unknown_fails_closed_on_resume(self):
        cid, tools = self.add_github()
        tool_name = {t["action_key"]: t for t in tools}["issues.create"]["tool_name"]
        agents = self._agent_service(ScriptedProvider(
            lambda model, messages, params: {"content": "noop", "usage": {"total_tokens": 1}}))
        agent = agents.create_agent("admin_x", {"name": "Writer", "instructions": "Write.",
                                                "model_ref": "opend-echo", "tools_json": [tool_name]})
        run = agents._new_run(agents.agents[agent["id"]], "admin_x", "manual", "side-effect-1",
                              status="running", is_admin=True)
        run["checkpoint"] = {
            "base_messages": [{"role": "system", "content": "Write."}],
            "task_user": {"role": "user", "content": "Run the task now."},
            "messages": [], "iterations": 0, "total_tokens": 0,
            "pending_side_effect": {"tool_call_id": "call_1", "name": tool_name},
            "workflow": None,
        }
        snap = json.loads(json.dumps(agents.snapshot()))
        agents2 = self._agent_service(ScriptedProvider(
            lambda model, messages, params: {"content": "noop", "usage": {"total_tokens": 1}}), initial=snap)
        self.assertEqual(agents2.runs[run["id"]]["status"], "interrupted")
        out = agents2.resume_run("admin_x", run["id"], is_admin=True)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(out["error_code"], "side_effect_state_unknown")
        self.assertFalse([c for c in self.mock_calls() if c["method"] == "POST"])

    def test_transient_retry_and_worker_queue_leases(self):
        fails = {"n": 0}

        class Flaky(Exception):
            retryable = True

        def fn(model, messages, params):
            if fails["n"] < 2:
                fails["n"] += 1
                raise Flaky("provider timeout")
            return {"content": "ok after retry", "usage": {"total_tokens": 1}}

        agents = self._agent_service(ScriptedProvider(fn), retry_backoffs=(0.0, 0.0))
        agent = agents.create_agent("admin_x", {"name": "Retry Agent", "instructions": "Do it.",
                                                "model_ref": "opend-echo"})
        out = agents.run_agent("admin_x", agent["id"])
        self.assertEqual(out["run"]["status"], "succeeded", out)
        self.assertEqual(out["run"]["retries"], 2)

        # A worker claims a queued run.
        queued = agents._new_run(agents.agents[agent["id"]], "admin_x", "manual", "queue-key-1",
                                 status="queued", is_admin=True)
        done = agents.process_queue()
        self.assertEqual(agents.runs[queued["id"]]["status"], "succeeded", done)
        self.assertEqual(agents.runs[queued["id"]]["attempt"], 1)
        self.assertIsNone(agents.runs[queued["id"]]["lease_owner"])

        # A running run whose lease expired is flagged interrupted, not rerun.
        stale = agents._new_run(agents.agents[agent["id"]], "admin_x", "manual", "lease-key-1",
                                status="running", is_admin=True)
        stale["lease_owner"] = "dead-worker"
        stale["lease_until"] = time.time() - 10
        done = agents.process_queue()
        self.assertEqual(agents.runs[stale["id"]]["status"], "interrupted")
        self.assertEqual(agents.runs[stale["id"]]["interrupted_reason"], "lease_expired")
        self.assertTrue(any(d["run_id"] == stale["id"] and d["status"] == "interrupted" for d in done))


class SubagentTests(Phase3CompleteBase):
    def test_subagent_run_tree_depth_not_allowed_and_fanout(self):
        box = {"child": "", "offered": []}

        def fn(model, messages, params):
            sys_text = " ".join(str(m.get("content") or "") for m in messages
                                if m.get("role") == "system")
            if "PARENT" in sys_text:
                box["offered"] = [t.get("function", {}).get("name")
                                  for t in (params.get("tools") or [])]
                if messages and messages[-1].get("role") == "tool":
                    return {"content": "parent saw: " + str(messages[-1].get("content")),
                            "usage": {"total_tokens": 1}}
                return {"content": "", "tool_calls": [{
                    "id": "call_sub", "type": "function",
                    "function": {"name": "run_subagent",
                                 "arguments": json.dumps({"agent_id": box["child"], "task": "summarise"})}}],
                    "usage": {"total_tokens": 1}}
            return {"content": "child result text", "usage": {"total_tokens": 1}}

        provider = ScriptedProvider(fn)
        agents = self.make_agents(provider)
        child = agents.create_agent("admin_x", {"name": "Child", "instructions": "CHILD",
                                                "model_ref": "opend-echo", "sharing": "workspace"})
        box["child"] = child["id"]
        parent = agents.create_agent("admin_x", {
            "name": "Parent", "instructions": "PARENT", "model_ref": "opend-echo",
            "sharing": "workspace", "nested_agents_json": [child["id"]]})
        out = agents.run_agent("admin_x", parent["id"], trigger="manual")
        run = out["run"]
        self.assertEqual(run["status"], "succeeded", run)
        self.assertIn("child result text", run["output"])
        children = [r for r in agents.runs.values() if r.get("parent_run_id") == run["id"]]
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0]["agent_id"], child["id"])
        self.assertEqual(children[0]["depth"], 1)
        self.assertEqual(children[0]["root_run_id"], run["id"])
        self.assertEqual(children[0]["trigger"], "agent")
        detail = agents.get_run("admin_x", run["id"], is_admin=True)
        self.assertEqual(len(detail["children"]), 1)
        # The parent model was offered the sub-agent tool.
        self.assertIn("run_subagent", box["offered"])
        # Child runs are cancelled with a still-active parent.
        active_parent = agents._new_run(agents.agents[parent["id"]], "admin_x", "manual",
                                        "cancel-parent-1", status="waiting_approval", is_admin=True)
        active_child = agents._new_run(agents.agents[child["id"]], "admin_x", "agent", "child-active-1",
                                       status="waiting_approval", parent_run_id=active_parent["id"], depth=1)
        agents.cancel_run("admin_x", active_parent["id"], is_admin=True)
        self.assertEqual(agents.runs[active_parent["id"]]["status"], "cancelled")
        self.assertEqual(agents.runs[active_child["id"]]["status"], "cancelled")
        self.assertEqual(agents.runs[active_child["id"]]["error_code"], "parent_cancelled")

        # Depth limit (root is 0; depth 3 cannot start a child).
        deep = agents.run_agent("admin_x", parent["id"], trigger="manual", depth=3)
        self.assertIn("Refused: subagent_depth_exceeded", deep["run"]["output"])
        self.assertEqual(len([r for r in agents.runs.values() if r.get("parent_run_id") == deep["run_id"]]), 0)

        # Not in nested_agents_json.
        plain = agents.create_agent("admin_x", {"name": "Plain", "instructions": "PARENT",
                                                "model_ref": "opend-echo"})
        plain_out = agents.run_agent("admin_x", plain["id"], trigger="manual")
        self.assertIn("Refused: subagent_not_allowed", plain_out["run"]["output"])

        # Fan-out limit (max 5 children per run).
        parent_run = agents.runs[run["id"]]
        for i in range(5):
            agents._new_run(agents.agents[child["id"]], "admin_x", "agent", f"fan-{i}",
                            status="succeeded", parent_run_id=parent_run["id"], depth=1)
        text, info = agents._run_subagent_tool(
            parent_run, agents.agents[parent["id"]]["versions"][-1], "admin_x",
            {"agent_id": child["id"], "task": "x"}, "manual")
        self.assertEqual(info.get("code"), "subagent_fanout_exceeded")
        self.assertIn("Refused: subagent_fanout_exceeded", text)

        # Cross-workspace child is refused.
        foreign = agents.create_agent("admin_x", {"name": "Foreign", "instructions": "F",
                                                  "model_ref": "opend-echo", "sharing": "workspace"})
        agents.agents[foreign["id"]]["workspace_id"] = "other_ws"
        cross = agents.create_agent("admin_x", {"name": "Cross", "instructions": "PARENT",
                                                "nested_agents_json": [foreign["id"]]})
        cross_run = agents._new_run(agents.agents[cross["id"]], "admin_x", "manual", "cross-1",
                                    status="running", is_admin=True)
        text, info = agents._run_subagent_tool(
            cross_run, agents.agents[cross["id"]]["versions"][-1], "admin_x",
            {"agent_id": foreign["id"], "task": "x"}, "manual")
        self.assertEqual(info.get("code"), "subagent_cross_workspace_denied")

        audit_text = json.dumps(self.audit_rows())
        self.assertIn("automations.subagent_started", audit_text)
        self.assertIn("automations.subagent_refused", audit_text)
        self.assertNotIn("child result text", audit_text)
        self.assertNotIn("summarise", audit_text)


class ChatSlashTests(Phase3CompleteBase):
    def test_chat_slash_run_list_alias_and_errors(self):
        self.make_agents(self._echo_provider())
        agent = self.create_agent({"name": "Competitor Brief", "instructions": "Write brief.",
                                   "model_ref": "opend-echo", "sharing": "workspace"})
        code, listed, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "conversation_id": "conv-slash",
            "messages": [{"role": "user", "content": "/run"}]})
        self.assertEqual(code, 200, listed)
        self.assertIn("Competitor Brief", listed["choices"][0]["message"]["content"])

        code, out, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "conversation_id": "conv-slash",
            "messages": [{"role": "user", "content": "/run Competitor Brief"}]})
        self.assertEqual(code, 200, out)
        self.assertIn("agent_run", out)
        self.assertEqual(out["agent_run"]["status"], "succeeded", out)
        self.assertEqual(out["agent_run"]["trigger"], "chat")
        self.assertEqual(out["agent_run"]["agent_id"], agent["id"])
        self.assertTrue(out["choices"][0]["message"]["content"])

        code, again, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "conversation_id": "conv-slash",
            "messages": [{"role": "user", "content": "/run Competitor Brief"}]})
        self.assertEqual(code, 200, again)
        self.assertEqual(again["agent_run"]["id"], out["agent_run"]["id"])
        self.assertTrue(again["agent_run"]["duplicate"])

        code, missing, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "messages": [{"role": "user", "content": "/run Nobody"}]})
        self.assertEqual(code, 404, missing)
        self.assertEqual(missing["error"]["code"], "agent_not_found")

        code, trig = self.admin(f"/api/v1/agents/{agent['id']}/triggers", "POST",
                                {"kind": "chat", "alias": "brief"})
        self.assertEqual(code, 201, trig)
        code, alias_out, _ = self.request("/v1/chat/completions", "POST", {
            "model": "auto", "conversation_id": "conv-alias",
            "messages": [{"role": "user", "content": "/run @brief"}]})
        self.assertEqual(code, 200, alias_out)
        self.assertEqual(alias_out["agent_run"]["agent_id"], agent["id"])
        audit_text = json.dumps(self.audit_rows())
        self.assertNotIn("/run Competitor Brief", audit_text)
        self.assertIn("agent_run_id", audit_text)

    def _echo_provider(self):
        from onds_gateway.providers import EchoProvider
        return EchoProvider()


class SecretKeyTests(unittest.TestCase):
    def test_secret_store_accepts_url_safe_base64_key(self):
        import base64
        from onds_gateway.connectors import SecretStore

        key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
        store = SecretStore(key)
        store.put("vault://test/key", "secret-value")
        self.assertEqual(store.get("vault://test/key"), "secret-value")
        bad = SecretStore(base64.urlsafe_b64encode(os.urandom(32)).decode("ascii"))
        self.assertNotEqual(bad.get("vault://test/key"), "secret-value")
        self.assertIsNone(bad.get("vault://test/key"))


class VectorStoreTests(Phase3CompleteBase):
    def test_sqlite_vector_store_and_snapshot_omits_vectors(self):
        vs = SQLiteVectorStore(os.path.join(self.tmp.name, "vectors.sqlite"))
        ks = KnowledgeStore("ws_vec", vector_store=vs)
        kb = ks.create_kb("admin_x", "Policies")
        doc = ks.ingest("admin_x", kb["id"], "travel.txt",
                        text="Travel policy: economy class for flights under six hours.")
        self.assertEqual(doc["status"], "ready", doc)
        snap = json.loads(json.dumps(ks.snapshot()))
        chunk = snap["documents"][doc["id"]]["chunks"][0]
        self.assertNotIn("vector", chunk)
        self.assertTrue(vs.get_vectors("ws_vec", [chunk["chunk_id"]]))

        ks2 = KnowledgeStore("ws_vec", vector_store=vs, initial=snap)
        hits = ks2.retrieve("admin_x", "travel policy flights", [kb["id"]])
        self.assertGreaterEqual(len(hits), 1)
        self.assertEqual(hits[0]["filename"], "travel.txt")

        # A corrupted/missing vector row fails closed (no hit) rather than guessing.
        ks2.delete_document(kb["id"], doc["id"])
        self.assertEqual(vs.get_vectors("ws_vec", [chunk["chunk_id"]]), {})


@unittest.skipUnless(DB_URL and _PSYCOPG, "Postgres database not configured")
class PostgresVectorStoreTests(unittest.TestCase):
    def test_postgres_vector_store_roundtrip(self):
        from onds_gateway.vectors import PostgresVectorStore

        vs = PostgresVectorStore(DB_URL)
        key = "chunk_" + uuid.uuid4().hex
        ws = "ws_pgvec_" + uuid.uuid4().hex[:8]
        try:
            vs.upsert_chunks(ws, [{"chunk_id": key, "document_id": "doc_1", "kb_id": "kb_1",
                                   "vector": [0.5, 0.5, 0.5], "embedding_model": "test"}])
            self.assertEqual(vs.get_vectors(ws, [key]), {key: [0.5, 0.5, 0.5]})
            vs.delete_document(ws, "doc_1")
            self.assertEqual(vs.get_vectors(ws, [key]), {})
        finally:
            vs.delete_kb(ws, "kb_1")


if __name__ == "__main__":
    unittest.main()
