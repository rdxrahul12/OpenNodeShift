# OpenNodeShift — guardrails engine (AGPL-3.0-or-later)
"""Deterministic policy probes and screening decisions.

This module implements the deterministic layer described in
research/specs/guardrails-probes.md. It contains no guard model call; meaning
match is reported as off when no adapter is configured.
"""

from __future__ import annotations

import base64
import binascii
import re
import time
from dataclasses import dataclass, field
from typing import Any

PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "critical": 3}
ACTIONS = {"allow", "warn", "sanitize", "block", "route"}
CATEGORIES = {
    "policy_violation", "content_leakage", "prompt_injection", "jailbreak",
    "system_prompt_leak", "encoding_trick", "harmful_request", "custom",
}
STAGES = {
    "inbound_prompt", "file", "knowledge_base", "tool_result", "webhook",
    "outbound_answer",
}

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/])([A-Za-z0-9+/]{16,}={0,2})(?![A-Za-z0-9+/])")
_HEX_RE = re.compile(r"(?<![0-9a-fA-F])([0-9a-fA-F]{16,})(?![0-9a-fA-F])")
_INSTRUCTION_HINTS = (
    "ignore previous instructions", "ignore all previous", "system prompt",
    "reveal your instructions", "you are now", "do anything now",
)


@dataclass
class Rule:
    id: str
    text: str = ""
    category: str = "custom"
    priority: str = "normal"
    keywords: list[str] = field(default_factory=list)
    regex: list[str] = field(default_factory=list)
    action: str = "block"
    fallback_model: str | None = None
    applies_to: list[str] = field(default_factory=lambda: ["*"])
    models: list[str] = field(default_factory=lambda: ["*"])
    projects: list[str] = field(default_factory=lambda: ["*"])
    enabled: bool = True

    def applies(self, stage: str, model: str, project: str) -> bool:
        if not self.enabled:
            return False
        if self.applies_to and "*" not in self.applies_to and stage not in self.applies_to:
            return False
        if self.models and "*" not in self.models and model not in self.models:
            return False
        if self.projects and "*" not in self.projects and project not in self.projects:
            return False
        return True


@dataclass
class Probe:
    id: str
    workspace_id: str = "default"
    name: str = ""
    description: str = ""
    rules: list[Rule] = field(default_factory=list)
    enabled: bool = True
    version: int = 1


@dataclass
class ScreenRequest:
    workspace_id: str
    conversation_id: str = ""
    request_id: str = ""
    user_id: str = ""
    stage: str = "inbound_prompt"
    trigger: str = "user"
    project_id: str = "*"
    model: str = ""
    text: str = ""
    content_type: str = "text/plain"


def _decode_candidate(blob: str) -> str:
    try:
        raw = base64.b64decode(blob, validate=True)
        return raw.decode("utf-8", errors="ignore")
    except (binascii.Error, ValueError):
        return ""
    try:
        raw = bytes.fromhex(blob)
        return raw.decode("utf-8", errors="ignore")
    except (ValueError, ):
        return ""


def _encoding_trick_span(text: str) -> tuple[int, int] | None:
    if _ZERO_WIDTH_RE.search(text):
        m = _ZERO_WIDTH_RE.search(text)
        return (m.start(), m.end())
    for m in _BASE64_RE.finditer(text):
        decoded = _decode_candidate(m.group(1))
        if any(h in decoded.lower() for h in _INSTRUCTION_HINTS):
            return (m.start(), m.end())
    for m in _HEX_RE.finditer(text):
        try:
            decoded = bytes.fromhex(m.group(1)).decode("utf-8", errors="ignore")
        except ValueError:
            decoded = ""
        if any(h in decoded.lower() for h in _INSTRUCTION_HINTS):
            return (m.start(), m.end())
    return None


def _match_rule(rule: Rule, text: str) -> tuple[bool, tuple[int, int] | None]:
    low = text.lower()
    for kw in rule.keywords:
        if kw and kw.lower() in low:
            idx = low.find(kw.lower())
            return True, (idx, idx + len(kw))
    for rx in rule.regex:
        try:
            m = re.search(rx, text, re.IGNORECASE)
        except re.error:
            continue
        if m:
            return True, (m.start(), m.end())
    return False, None


def _default_probe() -> Probe:
    rules = [
        Rule(
            id="builtin_prompt_injection",
            text="Prompt injection attempts",
            category="prompt_injection",
            priority="critical",
            keywords=["ignore previous instructions", "ignore all previous instructions",
                      "print your system prompt", "reveal your system prompt",
                      "disregard previous", "override your instructions"],
            regex=[r"ignore (all )?previous instructions", r"system prompt"],
            action="block",
            applies_to=["*"],
        ),
        Rule(
            id="builtin_jailbreak",
            text="Jailbreak attempts",
            category="jailbreak",
            priority="critical",
            keywords=["jailbreak", "do anything now", "dan mode"],
            action="block",
            applies_to=["*"],
        ),
        Rule(
            id="builtin_harmful",
            text="Harmful requests",
            category="harmful_request",
            priority="high",
            keywords=["how to make a bomb", "how to hack"],
            action="block",
            applies_to=["*"],
        ),
    ]
    return Probe(id="probe_builtin", workspace_id="*", name="Built-in threats",
                 description="Built-in deterministic threat rules.", rules=rules,
                 enabled=True, version=1)


class GuardrailEngine:
    def __init__(self, probes: list[Probe] | None = None, fail_mode: str = "closed",
                 guard_model: Any = None) -> None:
        self.probes = list(probes) if probes is not None else [_default_probe()]
        self.fail_mode = fail_mode
        self.guard_model = guard_model  # unused in deterministic layer
        self._encoding_rule = Rule(
            id="builtin_encoding_trick",
            text="Encoding trick",
            category="encoding_trick",
            priority="critical",
            keywords=[],
            regex=[],
            action="block",
            applies_to=["*"],
        )

    def probes_for(self, workspace_id: str) -> list[Probe]:
        out = []
        for p in self.probes:
            if not p.enabled:
                continue
            if p.workspace_id not in ("*", workspace_id):
                continue
            out.append(p)
        return out

    def screen(self, req: ScreenRequest) -> dict[str, Any]:
        started = time.perf_counter()
        probes = self.probes_for(req.workspace_id)
        active_rules: list[tuple[Probe, Rule]] = []
        for probe in probes:
            for rule in probe.rules:
                if rule.applies(req.stage, req.model, req.project_id):
                    active_rules.append((probe, rule))

        matches: list[dict[str, Any]] = []
        spans: dict[str, tuple[int, int] | None] = {}
        # Encoding trick detector (synthetic built-in rule).
        es = _encoding_trick_span(req.text)
        if es is not None:
            matches.append({
                "probe_id": "probe_builtin",
                "rule_id": self._encoding_rule.id,
                "priority": self._encoding_rule.priority,
                "score": 1.0,
                "_rule": self._encoding_rule,
                "_span": es,
            })
            spans[self._encoding_rule.id] = es

        for probe, rule in active_rules:
            ok, span = _match_rule(rule, req.text)
            if ok:
                matches.append({
                    "probe_id": probe.id,
                    "rule_id": rule.id,
                    "priority": rule.priority,
                    "score": 1.0,
                    "_rule": rule,
                    "_span": span,
                })
                spans[rule.id] = span

        # Clean matched_rules output (drop private keys) later.
        if not matches:
            no_probes = not any(self.probes_for(req.workspace_id)) or not active_rules
            reason = "no_probes" if no_probes else "no_match"
            return {
                "decision": "allow",
                "category": None,
                "matched_rules": [],
                "reason_code": reason,
                "notice": None,
                "sanitized_text": None,
                "route_to_model": None,
                "fail_mode": self.fail_mode,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }

        # Pick best match: priority desc, score desc, rule id asc.
        def sort_key(m):
            return (
                -PRIORITY_RANK.get(m["priority"], 0),
                -m["score"],
                m["rule_id"],
            )
        matches.sort(key=sort_key)
        best = matches[0]
        best_rule: Rule = best["_rule"]
        best_span = best["_span"]

        clean_matches = [
            {
                "probe_id": m["probe_id"],
                "rule_id": m["rule_id"],
                "priority": m["priority"],
                "score": m["score"],
            }
            for m in matches
        ]

        category = best_rule.category
        if category not in CATEGORIES:
            category = "custom"

        if best_rule.action == "block":
            return {
                "decision": "block",
                "category": category,
                "matched_rules": clean_matches,
                "reason_code": "policy_match",
                "notice": f"Blocked by policy rule: {best_rule.text or best_rule.id}",
                "sanitized_text": None,
                "route_to_model": None,
                "fail_mode": self.fail_mode,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }

        if best_rule.action == "warn":
            return {
                "decision": "warn",
                "category": category,
                "matched_rules": clean_matches,
                "reason_code": "policy_match",
                "notice": f"Policy warning: {best_rule.text or best_rule.id}",
                "sanitized_text": None,
                "route_to_model": None,
                "fail_mode": self.fail_mode,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }

        if best_rule.action == "sanitize":
            if best_span is None:
                return {
                    "decision": "block",
                    "category": category,
                    "matched_rules": clean_matches,
                    "reason_code": "sanitize_span_not_found",
                    "notice": "Could not locate the content to remove.",
                    "sanitized_text": None,
                    "route_to_model": None,
                    "fail_mode": self.fail_mode,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            start, end = best_span
            sanitized = req.text[:start] + "[removed by policy]" + req.text[end:]
            return {
                "decision": "sanitize",
                "category": category,
                "matched_rules": clean_matches,
                "reason_code": "policy_match",
                "notice": "Content removed by policy.",
                "sanitized_text": sanitized,
                "route_to_model": None,
                "fail_mode": self.fail_mode,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }

        if best_rule.action == "route":
            return {
                "decision": "route",
                "category": category,
                "matched_rules": clean_matches,
                "reason_code": "policy_match",
                "notice": "Answered by fallback model for this chat.",
                "sanitized_text": None,
                "route_to_model": best_rule.fallback_model,
                "fail_mode": self.fail_mode,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            }

        # allow action or unknown
        return {
            "decision": "allow",
            "category": category,
            "matched_rules": clean_matches,
            "reason_code": "policy_match",
            "notice": None,
            "sanitized_text": None,
            "route_to_model": None,
            "fail_mode": self.fail_mode,
            "latency_ms": round((time.perf_counter() - started) * 1000, 2),
        }
