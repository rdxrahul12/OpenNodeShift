# OpenNodeShift — gateway (AGPL-3.0-or-later)
"""Admin model: permission keys, built-in roles and the access matrix.

Kept small and data-driven. Routes check permission keys, never role names.
See research/specs/admin-rbac-audit.md section 3.4.
"""

from __future__ import annotations

import csv
import datetime as _dt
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


def period_start(period: str, now: float | None = None) -> float:
    """UTC epoch seconds at the start of the current budget period."""
    now_dt = _dt.datetime.fromtimestamp(now if now is not None else time.time(), _dt.timezone.utc)
    if period == "weekly":
        start = (now_dt - _dt.timedelta(days=now_dt.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    elif period == "yearly":
        start = now_dt.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    else:  # monthly (default)
        start = now_dt.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    return start.timestamp()


def parse_ts(value: Any) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return _dt.datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=_dt.timezone.utc).timestamp()
    except ValueError:
        return None


def _row_cost(row: dict[str, Any]) -> float:
    cost = row.get("cost_usd")
    if isinstance(cost, dict):
        total = cost.get("total")
        return float(total) if isinstance(total, (int, float)) else 0.0
    if isinstance(cost, (int, float)):
        return float(cost)
    return 0.0


def usage_summary(rows: list[dict[str, Any]], group_by: str = "model",
                  from_ts: float | None = None, to_ts: float | None = None) -> dict[str, Any]:
    """Aggregate audit rows into numeric usage totals and groups (no text)."""
    groups: dict[str, dict[str, Any]] = {}
    totals = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "cost_usd": 0.0}
    for row in rows:
        ts = parse_ts(row.get("ts"))
        if from_ts is not None and ts is not None and ts < from_ts:
            continue
        if to_ts is not None and ts is not None and ts > to_ts:
            continue
        usage = row.get("usage") if isinstance(row.get("usage"), dict) else {}
        inp = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        out = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        total = int(usage.get("total_tokens") or (inp + out))
        cost = _row_cost(row)
        if group_by == "user":
            key = str(row.get("actor") or "anonymous")
        elif group_by == "workspace":
            key = str(row.get("workspace_id") or "default")
        else:
            key = str(row.get("model_used") or row.get("model_requested") or "unknown")
        bucket = groups.setdefault(key, {"key": key, "requests": 0, "input_tokens": 0,
                                         "output_tokens": 0, "total_tokens": 0, "cost_usd": 0.0})
        bucket["requests"] += 1
        bucket["input_tokens"] += inp
        bucket["output_tokens"] += out
        bucket["total_tokens"] += total
        bucket["cost_usd"] += cost
        totals["requests"] += 1
        totals["input_tokens"] += inp
        totals["output_tokens"] += out
        totals["total_tokens"] += total
        totals["cost_usd"] += cost
    return {
        "object": "usage_summary",
        "group_by": group_by,
        "totals": totals,
        "groups": sorted(groups.values(), key=lambda g: g["total_tokens"], reverse=True),
    }


def budget_spend(rows: list[dict[str, Any]], budget: dict[str, Any], workspace_id: str,
                 now: float | None = None) -> float:
    """Spend for one budget in its current period (tokens or priced USD)."""
    since = period_start(str(budget.get("period") or "monthly"), now)
    scope = str(budget.get("scope") or "workspace")
    scope_id = str(budget.get("scope_id") or "")
    metric = str(budget.get("metric") or "tokens")
    total = 0.0
    for row in rows:
        ts = parse_ts(row.get("ts"))
        if ts is not None and ts < since:
            continue
        if scope == "member" and scope_id and str(row.get("actor") or "") != scope_id:
            continue
        if scope == "workspace" and scope_id and scope_id not in ("*", workspace_id, str(row.get("workspace_id") or "")):
            continue
        if scope == "org" and scope_id and scope_id not in ("*", workspace_id):
            continue
        if metric == "usd":
            total += _row_cost(row)
        else:
            usage = row.get("usage") if isinstance(row.get("usage"), dict) else {}
            inp = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
            out = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
            total += int(usage.get("total_tokens") or (inp + out))
    return total


def applicable_budget(budgets: list[dict[str, Any]], actor: str, workspace_id: str) -> dict[str, Any] | None:
    """Pick the most specific enabled budget: member > workspace > org."""
    rank = {"member": 3, "workspace": 2, "agent": 2, "org": 1}
    candidates = []
    for b in budgets:
        if not b.get("enabled", True):
            continue
        scope = str(b.get("scope") or "workspace")
        scope_id = str(b.get("scope_id") or "")
        if scope == "member":
            if scope_id and scope_id != actor:
                continue
        elif scope in ("workspace", "agent"):
            if scope_id and scope_id not in ("*", workspace_id):
                continue
        candidates.append((rank.get(scope, 0), b))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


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
