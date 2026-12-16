#!/usr/bin/env python3
# OpenNodeShift — gateway entry point (AGPL-3.0-or-later)
"""Run the OpenAI-compatible gateway from environment variables."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from onds_gateway.audit import AuditLog  # noqa: E402
from onds_gateway.detect_client import DetectClient  # noqa: E402
from onds_gateway.providers import EchoProvider, OpenAICompatProvider  # noqa: E402
from onds_gateway.server import GatewayConfig, make_server  # noqa: E402


def build_config() -> GatewayConfig:
    keys = [k.strip() for k in os.environ.get("ONDS_API_KEYS", "").split(",") if k.strip()]
    upstream_url = os.environ.get("ONDS_UPSTREAM_URL", "").strip()
    echo_model = os.environ.get("ONDS_ECHO_MODEL", "opend-echo")
    if upstream_url:
        provider = OpenAICompatProvider(
            base_url=upstream_url,
            api_key=os.environ.get("ONDS_UPSTREAM_KEY", ""),
            model_map={
                "auto": os.environ.get("ONDS_UPSTREAM_MODEL", "auto"),
            },
        )
        default_models = "auto"
    else:
        provider = EchoProvider()
        default_models = "auto," + echo_model
    models = [m.strip() for m in os.environ.get("ONDS_MODELS", default_models).split(",") if m.strip()]
    return GatewayConfig(
        api_keys=keys,
        allowed_models=models,
        detect=DetectClient(os.environ.get("ONDS_DETECT_URL", "http://127.0.0.1:8010")),
        provider=provider,
        audit=AuditLog(os.environ.get("ONDS_AUDIT_LOG", "audit.jsonl")),
        workspace_id=os.environ.get("ONDS_WORKSPACE_ID", "default"),
        echo_model=echo_model,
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
