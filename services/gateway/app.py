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
    return GatewayConfig(
        web_dir=web_dir or None,
        admin_keys=admin_keys,
        api_keys=keys,
        allowed_models=models,
        detect=DetectClient(os.environ.get("ONDS_DETECT_URL", "http://127.0.0.1:8010")),
        provider=provider,
        audit=AuditLog(os.environ.get("ONDS_AUDIT_LOG", "audit.jsonl"), database_url=db_url),
        usage=UsageMeter(db_url) if db_url else None,
        workspace_id=os.environ.get("ONDS_WORKSPACE_ID", "default"),
        echo_model=echo_model,
        guardrails=GuardrailClient(os.environ.get("ONDS_GUARDRAILS_URL", "http://127.0.0.1:8020")),
        guard_fail_mode=os.environ.get("ONDS_GUARD_FAIL_MODE", "closed"),
        outbound_screening=os.environ.get("ONDS_OUTBOUND_SCREENING", "").lower() in ("1", "true", "yes"),
        route_stickiness=os.environ.get("ONDS_ROUTE_STICKINESS", "1").lower() in ("1", "true", "yes"),
        rate_limit_rpm=int(os.environ.get("ONDS_RATE_LIMIT_RPM", "0") or 0),
    )


def main() -> None:
    cfg = build_config()
    host = os.environ.get("ONDS_GATEWAY_HOST", "127.0.0.1")
    port = int(os.environ.get("ONDS_GATEWAY_PORT", "8080"))
    server = make_server(cfg, host=host, port=port)
    sys.stderr.write("[gateway] listening on %s:%s provider=%s\n" % (host, port, cfg.provider.name))
    if not cfg.api_keys:
        sys.stderr.write("[gateway] WARNING: ONDS_API_KEYS is empty; every request will be rejected with 401.\n")
    server.serve_forever()


if __name__ == "__main__":
    main()
