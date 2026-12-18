# PLAN — Open-source alternative to NodeShift (clean-room, REA method)

Companion to [`../GOAL.md`](../GOAL.md). Research:
[`../research/01-nodeshift-uae.md`](../research/01-nodeshift-uae.md),
[`../research/02-reverse-engineer-anything.md`](../research/02-reverse-engineer-anything.md).
Prompts: [`../prompts/MASTER_PROMPTS.md`](../prompts/MASTER_PROMPTS.md).

Working name: **PROJECT-TBD** (real name + GitHub repo decided later — Phase 0 gate).

---

## 0. Decisions to make first (Phase 0 gate — before any product code)

| Decision | Options | Recommendation | Why |
|---|---|---|---|
| Name | TBD | Pick something meaning "private AI gateway" in EN/AR-friendly form; check trademark/domain/GitHub availability | Must not collide with NodeShift or others |
| Licence | AGPL-3.0 / Apache-2.0 / MIT | **AGPL-3.0** for the platform core | Prevents closed forks of a privacy tool; hosted-modified versions must share source. (Apache-2.0 if we want max enterprise adoption — decide consciously.) |
| Repo location | New GitHub org/repo (later) | Created only after name+licence | User instruction: repo later |
| Auth | Keycloak (OIDC+SAML) | Keycloak, deployed by our compose/Helm | One component covers both protocols; battle-tested |
| Language/stack | Python services + Next.js/TypeScript web *or* all-TypeScript | Python (detection, RAG, meetings) + TypeScript web; Go only if needed for gateway perf | PII/NER/RAG ecosystem is Python; web is TS. Measure before adding languages. |
| DB / queue / vector | Postgres (+pgvector), Redis, S3-compatible | Start pgvector; split to Qdrant later only if needed | Fewer moving parts for one-server install |
| Models | Providers: OpenAI, Anthropic, Google, Mistral via API keys; local: Ollama/vLLM endpoints | Adapters behind OpenAI-compatible internal API | Matches NodeShift's BYO model promise; no lock-in |
| PII detection | Rules+checksums (fast, deterministic) + NER model (names/orgs) | Hybrid, like their described engine: regex/checksum/context + transformer NER (e.g. multilingual) locally | Arabic names/orgs need NER; IDs/IBANs/cards need checksums |
| Guardrail probes | Guard-model classifier (configurable endpoint) + deterministic fallbacks | Pluggable: keyword/regex probes always; LLM-judge probe optional per workspace | Works air-gapped with local model; audit every decision |
| Agents runtime | Build minimal scheduler+tool loop; evaluate OpenClaw (OSS) for chat-app agent habits | Build core; borrow patterns, not code, unless licence fits | Governance (approvals/audit) must be ours |
| Connector sources | MCP servers, OpenAPI import, native SDKs (M365/Google/Slack/Jira/GitHub first) | Generic MCP+OpenAPI first | 3,380 native connectors is not a v1 goal |

## 1. Architecture (target, v1)

```
                         ┌─────────────────────────────────────────────┐
 Clients                 │  PROJECT-TBD  (single tenancy per install)  │
 ─────────               │                                             │
 Web app (Next.js) ─────►│  API Gateway / BFF ── Auth (OIDC/SAML via   │
 Mobile/PWA ────────────►│        │            Keycloak, SSO groups→roles)│
 OpenAI-compat API ─────►│        ├─► Workspace/RBAC service              │
 Chat bots ─────────────►│        ├─► Model gateway ──► providers        │
                         │        │        ▲              (BYO keys /    │
                         │        │        │ anonymised    Ollama/vLLM)  │
                         │  Pipeline per request (fail-closed):       │
                         │   1 Detect PII ─ 2 Mask ─ 3 Probe-check ─► │
                         │   4 Route/Block ─ 5 Model call ─            │
                         │   6 Output screen (opt) ─ 7 Restore ─ 8 Audit│
                         │        │                                     │
                         │  Knowledge/RAG svc   Agent runner (cron/    │
                         │  (ingest→pgvector)   webhook/event,         │
                         │                      approvals)             │
                         │  Meeting svc         Connector svc (MCP/    │
                         │  (Whisper local)     OpenAPI/native)        │
                         └────────┬───────────────┬────────────────────┘
                       Postgres+pgvector   Redis   S3-compatible   Vault* (*OpenBao later; env/secrets mgmt v1)
```

Rules that shape everything:
- **One egress path** to model providers through the gateway (kill switch, SSRF guard) — like their design, our code.
- **Detection before egress, restore after ingress** — placeholders never reach a provider; real values never logged by providers.
- **Fail-closed default**: detection/probe failure ⇒ stop, audit, tell the user. Fail-open only as an explicit admin setting, visibly flagged.
- **Audit everything** (590-action parity is *not* a v1 goal; a complete, exportable log of auth, masking, blocks, routes, approvals, agent runs, admin changes *is*).
- **Permissions trim retrieval**: RAG/connectors must respect source permissions; agent tools see only what the acting user may allow.

## 2. Phases

### Phase 0 — Foundations & REA setup (this folder)
- [x] GOAL.md, research 01/02, PLAN, MASTER_PROMPTS written.
- [x] REA clone complete in `references/rea/`; read its get-started docs. (`references/clone-rea.log` ends `EXIT:0`, HEAD `0e8c5d3`.)
- [x] `npx rea-agents setup` for the chosen agent (Claude Code / Codex / Cursor…), from a trusted folder outside the target; verify MCP tools respond.
  - Note: REA `7.1.0` needs Node `>=24.22.1` (system has `24.18.0`). Portable Node `24.24.0` + npm cache are in `%USERPROFILE%\.rea-tools\` (not on PATH).
  - 2026-12-16: applied `setup --client freebuff --yes` from `/tmp/rea-trusted-p0`. Created `~\.agents\mcp.json` (REA MCP server; new file, no backup needed), installed skill to `~\.agents\skills\reverse-engineer-anything` (63 tool refs, 285 tools). `rea doctor --client freebuff --json`: `healthy: true`, registration aligned, skill aligned. Direct MCP stdio probe: initialize OK (`rea 7.1.0`), 285 tools listed. FreeBuff must be restarted to load the server.
  - Note: the MCP command points into `%USERPROFILE%\.rea-tools\npm-cache\_npx\af752b90495482d7\...`. Do not delete that folder while the registration is in use; if npm changes it, run setup again.
  - Missing providers (not needed for public website study): Ghidra (not set), IDA (not configured), JADX (not set), Kuna (Linux/macOS/WSL2 only), Hopper (macOS/Linux only).
- [x] Decide name, licence, GitHub org (record here; create repo only when ready). Name: OpenNodeShift, licence: AGPL-3.0, repo: https://github.com/rdxrahul12/OpenNodeShift.
- [x] Licence inventory template (`docs/THIRD_PARTY.md` in the future repo).
- **Gate:** name+licence decided, REA works, prompts P0 reviewed.

### Phase 1 — SPECs (observe → spec, no product code yet)
One SPEC per area in `research/specs/`, each with evidence + REA tag + unknowns:
`anonymization.md`, `guardrails-probes.md`, `model-gateway.md`, `admin-rbac-audit.md`,
`chat-knowledge.md`, `connectors.md`, `agents.md`, `meetings.md`, `deployment.md`, `api.md`.
Method: prompts P1–P9 in MASTER_PROMPTS. Public sources only.
- [x] `research/specs/anonymization.md` (P1, 2026-12-16): behaviour facts (AI-RE + REA bundle on the public page) + our design + 27 test cases. Note: public Emirates ID sample fails standard Luhn; spec masks it by format + context.
- [x] `research/specs/guardrails-probes.md` (P2, 2026-12-16): behaviour facts (AI-RE + REA bundle/page on `/uae/security` and `/uae/platform` Security area) + our design (probe schema, 5-way decision, approvals, SSO/access, analytics, audit events) + 24 test cases.
- [x] `research/specs/model-gateway.md` and `research/specs/chat-knowledge.md` (P3, 2026-12-16): behaviour facts (AI-RE + REA bundle/page on `/uae/chat`, `/uae/platform`, `/uae`, `/`, `llms-full.txt`; model-count variance 140+/169/240+ recorded with dates) + our design (provider adapter interface, registry-as-config, per-workspace allowlist, key storage rules, streaming, usage metering, 18 tests; chat data model, Auto mode plan, search/citations/Deep Research, memory, global + semantic search, KB/projects, file generation, 24 tests).
- [x] `research/specs/admin-rbac-audit.md` (P4, 2026-12-16): behaviour facts (AI-RE + REA bundle/page on `/uae/admin`, `/uae/platform` Admin area, `llms-full.txt`) + our design (workspaces/members, 18-key permission model with 6 built-in roles, usage/spike/budget rules, audit event schema and action catalogue, SIEM formats and delivery, white-label, retention, 22 tests).
- [x] `research/specs/connectors.md` (P5, 2026-12-16): behaviour facts (AI-RE + REA bundle/page on `/uae/connectors`, `/uae/platform` Connectors area, `llms-full.txt`) + our design (connector interface and data model, effective approval level, execution pipeline, MCP client rules, OpenAPI-to-tools rules, first 5 native connectors with licence/effort reasons, secret handling, permission-respecting access, audit events, 19 tests).
- [x] `research/specs/agents.md` (P6, 2026-12-16): behaviour facts (AI-RE + REA bundle/page on `/uae/agents`, platform Agents & automation area, `llms-full.txt`) + our design (agent versioning, trigger registry, run state machine with interrupted/resume rules, workflow steps and approval queue, output-check contract, sub-agent limits, unattended safety, limits and idempotency, API surface, audit events, failure modes, 21 tests).
- [x] `research/specs/meetings.md` (P7, 2026-12-16): behaviour facts (AI-RE + REA on `/uae/meetings`, `/uae/platform` Meetings area, `llms-full.txt`) + our design (upload-first local Whisper pipeline, optional diarisation, storage/RBAC/retention, search, jump-to-moment contract, summary + action-item contracts, ingestion modes by phase, audit, 14 tests). Note: P7 prompt's `llms-full` claims (Teams Graph/Zoom webhooks/drop-zone/risk signals/trend dashboards) were not found on 2026-12-16; recorded as unknown.
- [x] `research/specs/deployment.md` (P8, 2026-12-16): behaviour facts (AI-RE + REA on `/uae/deploy`, `llms-full.txt`) + our design (Compose one-server v1, service list and networks, air-gapped bundle with no-telemetry rule, egress kill switch, TLS/hardening/SBOM, upgrades and rollback, backup/restore, Helm v2, system API, audit events, 12 tests).
- [x] `research/specs/api.md` (P9, 2026-12-16): behaviour facts (AI-RE from platform/chat pages + `llms-full.txt`; `/uae/api` is 404) + our design (OpenAI-compatible `/v1` surface, platform `/api/v1` surface, scopes, errors, rate limits, idempotency, webhook signing, bots, curl examples, 12 tests).
- [ ] Phase 1 gate check + start Phase 2 MVP (P10).
- **Gate:** anonymisation + gateway + guardrails SPECs complete with testable examples.

### Phase 2 — MVP (the firewall + gateway)
Scope: Docker Compose one-server install; web chat; anonymisation (rules+checksums+NER, EN/AR, lab page);
model gateway (OpenAI/Anthropic/Google/Ollama adapters, BYO keys, per-workspace allowlist);
probes (block/reroute); workspaces/roles/Keycloak SSO; audit log + usage/cost + budgets;
OpenAI-compatible API. Tests from SPEC examples (Emirates ID, IBAN, Arabic names, fail-closed).
- [x] P10 MVP core (2026-12-16): detect service (`services/detect`: rules + checksums + heuristic names, EN/AR samples, in-memory placeholder map, restore, fail-closed, lab endpoint); gateway (`services/gateway`: `/v1/models`, `/v1/chat/completions`, auth, echo + OpenAI-compatible provider, masking in front, restore behind); JSONL audit row per request (counts + hashes only); 33 SPEC-derived tests pass; compose files + `install.sh` + quickstart; `README.ar.md`.
- [x] Docker build check on clean host + image digest pinning (base image python:3.12-slim@sha256:5b5fe805...).
- [x] Postgres persistence (maps, audit, usage) — optional via ONDS_DATABASE_URL; compose includes postgres.
- [x] Detection maps encrypted at rest with AES-256-GCM; key from `ONDS_DETECTION_MAP_KEY` (base64, 32 bytes). Compose and `.env.example` updated.
- [x] Web chat UI (EN/AR) served by the gateway at `/`.
- [x] Admin roles, access matrix, audit query and JSON/CSV export behind `ONDS_ADMIN_KEYS`.
- [x] `/v1/responses` (non-streaming + SSE) and streaming on `/v1/chat/completions`; stored responses GET/DELETE.
- [x] Local English NER model (spaCy `en_core_web_sm`, env `ONDS_NER_MODEL`, heuristic fallback); rules unchanged.
- [x] Anthropic and Google adapters; per-key rate limits (`ONDS_RATE_LIMIT_RPM`); usage summary; token budgets (admin CRUD + gateway enforcement).
- [x] React studio workspace (`apps/studio`) with the UI stack from `AGENTS.md` (not yet served by the gateway).
- [ ] Still open for later: SSO/login, SIEM export, cost pricing and alert thresholds, alert-only budget thresholds, budget persistence across restarts, demo GIF.
- [x] Live verification (2026-12-17): full 84-test suite against Postgres 16 (including encrypted map row / no plain PII), `docker compose up -d --build` healthy on all four services, fail-closed check when detect is stopped (503 detection_unavailable), restart recovers.
- Reports: `docs/AUDIT_SWEEP.md` (P11), `docs/LICENCE_BRANDING_GUARD.md` (P12).
- **Acceptance:** fresh machine → `compose up` → chat with a cloud model sees only placeholders
  (prove with a local echo/fake provider); kill detection ⇒ request stops; audit shows every step.
  Status: echo provider path and fail-closed path tested in Python; Docker run and cloud provider path not tested yet.

### Phase 3 — Knowledge, connectors, agents
RAG (ingest PDF/DOCX/XLSX/TXT/HTML, citations, permission trimming); projects;
generic MCP + OpenAPI connectors + first natives (Google Drive/Gmail or M365 mail, Slack,
GitHub, Jira — pick by licence/effort); approval levels per action; agent runner
(schedule/webhook/event/manual, approval steps, run history, output checks).
- [x] Knowledge base (RAG) MVP (2026-12-17): `services/gateway/onds_gateway/knowledge.py`. Ingest TXT/MD/CSV/HTML/DOCX/PPTX/XLSX (PDF best-effort), chunking, local hashed embeddings, hybrid retrieval, citations, KB and document allow lists trimmed before scoring, guardrail screen at `knowledge_base`, masked chunks in the chat prompt, citation marker check. Admin API + `/query` endpoint; chat `knowledge_base_ids` returns `citations`. In memory.
- [x] Generic connectors MVP (2026-12-17): `services/gateway/onds_gateway/connectors.py`. MCP over Streamable HTTP (JSON-RPC initialize, tools/list, tools/call; server-initiated requests refused), OpenAPI 3.x JSON import (preview + confirm, exclusions, re-import), effective allow/ask/block levels with organisation minimum, approvals API with argument binding and expiry, tool list trimming, encrypted in-memory secret store, egress host allowlist and private-IP block, audit events with hashes only. In memory.
- [x] Phase 3 completion (2026-12-17): OpenAPI YAML input (`yamlmini.py` subset parser); native connectors GitHub, Slack, Jira, Notion, Nextcloud (`native.py`, clean-room manifests, overrideable `base_url`); stdio MCP transport with command allowlist (`ONDS_MCP_STDIO_ALLOWLIST`) and subprocess JSON-RPC; OAuth authorization code + PKCE S256 with hashed state TTL, token exchange and refresh; optional JSON snapshot persistence in `onds_state` via SQLite (`ONDS_STATE_PATH`) or Postgres (`ONDS_DATABASE_URL`), memory only otherwise; projects with instructions, default model, KB scope and membership; agent runner (`agents.py`) with versioned definitions, manual/chat/schedule (cron + IANA time zone, 15-minute misfire)/webhook (HMAC, replay window, body limit, schema, idempotency)/event (allowlist, loop block) triggers, connector tool calls through the approval pipeline, approval listener updates run state, output-check contract with strict JSON verdict, auto-pause after 3 consecutive failures, run history and stats; optional OpenAI-compatible embeddings adapter with local hash fallback.
- [x] Phase 3 completion (2026-12-18): run queue with leases (`process_queue`, `ONDS_AGENTS_WORKER=1`), transient retries and masked checkpoints with `POST /api/v1/runs/{id}/resume` (fail closed `side_effect_state_unknown`); sub-agent calls through the `run_subagent` tool with depth/fanout/chain limits and refusal codes; chat `/run` slash commands; workflow step execution (`agent_task`, `ask_approval`, `tool`, `emit` with next pointers); vector table `onds_vectors` in SQLite/Postgres kept outside the JSON snapshot. 9 new tests in `tests/test_phase3_complete.py`; full suite 127 tests (120 local, 7 Postgres tests skip without a DB).
- **Acceptance:** agent drafts but cannot send without approval; connector write blocked by policy is audited. Checked in tests (`test_agent_tool_approval_resumes_or_denies_run`, `test_workflow_agent_task_approval_tool_and_emit`, connector policy tests); not yet viewed in the browser UI.

### Phase 4 — Meetings, clients, hardening
Transcription (local Whisper, upload-first; then calendar/bot/extension), summaries/action items;
chat bots (Telegram/Slack/Teams via API); PWA; Helm chart; air-gapped install (offline images,
no telemetry, signed config); SBOM generation; security review pass.
- [x] Meetings first slice (2026-12-18): `services/gateway/onds_gateway/meetings.py`. Upload-first API (`POST /api/v1/meetings` JSON base64 and `POST /api/v1/meetings/upload` multipart), magic-byte media check (WAV/MP3/M4A/MP4/OGG/WebM/MOV), size limit, sha256 duplicate check with `force`, recording stored under random key in `ONDS_MEETINGS_STORAGE_DIR`, optional OpenAI-compatible Whisper adapter (`ONDS_WHISPER_URL`) with 2 retries, segment masking via detection and guardrail screen at stage `file` (withheld lines excluded from model input), summary and JSON action items with masked prompts and restored output, detection-down fails summary/actions closed while keeping the local transcript, transcript endpoint with start/end ms and speaker labels (diarisation off: one `SPEAKER_1`), local masked search with date/language/project/participant/action filters and Arabic-normalised matching, visibility private/workspace/project, speaker rename, summary edit, action-item status, soft delete, signed 60 s recording links, retention purge with admin legal hold, audit rows with ids/counts/hashes only, snapshot persistence (`meetings` key). `meeting.processed` event emitted. 11 tests in `tests/test_meetings.py`. Simple meetings page added at `/meetings` (`apps/web/meetings.html`, `apps/web/meetings.js`): upload, list, transcript, summary edit, speaker rename, visibility change with project choice when a project is available, action-item done/reopen, masked search with jump to segment, same zinc style and saved API key as the chat page; served by the gateway at `/meetings`, `/meetings.html`, `/meetings.js`. `PATCH /api/v1/meetings/{id}` also accepts `project_id`. Those items (drop-zone/ingest tokens, diarisation, semantic search, background job queue, due-date parsing, calendar export) were built later in the Phase 4 progress (partial) entry below. Remaining gaps for the phase: automatic calendar/Teams/Zoom capture, neural diarisation, a meeting vector index, transcript text editing in the page, a browser extension, native apps.
- [x] Phase 4 progress (partial — not fully complete) (2026-12-18): ingest tokens for drop-zone/API uploads (hash stored, shown once, revoke; `POST /api/v1/meetings/ingest`, `GET/POST /api/v1/meetings/ingest-tokens`, `DELETE /api/v1/meetings/ingest-tokens/{id}`); background job queue (`enqueue`, `POST /api/v1/meetings/queue/run`, `ONDS_MEETINGS_WORKER`); gap-based speaker split (`diarise`, `ONDS_MEETINGS_DIARISE`); due-date parsing to `due_at`; calendar `.ics` export (`GET /api/v1/meetings/{id}/calendar.ics`); local hashed semantic and hybrid search (`mode=semantic|hybrid`); chat bot webhooks (`services/gateway/onds_gateway/bots.py`, `/api/v1/bots/telegram/<secret>`, `/api/v1/bots/slack`, `/api/v1/bots/teams`) with secret/signature checks, allow lists and fail-closed detection; PWA files (`manifest.webmanifest`, `sw.js`, `icon.svg`); meetings page drop zone, ingest token, speaker-split/queue options, search mode and calendar export; Helm chart (`deploy/helm/opennodeshift`); air-gap bundle script (`deploy/airgap/build_bundle.sh`); SBOM generator (`scripts/sbom.py`, `deploy/sbom/onds-sbom.json`); security review (`docs/SECURITY_REVIEW.md`). 9 new tests in `tests/test_phase4_complete.py`; full suite 148 tests (141 local pass, 7 Postgres skip). Not built: automatic calendar/Teams/Zoom capture, neural diarisation, a meeting vector index beyond stored segment embeddings, browser extension, native apps. Built in this pass: transcript segment text editing (API + page) and stored segment embeddings used by semantic search. The meetings page was not viewed in a browser after the drop-zone/token additions; the Helm chart was not installed on a cluster.
- **Acceptance:** air-gapped compose runs with local model only; SBOM published with release. Partial: Compose stack verified healthy with rebuilt gateway; Helm chart, air-gap image archive and live offline run not verified yet.

### Phase 5 — Later / optional
Vibe-coding agent (sandboxed PRs), native desktop/mobile, more native connectors,
Manus import, multi-tenancy SaaS mode, semantic chat search, Deep Research, file/deck generation quality pass.

## 3. Repo layout (when the GitHub repo is created)

```
/apps/web            Next.js web app (EN/AR RTL)
/services/gateway    model gateway + OpenAI-compat API
/services/detect     PII detection (rules + NER), anonymization lab API
/services/policy     probes/guardrails, approvals
/services/admin      workspaces, roles, usage, audit export
/services/knowledge  RAG ingest + retrieval
/services/agents     triggers, runner, approvals
/services/connectors MCP/OpenAPI/native connectors
/services/meetings   transcription + summaries
/deploy              docker-compose.yml, helm/, air-gapped bundle, SBOM scripts
/docs                SPECs (from research/specs), admin + integration guides (EN/AR)
/examples            curl/SDK examples for /v1/chat/completions, MCP config
/tests               SPEC-derived behavioural tests (per feature)
```

## 4. Risks & mitigations

| Risk | Mitigation |
|---|---|
| Legal: copying vs clean-room | SPEC-from-public-behaviour only; separate spec/impl passes; no assets/copy/code from NodeShift; licence inventory; legal review before public launch |
| PII leaks via missed entities | Fail-closed; checksums for IDs/IBAN/cards; NER + rules union; lab; tests with GCC IDs (Emirates ID, IBAN, TRN, QID…), Arabic-Indic digits |
| Arabic NER quality | Multilingual model + custom entity lists; human-labelled test set (EN/AR) before claiming coverage |
| Guard-model cost/latency air-gapped | Probes work with small local models/embeddings; deterministic layer always on; measure, publish numbers honestly |
| Scope explosion (3,380 connectors, 240 models) | Generic MCP/OpenAPI + provider-adapter pattern; catalogue = config |
| Naming/trademark clash | Phase 0 name check (trademark, domain, GitHub) before repo creation |

## 5. Definition of done (per feature)
SPEC with evidence → clean-room code → SPEC tests pass → audit events emitted →
EN+AR strings reviewed → docs/example added → licence inventory updated.
