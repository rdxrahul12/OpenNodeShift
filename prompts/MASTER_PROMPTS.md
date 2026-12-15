# MASTER PROMPTS — Build the open-source NodeShift alternative with REA

How to use: paste one prompt at a time into your coding agent (Claude Code, Codex,
Cursor, …) **inside this folder**. Work in order. Do not skip the evidence rules.
Update checkboxes in `../docs/PLAN.md` as each prompt finishes.

Global rules for every prompt below:
- Public sources only. No leaked/private NodeShift code, keys, accounts or assets.
- Record evidence (URL + date + exact observed behaviour). Mark unknowns as unknowns.
- Clean-room: SPEC first, code second. Never copy NodeShift code/copy/design/branding.
- Arabic + English are both first-class. Fail-closed is the default.
- End every task by listing: files changed, evidence used, unknowns, next prompt.

---

## P0 — Setup REA and verify (do first, once)

```
Read GOAL.md, docs/PLAN.md, research/02-reverse-engineer-anything.md in this folder.
1) Check references/clone-rea.log — is the clone of https://github.com/morluto/rea
   complete (references/rea/README.md, AGENTS.md, docs/getting-started/ exist)?
   If not, finish the shallow clone in the background and report when done.
2) Read references/rea/README.md and docs/getting-started/installation.md.
   Tell me the exact setup steps for my agent (from a trusted folder OUTSIDE this
   project), then run: npx rea-agents setup — show me the plan before applying changes
   to my agent config. Backups first, as upstream does.
3) After restart, verify REA MCP/CLI responds (e.g. run its readiness/diagnose command).
   Report: what works, what needs a licence/tool (Hopper/Ghidra/IDA/JADX) I may not have,
   and which REA features we will actually use for a public website target.
Do NOT analyse any NodeShift binary. We only study public website behaviour.
```

## P1 — Anonymisation SPEC (the core feature)

```
Use REA website analysis + public pages only. Goal: write research/specs/anonymization.md.
Sources: https://nodeshift.com/uae/anonymization and /uae/platform (Anonymization area).
Answer with evidence: detection inputs (chat, files, tool results, API, bots, images);
the 4 steps detect→mask→answer→restore; placeholder naming (<PERSON_1> etc.);
200+ types — list every type named on the page with its example; languages incl.
Arabic-Indic digits; custom entities (keyword lists, regex, per-workspace toggles,
strictness); multi-turn consistency (same person→same placeholder, inflected forms);
fail-closed behaviour; lab behaviour; ~100ms claim (mark as their claim, unverified by us).
Then: OUR spec — inputs/outputs, placeholder map lifecycle, restore rules, edge cases
(placeholder collisions, model echoing placeholders, partial names), failure modes,
and ≥15 test cases copied from observed examples (Emirates ID 784-1988-1234567-1,
IBAN AE07…, phone +971…, Arabic sentence). Tag the SPEC: REA / AI-RE / Rebuild, and why.
No NodeShift code or copy in the output — behaviour facts only, in our words.
```

## P2 — Guardrails / probes SPEC

```
Write research/specs/guardrails-probes.md from https://nodeshift.com/uae/security
(and platform Security area). Evidence needed: probe defined as plain sentence or
uploaded policy doc; meaning-matching across languages (their EN/AR/RU examples);
block vs reroute-to-safer-model; inbound screening points (prompts, files, KB,
tool results, webhooks) and optional outbound screen; prompt-injection and
system-prompt-leak categories; fail open/closed setting; approval levels per
connector action incl. org minimum and toolset removal; SAML SSO + DNS-verified
domains + group→role + Access Matrix + ban-everywhere; Security Analytics
(flagged/safe counts, categories, who→model→tools map, audited exports without text).
End with OUR design: probe schema, decision enum (allow/warn/sanitize/block/route),
audit events, and ≥10 test cases. Tag REA/AI-RE/Rebuild.
```

## P3 — Model gateway + chat SPEC

```
Write research/specs/model-gateway.md and research/specs/chat-knowledge.md from
https://nodeshift.com/uae/chat. Cover: 240+ models claim (note variance: 140+/169
elsewhere — record all three numbers with URLs/dates); families (public vs open vs
UAE-built Falcon/K2/Jais vs BYO); pick-model, side-by-side compare, workspace defaults;
Auto mode decisions (model, search, think-longer, make-file); BYO models/keys/
subscriptions; OpenAI-compatible + Ollama endpoints; web search + Deep Research with
citations; memory/custom instructions scope; ⌘K global search; folders + semantic search;
knowledge base/projects with citations; file/deck/diagram generation from one prompt.
OUR spec: provider adapter interface (one internal OpenAI-compatible shape), model
registry-as-config, per-workspace allowlist, key storage rules (never logged, vault),
streaming, usage metering per request. ≥10 test cases. Tag REA/AI-RE/Rebuild.
```

## P4 — Admin, RBAC, audit, budgets SPEC

```
Write research/specs/admin-rbac-audit.md from /uae/admin + platform Admin area.
Cover: workspaces (+private), members, 40+ permission families (list named ones),
model governance, usage/cost by model/user/workspace + spike detection, budgets with
80/90/95/100% alerts, 590 audit actions → SIEM (QRadar/Splunk/Wazuh/ArcSight, syslog/TLS),
white-label items, mobile admin. OUR spec: role/permission model (keep it small but
extensible), audit event schema (actor, action, workspace, target, decision, hashes —
never raw PII), SIEM export formats, retention. ≥10 test cases. Tag REA/AI-RE/Rebuild.
```

## P5 — Connectors + MCP SPEC

```
Write research/specs/connectors.md from /uae/connectors. Cover: 3,380 claimed in 21
categories (list categories + counts as observed), popular connectors, approval flow
example (Jira create → Approve/Deny), MCP servers, custom HTTP APIs + OpenAPI import,
permission-respecting sync (user sees only what they could see at source, from llms-full).
OUR spec: connector interface (auth, tools, approval level per action), MCP client,
OpenAPI→tools generation rules, secret handling, audit. Pick our first 5 native
connectors and justify by licence/effort. ≥10 test cases. Tag REA/AI-RE/Rebuild.
```

## P6 — Agents & workflows SPEC

```
Write research/specs/agents.md from /uae/agents. Cover: agent shape (instructions,
model, tools, project, sharing, stats), 4 triggers (manual/schedule cron+timezone/
webhook/event), multi-step workflows with approval steps, agents-starting-agents,
output checks + retry, unattended safety (screening, anonymisation, run limits,
auto-pause after failures, every run audited), Manus import claim.
OUR spec: trigger registry, run state machine, approval queue, output-check contract,
idempotency + limits. ≥10 test cases (incl. blocked-send and failed-run-pause). Tag it.
```

## P7 — Meetings SPEC

```
Write research/specs/meetings.md from /uae/meetings + llms-full meeting section.
Cover: join Zoom/Meet/Teams, transcripts with speakers, summaries, action items,
click-line-to-jump, uploads, browser-extension recording, calendar auto-join,
fully on-prem mode; ingestion modes (upload, Teams Graph, Zoom API/webhooks, drop-zone);
Arabic+English STT; compliance/risk signals; trend dashboards.
OUR spec: upload-first pipeline (local Whisper), diarisation option, storage/RBAC,
search over transcripts, action-item extraction contract. ≥8 test cases. Tag it.
```

## P8 — Deployment SPEC

```
Write research/specs/deployment.md from /uae/deploy. Cover: 4 modes (cloud SaaS,
on-prem one-server, air-gapped, hybrid), sizes (4vCPU/16GB … 16/64), stack shown
(Postgres/Redis/object/vector/OpenBao), single egress gateway + kill switch, TLS options,
hardened containers, pinned images, SBOM/SLSA/AI-BOM, offline signed licence (their mode),
K8s Helm chart, clients pointing at your server (web/mobile/desktop/extension/Matrix bot),
versioned upgrades + auto migrations, no-GPU-needed-for-platform claim.
OUR spec: Docker Compose one-server (v1), Helm (v2), air-gapped bundle process,
no-telemetry rule, secret management, backup/restore. Tag it.
```

## P9 — API SPEC (integration surface)

```
Write research/specs/api.md. From public pages: OpenAI-compatible
/v1/chat/completions and /v1/responses with scoped API keys; anonymisation applies
to API incl. tool definitions/results; bots (Teams/Slack/Telegram/WhatsApp/Matrix).
OUR spec: full REST surface (auth, chat completions streaming, models list, files,
knowledge, agents, connectors, admin, audit export), versioning, error shape,
rate limits, idempotency keys, webhook signing. Include ≥3 curl examples that a
third party can run against a fresh install. This is our public integration contract —
write it as OUR API, compatible in shape with the OpenAI standard, not as a copy.
```

## P10 — Clean-room implementation kickoff (after SPECs pass review)

```
Read research/specs/anonymization.md + model-gateway.md + guardrails-probes.md.
Propose the MVP repo layout from docs/PLAN.md §3 and implement ONLY:
1) detection service: rules+checksums for IDs/IBAN/cards/phones/emails/secrets (EN/AR
   samples from the SPEC test cases), placeholder map, restore, fail-closed;
2) gateway: OpenAI-compatible endpoint proxying to one provider adapter (start with a
   local fake/echo provider in tests) with masking in front and restore behind;
3) audit log row per request (no raw PII in logs).
Write tests FIRST from the SPEC examples. Run them. Report exactly what passes/fails.
No NodeShift code, copy, assets, names or colours anywhere. Our licence header only.
```

## P11 — Full-page audit sweep (repeatable, anytime)

```
Re-read GOAL.md §3 and research/01-nodeshift-uae.md §3 (67 features, 10 areas).
For each feature: SPEC exists? implemented? tested? evidence link still valid?
Output a table: feature | spec:done/missing | code:done/missing | tests:pass/fail |
gap/action. Then list the next 3 highest-value gaps in priority order
(anonymisation > gateway > probes > admin/audit > knowledge > connectors > agents >
meetings > clients). Do not start coding — report only.
```

## P12 — Licence & branding guard (run before every release)

```
Audit the repo: 1) grep for NodeShift name/logo/colours/copy — allowed only in docs
comparison context, never as our branding; 2) every third-party dep has a licence in
docs/THIRD_PARTY.md compatible with our licence; 3) fonts/images/models provenance
recorded; 4) no certification claims we do not hold (ISO 27001/SOC 2 wording);
5) REA/evidence tags honest per SPEC. Report violations with file:line. Fix nothing
silently — list first, then ask.
```

---

### REA direct prompt (from upstream pattern — adapt per feature)

```
Use REA to investigate this public website: https://nodeshift.com/uae/<page>
Question: <one focused behaviour question>.
Show evidence for every claim (URL, observed input→output), state limitations and
unknowns, and end with a clean-room SPEC section we can implement without copying
their code or copy. Tag: REA / AI-RE / Rebuild.
```
