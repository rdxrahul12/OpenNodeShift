#!/usr/bin/env python3
# OpenNodeShift — gateway entry point (AGPL-3.0-or-later)
"""Run the OpenAI-compatible gateway from environment variables."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from onds_gateway.audit import AuditLog, UsageMeter  # noqa: E402
from onds_gateway.detect_client import DetectClient  # noqa: E402
from onds_gateway.guardrails_client import GuardrailClient  # noqa: E402
from onds_gateway.adapters import AnthropicProvider, GoogleProvider  # noqa: E402
from onds_gateway.providers import EchoProvider, OpenAICompatProvider  # noqa: E402
from onds_gateway.server import GatewayConfig, make_server  # noqa: E402
from onds_gateway.knowledge import KnowledgeStore  # noqa: E402
from onds_gateway.connectors import ConnectorService  # noqa: E402
from onds_gateway.persistence import StateStore  # noqa: E402
from onds_gateway.projects import ProjectStore  # noqa: E402
from onds_gateway.agents import AgentService  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402


def build_config() -> GatewayConfig:
    keys = [k.strip() for k in os.environ.get("ONDS_API_KEYS", "").split(",") if k.strip()]
    admin_keys = [k.strip() for k in os.environ.get("ONDS_ADMIN_KEYS", "").split(",") if k.strip()]
    db_url = (
        os.environ.get("ONDS_DATABASE_URL")
        or os.environ.get("ONDS_POSTGRES_URL")
        or os.environ.get("DATABASE_URL")
    )
    upstream_url = os.environ.get("ONDS_UPSTREAM_URL", "").strip()
    upstream_key = os.environ.get("ONDS_UPSTREAM_KEY", "")
    upstream_model = os.environ.get("ONDS_UPSTREAM_MODEL", "") or "auto"
    provider_name = os.environ.get("ONDS_PROVIDER", "").strip().lower()
    echo_model = os.environ.get("ONDS_ECHO_MODEL", "opend-echo")
    model_map = {"auto": upstream_model}
    if provider_name == "anthropic":
        provider = AnthropicProvider(
            api_key=upstream_key or os.environ.get("ANTHROPIC_API_KEY", ""),
            base_url=upstream_url or "https://api.anthropic.com/v1",
            model_map=model_map,
        )
        default_models = "auto"
    elif provider_name == "google":
        provider = GoogleProvider(
            api_key=upstream_key or os.environ.get("GOOGLE_API_KEY", ""),
            base_url=upstream_url or "https://generativelanguage.googleapis.com/v1beta",
            model_map=model_map,
        )
        default_models = "auto"
    elif upstream_url:
        provider = OpenAICompatProvider(
            base_url=upstream_url,
            api_key=upstream_key,
            model_map=model_map,
        )
        default_models = "auto"
    else:
        provider = EchoProvider()
        default_models = "auto," + echo_model
    models = [m.strip() for m in os.environ.get("ONDS_MODELS", default_models).split(",") if m.strip()]
    web_dir = os.environ.get("ONDS_WEB_DIR", "").strip()
    if not web_dir:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        default_web = os.path.join(root, "apps", "web")
        web_dir = default_web if os.path.isdir(default_web) else ""
    workspace_id = os.environ.get("ONDS_WORKSPACE_ID", "default")
    detect = DetectClient(os.environ.get("ONDS_DETECT_URL", "http://127.0.0.1:8010"))
    guardrails = GuardrailClient(os.environ.get("ONDS_GUARDRAILS_URL", "http://127.0.0.1:8020"))
    audit = AuditLog(os.environ.get("ONDS_AUDIT_LOG", "audit.jsonl"), database_url=db_url)
    state = StateStore(db_url, os.environ.get("ONDS_STATE_PATH") or None)
    embedding = {
        "url": os.environ.get("ONDS_EMBEDDING_URL", "").strip(),
        "model": os.environ.get("ONDS_EMBEDDING_MODEL", "").strip() or "embedding-1",
        "api_key": os.environ.get("ONDS_EMBEDDING_KEY", ""),
    }
    vector_store = None
    vector_mode = os.environ.get("ONDS_VECTOR_STORE", "").strip().lower()
    if vector_mode not in ("json", "none", "off", "memory"):
        try:
            if db_url:
                from onds_gateway.vectors import PostgresVectorStore
                vector_store = PostgresVectorStore(db_url)
            elif os.environ.get("ONDS_STATE_PATH") and vector_mode in ("sqlite", "table"):
                from onds_gateway.vectors import SQLiteVectorStore
                vector_store = SQLiteVectorStore(os.environ["ONDS_STATE_PATH"])
        except Exception:
            vector_store = None
    knowledge = KnowledgeStore(
        workspace_id=workspace_id,
        on_change=lambda data: state.save("knowledge", data), initial=state.load("knowledge"),
        embedding=embedding, vector_store=vector_store,
    )
    connectors = ConnectorService(
        workspace_id=workspace_id,
        detect=detect,
        guardrails=guardrails,
        audit_cb=audit.write,
        allow_local_hosts=os.environ.get("ONDS_ALLOW_LOCAL_CONNECTORS", "").lower() in ("1", "true", "yes"),
        approval_ttl=int(os.environ.get("ONDS_APPROVAL_TTL", "900") or 900),
        secret_key_b64=os.environ.get("ONDS_SECRET_KEY") or None,
        on_change=lambda data: state.save("connectors", data), initial=state.load("connectors"),
        stdio_allowlist=[c.strip() for c in os.environ.get("ONDS_MCP_STDIO_ALLOWLIST", "").split(",") if c.strip()],
    )
    projects = ProjectStore(workspace_id=workspace_id,
                            on_change=lambda data: state.save("projects", data),
                            initial=state.load("projects"))
    cfg = GatewayConfig(
        web_dir=web_dir or None,
        admin_keys=admin_keys,
        api_keys=keys,
        allowed_models=models,
        detect=detect,
        provider=provider,
        audit=audit,
        usage=UsageMeter(db_url) if db_url else None,
        workspace_id=workspace_id,
        echo_model=echo_model,
        guardrails=guardrails,
        guard_fail_mode=os.environ.get("ONDS_GUARD_FAIL_MODE", "closed"),
        outbound_screening=os.environ.get("ONDS_OUTBOUND_SCREENING", "").lower() in ("1", "true", "yes"),
        route_stickiness=os.environ.get("ONDS_ROUTE_STICKINESS", "1").lower() in ("1", "true", "yes"),
        rate_limit_rpm=int(os.environ.get("ONDS_RATE_LIMIT_RPM", "0") or 0),
        knowledge=knowledge,
        connectors=connectors,
        projects=projects,
    )
    agents = AgentService(
        workspace_id=workspace_id, provider=provider, detect=detect, guardrails=guardrails,
        knowledge=knowledge, connectors=connectors, projects=projects, allowed_models=models,
        audit_cb=audit.write, guard_fail_mode=os.environ.get("ONDS_GUARD_FAIL_MODE", "closed"),
        on_change=lambda data: state.save("agents", data), initial=state.load("agents"),
        secret_key_b64=os.environ.get("ONDS_SECRET_KEY") or None,
    )
    connectors.approval_listener = agents.on_approval
    cfg.agents = agents
    return cfg


def main() -> None:
    cfg = build_config()
    scheduler_on = os.environ.get("ONDS_AGENTS_SCHEDULER", "").lower() in ("1", "true", "yes")
    worker_on = os.environ.get("ONDS_AGENTS_WORKER", "").lower() in ("1", "true", "yes")
    if (scheduler_on or worker_on) and cfg.agents is not None:
        def _loop() -> None:
            while True:
                try:
                    if scheduler_on:
                        cfg.agents.tick_schedules()
                    if worker_on:
                        cfg.agents.process_queue()
                except Exception:
                    pass
                time.sleep(30)
        threading.Thread(target=_loop, name="onds-scheduler", daemon=True).start()
    host = os.environ.get("ONDS_GATEWAY_HOST", "127.0.0.1")
    port = int(os.environ.get("ONDS_GATEWAY_PORT", "8080"))
    server = make_server(cfg, host=host, port=port)
    sys.stderr.write("[gateway] listening on %s:%s provider=%s\n" % (host, port, cfg.provider.name))
    if not cfg.api_keys:
        sys.stderr.write("[gateway] WARNING: ONDS_API_KEYS is empty; every request will be rejected with 401.\n")
    server.serve_forever()


if __name__ == "__main__":
    main()
