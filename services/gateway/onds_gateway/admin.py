# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""Admin model: permission keys, built-in roles and the access matrix.

Kept small and data-driven. Routes check permission keys, never role names.
See research/specs/admin-rbac-audit.md section 3.4.
"""

from __future__ import annotations

import csv
import io
import json
import secrets
import time
from typing import Any

# 18 permission keys from the SPEC (admin-rbac-audit.md section 3.4).
PERMISSIONS: list[str] = [
    "workspace.view",
    "workspace.manage",
    "members.view",
    "members.manage",
    "members.ban",
    "roles.manage",
    "models.manage",
    "knowledge.manage",
    "connectors.manage",
    "automations.manage",
    "guardrails.manage",
    "datarules.manage",
    "anonymization.settings",
    "apikeys.manage",
    "apikeys.view",
    "usage.view",
    "budgets.manage",
    "analytics.view",
    "audit.view",
    "audit.export",
    "siem.manage",
    "branding.manage",
]

BUILT_IN_ROLES: list[dict[str, Any]] = [
    {
        "id": "owner",
        "name": "Owner",
        "scope": "org",
        "permissions": list(PERMISSIONS),
    },
    {
        "id": "org_admin",
        "name": "Organisation admin",
        "scope": "org",
        "permissions": list(PERMISSIONS),
    },
    {
        "id": "workspace_admin",
        "name": "Workspace admin",
        "scope": "workspace",
        "permissions": [
            "workspace.manage", "members.manage", "models.manage", "knowledge.manage",
            "connectors.manage", "automations.manage", "guardrails.manage",
            "datarules.manage", "anonymization.settings", "apikeys.manage",
            "apikeys.view", "usage.view", "budgets.manage", "analytics.view",
            "audit.view", "audit.export", "siem.manage", "branding.manage",
        ],
    },
    {
        "id": "collaborator",
        "name": "Collaborator",
        "scope": "workspace",
        "permissions": ["workspace.view", "members.view", "knowledge.manage", "usage.view"],
    },
    {
        "id": "auditor",
        "name": "Auditor",
        "scope": "org",
        "permissions": ["audit.view", "audit.export", "analytics.view", "usage.view"],
    },
    {
        "id": "finance",
        "name": "Finance",
        "scope": "org",
        "permissions": ["usage.view", "budgets.manage", "audit.view"],
    },
]

_ROLE_BY_ID = {r["id"]: r for r in BUILT_IN_ROLES}


def roles_payload() -> dict[str, Any]:
    return {
        "object": "list",
        "data": [
            {
                "id": r["id"],
                "name": r["name"],
                "scope": r["scope"],
                "permissions": sorted(r["permissions"]),
                "built_in": True,
            }
            for r in BUILT_IN_ROLES
        ],
    }


def access_matrix_payload() -> dict[str, Any]:
    data = []
    for r in BUILT_IN_ROLES:
        perms = set(r["permissions"])
        data.append({
            "role_id": r["id"],
            "scope": r["scope"],
            "permissions": {key: (key in perms) for key in PERMISSIONS},
        })
    return {"permissions": PERMISSIONS, "roles": data}


def has_permission(role_id: str, permission: str) -> bool:
    role = _ROLE_BY_ID.get(role_id)
    return bool(role and permission in role["permissions"])


def new_export_id() -> str:
    return "exp_" + secrets.token_hex(8)


def export_created_at() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def render_export(fmt: str, rows: list[dict[str, Any]]) -> tuple[str, str]:
    """Render audit rows as JSON or CSV. Audit rows hold no raw text or PII."""
    if fmt == "csv":
        fields = [
            "ts", "request_id", "actor", "workspace_id", "path", "status",
            "decision", "reason_code", "model_requested", "model_used",
            "latency_ms", "entity_total", "guardrail_decision",
            "guardrail_category", "guardrail_reason_code",
        ]
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k) for k in fields})
        return buf.getvalue(), "text/csv; charset=utf-8"
    payload = json.dumps({"object": "list", "data": rows}, ensure_ascii=False, indent=2)
    return payload, "application/json; charset=utf-8"
