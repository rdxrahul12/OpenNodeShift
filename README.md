<div align="center">

# OpenNodeShift

**A free, open-source, self-hosted alternative to NodeShift — a private AI platform for regulated teams.**

Mask personal data before any AI model sees it. Enforce your AI policy on every prompt.
Audit everything. Run it anywhere. Integrate it with an OpenAI-compatible API.

English · [Docs](docs/PLAN.md) · [Goal](GOAL.md)

![License](https://img.shields.io/github/license/rdxrahul12/OpenNodeShift)
![Stars](https://img.shields.io/github/stars/rdxrahul12/OpenNodeShift?style=flat)
[![Build](https://img.shields.io/badge/build-coming%20with%20MVP-lightgrey)](#roadmap)

</div>

> **Status: v0.1.0 MVP core plus Phase 3 MVP.** The detection service
> (rules + local English NER), the OpenAI-compatible gateway, guardrails probes, a
> minimal English web chat page, the admin API and the audit log are in this repo.
> Phase 3 adds: knowledge base (RAG) with citations and permission filtering;
> MCP (HTTP + allowlisted stdio) and OpenAPI (JSON + YAML) connectors with human
> approvals; native connectors (GitHub, Slack, Jira, Notion, Nextcloud); OAuth
> (authorization code + PKCE); projects; optional JSON snapshot persistence
> (SQLite or Postgres); a separate vector table for chunk vectors; and an agent
> runner with manual, chat, schedule, webhook and event triggers, approvals,
> output checks, workflow steps, sub-agents, chat `/run` commands, run leases,
> retries and checkpoint resume. Phase 4 adds an upload-first meetings MVP (API
> plus a simple meetings page at `/meetings`), ingest tokens, a background job
> queue, gap-based speaker split, due-date parsing, calendar `.ics` export,
> local hashed semantic search, Telegram/Slack/Teams chat bot webhooks, PWA
> files, a Helm chart, an air-gap bundle script, an SBOM and a security review
> checklist. The suite has 148 tests (7 Postgres tests skip without a database;
> 141 run locally and pass; all 127 Phase 2/3 tests passed against a live
> Postgres 16 database on 2026-12-18; the meetings and Phase 4 tests have not
> been run against Postgres). Everything
> else marked **Planned** below is not built yet — we never show a demo or a command
> that does not work today. The Docker Compose stack and live Postgres tests
> (including encrypted map rows) were verified on 2026-12-17, and the Python start
> commands in Quickstart are tested.

<!-- DEMO: replace this block with a real 20-40s GIF/video of the MVP the moment it runs.
     Rule: never fake a screenshot. See docs/GROWTH_PLAYBOOK.md Rule 1. -->

```
┌──────────────────────────────────────────────────────────────────┐
│  YOU TYPE      Email Sarah Malik at Acme Holdings about IBAN…    │
│  MODEL SEES    Email <PERSON_1> at <ORGANIZATION_1> about <IBAN_1>… │
│  YOU READ      Email Sarah Malik at Acme Holdings about IBAN…    │
│            Detect → Mask → Answer → Restore   (fail-closed)      │
└──────────────────────────────────────────────────────────────────┘
```

## Why OpenNodeShift?

Regulated teams (banks, finance, government, defence, health, legal) must not send
personal or confidential data to public AI models. NodeShift solves this as a closed
commercial product. OpenNodeShift gives the same protection as software **anyone can
run, audit, and integrate** — on their own server, in their own country, with no licence fee.

| | Closed AI platforms | OpenNodeShift (this repo) |
|---|---|---|
| Source code you can audit | No | **Yes** |
| Self-host on your server / air-gapped | Paid licence | **Yes, free** |
| Data masking before the model | Yes | **Yes (core, v1)** |
| Policy guardrails on every prompt | Yes | **Yes (core, v1)** |
| Bring your own model / API key | Yes | **Yes** |
| OpenAI-compatible API + MCP | Partial | **Yes (core, v1)** |
| English first-class | Yes | **Yes (core, v1)** |

## Features

Status is honest. **Planned** means designed in [`GOAL.md`](GOAL.md), not built yet.

| Feature | Status |
|---|---|
| PII anonymization — detect, mask to `<PERSON_1>`, restore in reply, fail-closed | **MVP core**: rules for IDs/IBAN/cards/phones/emails/TRN/keys/IP, local English NER (spaCy `en_core_web_sm`) plus heuristic names, per-chat map, Postgres map encryption |
| Security guardrails — plain-language policy probes, block or reroute | Shipped (MVP core) |
| Multi-model gateway — `/v1/chat/completions`, `/v1/responses` + `/v1/models`; echo, OpenAI-compatible, Anthropic and Google adapters | **MVP core, partial**: streaming (SSE), stored responses, per-key rate limits, token budgets; no Auto mode model choice or USD pricing yet |
| Admin — workspaces, roles, SSO, usage/cost, budgets, audit log to SIEM | **MVP core, partial**: roles, access matrix, audit query and JSON/CSV export, usage summary, token budgets with admin keys; no login/SSO, cost pricing, alert thresholds or SIEM export yet |
| OpenAI-compatible API (`/v1/chat/completions`, `/v1/responses`) | **MVP core**: chat completions, responses, streaming, stored responses, models list; platform `/api/v1` partial (audit, roles, access matrix, usage, budgets, knowledge bases, connectors, approvals) |
| Knowledge base (RAG) with citations | **Phase 3 MVP**: ingest TXT/MD/CSV/HTML/DOCX/PPTX/XLSX (PDF best-effort), chunking, hash embeddings plus optional OpenAI-compatible embedding endpoint (`ONDS_EMBEDDING_URL`), hybrid retrieval, citations `[n]`, permission trim before scoring, guardrail screen, masked chunks in the prompt, marker check. Projects add instructions, default model and a KB scope. Optional vector table (`ONDS_VECTOR_STORE`, SQLite or Postgres `onds_vectors`) keeps vectors outside the JSON snapshot |
| Connectors (MCP servers, OpenAPI import, native tools) + approval before writes | **Phase 3 MVP**: MCP over Streamable HTTP and allowlisted stdio (`ONDS_MCP_STDIO_ALLOWLIST`), OpenAPI 3.x JSON and YAML import (preview + confirm), native GitHub / Slack / Jira / Notion / Nextcloud manifests, OAuth authorization code + PKCE with token refresh, allow/ask/block levels, approvals API, encrypted secret store, egress allowlist, audit events |
| Optional Phase 3 persistence | JSON snapshots in `onds_state` via SQLite (`ONDS_STATE_PATH`) or Postgres (`ONDS_DATABASE_URL`); memory only when neither is set. Set `ONDS_SECRET_KEY` so connector secrets stay decryptable after restart |
| Tests from SPEC examples | **MVP core + Phase 3 MVP + Phase 4**: 146 tests (`python -m unittest discover -s tests`); 139 pass locally and 7 Postgres tests skip without a database; all 127 Phase 2/3 tests passed against live Postgres 16 on 2026-12-18; the meetings, Phase 4 partial and secret-key tests were run locally only |
| Agents on schedule / webhook / event, with human approvals | **Phase 3 MVP**: agent versions, manual/chat/schedule/webhook/event triggers, cron with time zone and 15-minute misfire policy, HMAC webhook with replay window and idempotency, event allowlists and loop block, run history, connector tool calls through approvals, output check, auto-pause after 3 failures, workflow steps (`agent_task`, `ask_approval`, `tool`, `emit`), sub-agent calls with depth/fanout limits, chat `/run` command, run leases, transient retries and resume from checkpoint (`POST /api/v1/runs/{id}/resume`) |
| Meeting assistant — record, transcribe, summarise, action items | **Phase 4 MVP**: upload first (`POST /api/v1/meetings` JSON or `POST /api/v1/meetings/upload` multipart), ingest tokens for drop-zone/API uploads without an API key (`POST /api/v1/meetings/ingest`, hashed tokens, revoke), background queue (`enqueue`, `POST /api/v1/meetings/queue/run`, `ONDS_MEETINGS_WORKER`), content check by magic bytes, local recording storage under random keys, transcription through your own OpenAI-compatible Whisper endpoint (`ONDS_WHISPER_URL`; retries 2 times, fail closed), simple gap-based speaker split (`diarise`), segment masking and guardrail screen, summary and JSON action items with masked prompts and restored output, due-date parsing to `due_at`, calendar `.ics` export (`GET /api/v1/meetings/{id}/calendar.ics`), local masked search (keyword, semantic and hybrid with local hashed embeddings), visibility (private/workspace/project), speaker rename, summary edit, action-item status, soft delete, signed short-lived recording URLs, retention purge with admin legal hold, audit rows without raw text, snapshot persistence. Simple meetings page at `/meetings` (upload, drop zone, ingest token, background queue and speaker-split options, list, transcript, summary edit, speaker rename, visibility with project choice, action-item done/reopen, keyword/semantic/hybrid search with jump to segment, calendar export). Transcript segment text is editable in the page (PATCH /api/v1/meetings/{id}/segments/{seg}); segment embeddings are stored and reused for semantic search; a separate meeting vector index (onds_meeting_vectors) stores segment vectors; a pluggable neural diarisation endpoint is supported; recordings can be encrypted at rest; an outbound meeting.processed webhook is supported; remote recordings can be captured via POST /api/v1/meetings/capture. Still planned: full OAuth-based automatic calendar/Teams/Zoom capture, browser extension, native apps, live transcription |
| Deployment — Docker one-server, Kubernetes/Helm, air-gapped, hybrid | **Phase 4 MVP**: Docker Compose stack, Helm chart (`deploy/helm/opennodeshift`), air-gap bundle script (`deploy/airgap/build_bundle.sh`), CycloneDX SBOM (`scripts/sbom.py`, `deploy/sbom/onds-sbom.json`) and a security review checklist (`docs/SECURITY_REVIEW.md`). The chart was not installed on a live cluster yet; the air-gap bundle was not built into an image archive yet |
| Web app | **MVP core, minimal**: English chat page at `http://127.0.0.1:8080/` and a meetings page at `http://127.0.0.1:8080/meetings`; installable PWA files (`/manifest.webmanifest`, `/sw.js`, `/icon.svg`). No admin screens yet |
| Desktop / mobile apps, chat bots, browser extension | **Chat bots MVP**: Telegram, Slack and Teams webhook endpoints (`/api/v1/bots/...`) with signature/secret checks, allow lists, masking and fail-closed detection. Native desktop/mobile apps and a browser extension are planned (later) |
| Audit log — one row per request, counts and hashes only, no raw PII | **MVP core** (JSON lines file) |

Full feature map of the reference product (67 features, public sources):
[`research/01-nodeshift-uae.md`](research/01-nodeshift-uae.md).

## Architecture

```
Clients ──► API Gateway ──► Detect PII ─► Mask ─► Probe-check ─► Model gateway ─► Providers
  web/API        │              │            │           │              ▲            (BYO keys /
                 │              └────────────┴───────────┘        anonymised      Ollama / vLLM)
                 ├── Workspaces / RBAC / SSO (Keycloak)
                 ├── Knowledge (RAG) · Agents · Connectors · Meetings
                 └── Audit log (every mask, block, route, approval) ──► SIEM export
```

One egress path to model providers. Detection before egress, restore after ingress.
If detection cannot run, the request **stops** — it is not sent raw. Details:
[`docs/PLAN.md`](docs/PLAN.md).

## Quickstart (MVP core)

What runs today: anonymisation (detect → mask → restore) in front of an
OpenAI-compatible `/v1/chat/completions` endpoint, plus one audit row per request.
No external AI key is needed to try it: the default provider is a local `echo`
provider that returns the masked text so you can see what a model would get.

### Option A — Docker Compose

```bash
cd deploy/compose
cp .env.example .env        # put your own random key in ONDS_API_KEYS
./install.sh                # or: docker compose up -d --build
curl -s http://127.0.0.1:8080/healthz
```

### Option B — plain Python (3.12, no third-party packages)

```bash
# terminal 1: detection service (internal only)
ONDS_DETECT_PORT=8010 python services/detect/app.py

# terminal 2: gateway
ONDS_API_KEYS=onds_sk_dev_change_me ONDS_DETECT_URL=http://127.0.0.1:8010 \
  ONDS_GATEWAY_PORT=8080 python services/gateway/app.py
```

Try it:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about Emirates ID 784-1988-1234567-1."}]}'
```

- The provider receives placeholders: `<PERSON_1>`, `<EMAIL_ADDRESS_1>`,
  `<ORGANIZATION_1>`, `<EMIRATES_ID_1>`.
- You get the real values restored in the reply.
- `audit.jsonl` gets counts by type only — no raw values, no request text.
- If the detection service is down, the gateway returns `503 detection_unavailable`
  and never calls the provider (fail closed).

Open the chat page in a browser: <http://127.0.0.1:8080/>. Click **Settings**,
paste your API key (`ONDS_API_KEYS`), pick a model and send a message.

The meetings page is at <http://127.0.0.1:8080/meetings> (or use the
**Meetings** link in the top bar). It uses the same saved API key. You can
upload an audio or video file, see the meeting list, read the summary, action
items and transcript, mark action items done or open, and search masked
transcript text. Transcript and summary editing stay API-only for now.

Streaming and the Responses API work the same way:

```bash
curl -sN http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","stream":true,"messages":[{"role":"user","content":"Email Sarah Malik"}]}'

curl -s http://127.0.0.1:8080/v1/responses \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","input":"Email Sarah Malik at Acme Holdings."}'
```

Optional admin API: set `ONDS_ADMIN_KEYS` to a separate key, then:

```bash
curl -s http://127.0.0.1:8080/api/v1/roles -H "Authorization: Bearer onds_admin_dev_change_me"
curl -s "http://127.0.0.1:8080/api/v1/audit?limit=10" -H "Authorization: Bearer onds_admin_dev_change_me"
curl -s -X POST http://127.0.0.1:8080/api/v1/audit/exports \
  -H "Authorization: Bearer onds_admin_dev_change_me" -H "Content-Type: application/json" \
  -d '{"format":"csv"}'
```

Optional providers: set `ONDS_UPSTREAM_URL`, `ONDS_UPSTREAM_KEY` and
`ONDS_UPSTREAM_MODEL` to proxy masked messages to an OpenAI-compatible endpoint.
Set `ONDS_PROVIDER=anthropic` or `ONDS_PROVIDER=google` for those APIs (the same
`ONDS_UPSTREAM_KEY` or `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` is used). Leave all
empty to use the built-in `echo` provider.

Optional limits and admin: `ONDS_RATE_LIMIT_RPM` (requests per minute per key,
`0` = off) and `ONDS_ADMIN_KEYS` (comma-separated admin keys).

### Knowledge base, connectors, projects and agents (Phase 3)

State lives in the gateway process. To keep it across restarts, set
`ONDS_STATE_PATH` (SQLite file) or `ONDS_DATABASE_URL` / `ONDS_POSTGRES_URL`
(Postgres table `onds_state`); with neither set, state is memory only. Set
`ONDS_SECRET_KEY` (base64, 32 bytes) to encrypt connector secrets with a key you
control; without it the gateway makes an ephemeral key, and stored secrets may
not decrypt after a restart. `ONDS_ALLOW_LOCAL_CONNECTORS=1` allows
`http://127.0.0.1` for local tests only; keep it off in production.

Other Phase 3 settings: `ONDS_MCP_STDIO_ALLOWLIST` (comma-separated command names
allowed for stdio MCP; empty means stdio is off), `ONDS_AGENTS_SCHEDULER=1`
(starts the in-process cron ticker every 30 s), `ONDS_AGENTS_WORKER=1` (starts
the queue worker loop), `ONDS_VECTOR_STORE` (`json` keeps vectors in the
snapshot; `sqlite` uses an `onds_vectors` table with `ONDS_STATE_PATH`;
Postgres uses `onds_vectors` automatically when `ONDS_DATABASE_URL` is set),
`ONDS_EMBEDDING_URL` / `ONDS_EMBEDDING_MODEL` / `ONDS_EMBEDDING_KEY` (optional
OpenAI-compatible embeddings; falls back to local hash vectors).

Meetings (Phase 4 first slice): `ONDS_WHISPER_URL` points at your own
OpenAI-compatible `/v1/audio/transcriptions` endpoint (optional
`ONDS_WHISPER_MODEL`, `ONDS_WHISPER_KEY`); if it is empty, uploads are stored
and the transcription job fails closed with `asr_not_configured`. Recordings
are stored under random keys in `ONDS_MEETINGS_STORAGE_DIR` (Compose uses
`/data/meetings` on the `audit_data` volume). Other settings:
`ONDS_MEETINGS_MODEL` (model alias for summaries and action items, default
`auto`), `ONDS_MEETINGS_MAX_BYTES` (default 2 GiB; buffered in memory, so set
what your gateway can hold), `ONDS_MEETINGS_RETENTION_DAYS` (1-365, default 90),
`ONDS_MEETINGS_WORKER=1` (process queued uploads in a background thread) and
`ONDS_MEETINGS_DIARISE=1` (default gap-based speaker split for new uploads).

Chat bots: `/api/v1/bots/telegram/<secret>`, `/api/v1/bots/slack` and
`/api/v1/bots/teams`. Settings: `ONDS_BOTS_MODEL`, `ONDS_BOTS_TELEGRAM_SECRET`,
`ONDS_BOTS_TELEGRAM_BOT_TOKEN`, `ONDS_BOTS_TELEGRAM_ALLOWED_USERS`,
`ONDS_BOTS_SLACK_SIGNING_SECRET`, `ONDS_BOTS_SLACK_BOT_TOKEN`,
`ONDS_BOTS_SLACK_ALLOWED_USERS`, `ONDS_BOTS_TEAMS_SECRET`,
`ONDS_BOTS_TEAMS_REPLY_URL`, `ONDS_BOTS_TEAMS_ALLOWED_USERS`. An empty secret or
allow list turns the bot or the user off (fail closed).

```bash
# Create a knowledge base and add a text document (admin key)
curl -s http://127.0.0.1:8080/api/v1/knowledge-bases \
  -H "Authorization: Bearer onds_admin_dev_change_me" -H "Content-Type: application/json" \
  -d '{"name":"Policies"}'

curl -s http://127.0.0.1:8080/api/v1/knowledge-bases/<kb_id>/documents \
  -H "Authorization: Bearer onds_admin_dev_change_me" -H "Content-Type: application/json" \
  -d '{"filename":"travel.txt","text":"Travel policy: economy class for flights under six hours."}'

# Chat with citations for that knowledge base (chat key)
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer onds_sk_dev_change_me" -H "Content-Type: application/json" \
  -d '{"model":"auto","knowledge_base_ids":["<kb_id>"],"messages":[{"role":"user","content":"What is the travel policy?"}]}'
```

The reply has a `citations` list with file name and page. Only documents the
calling key may read are scored. Each chunk is screened by guardrails, masked
through the detection service, and wrapped as untrusted text before the model
sees it. A `[n]` marker with no matching source in the turn is removed.

Connector API (admin key): `POST /api/v1/mcp-servers` (adds an MCP server and
lists its tools as pending review), `POST /api/v1/mcp-servers/{id}/tools/confirm`,
`POST /api/v1/connectors/openapi/preview`, `POST /api/v1/connectors/openapi/confirm`,
`GET /api/v1/connectors/{id}/actions`, `PUT /api/v1/connectors/{id}/actions/{action}`,
`POST /api/v1/connectors/{id}/actions/{action}/call`. A `call` returns `200` when
it runs, or `202` with a pending approval. Decide with
`POST /api/v1/approvals/{id}/decide` and `{"decision":"approve"|"deny"}`.
Writes, sends, deletes and pays ask before they run (organisation minimum);
unattended triggers cannot allow them; blocked tools are left out of the tool list.

Native connectors: `POST /api/v1/connectors/native` with
`{"provider":"github","name":"GitHub","base_url":"..."}` (provider is
github, slack, jira, notion or nextcloud; `base_url` is optional for
self-hosted or mock servers), then `POST /api/v1/connectors/{id}/connect`.
OAuth: `POST /api/v1/connectors/{id}/oauth/start` returns an `authorize_url`
with PKCE S256; the public callback is `GET /api/v1/connectors/oauth/callback`.
stdio MCP: `POST /api/v1/mcp-servers` with `{"name":"...","transport":"stdio","command":["python","server.py"]}`
(command basename must be in `ONDS_MCP_STDIO_ALLOWLIST`). Projects:
`POST /api/v1/projects` with `name`, `instructions`, `default_model`, `kb_ids`,
`member_ids`; pass `project_id` in a chat request. Agents:
`POST /api/v1/agents`, `POST /api/v1/agents/{id}/run`
(`Idempotency-Key` optional), `GET /api/v1/agents/{id}/runs`, `GET /api/v1/runs/{id}`,
`POST /api/v1/agents/{id}/triggers` (manual, chat, schedule, webhook, event),
`POST /api/v1/agents/{id}/triggers/{tid}/rotate-secret`, `POST /api/hooks/{endpoint_token}`
(HMAC-SHA256 `X-ONDS-Signature` and `X-ONDS-Delivery`), `POST /api/v1/events/{type}`,
`POST /api/v1/agents/{id}/pause` and `/resume`. Connector actions inside a run
use the same approval queue. Chat slash commands: send `/run` to list the agents
the key can see, or `/run <name|id|@alias>` to start an agent run from chat.
Workflow steps accept `id`, `name`, `kind` (`agent_task`, `ask_approval`, `tool`,
`emit`), `instructions`, `tools_json`, `action`, `args_json`, `event_type` and
`next_on_success` / `next_on_deny` / `next_on_failure`. Sub-agents are called
through the `run_subagent` tool when their id is in `nested_agents_json`.
Interrupted runs resume with `POST /api/v1/runs/{id}/resume`.

Run the tests:

```bash
python -m unittest discover -s tests -v
```

Read the full plan and research:

- [`GOAL.md`](GOAL.md) — the goal and the clean-room rules
- [`research/01-nodeshift-uae.md`](research/01-nodeshift-uae.md) — NodeShift research (public sources)
- [`research/02-reverse-engineer-anything.md`](research/02-reverse-engineer-anything.md) — the REA method
- [`docs/PLAN.md`](docs/PLAN.md) — architecture, phases, decisions
- [`prompts/MASTER_PROMPTS.md`](prompts/MASTER_PROMPTS.md) — P0–P12 build prompts, in order

## Roadmap

- [ ] **Phase 0** — REA tool setup, name/licence final check *(REA set up and verified; manual GitHub UI steps pending)*
- [ ] **Phase 1** — Feature SPECs from observed public behaviour *(anonymization, guardrails, model gateway + chat, admin/RBAC/audit, connectors + MCP, 10 SPEC documents covering 9 prompt areas done: anonymization, guardrails, models + chat, admin/RBAC/audit, connectors + MCP, agents, meetings, deployment, API; MVP core started)*
- [x] **Phase 2 (MVP core)** — v0.1.0: detection + local English NER, gateway (chat, responses, streaming, echo/OpenAI-compatible/Anthropic/Google), guardrails probes, English web chat page, admin API (roles, access matrix, audit query/export, usage, budgets, rate limits), Postgres maps encrypted at rest, audit log, tests. Docker Compose and live Postgres verified. Still planned: SSO, SIEM export, USD pricing, demo GIF
- [x] **Phase 3 (MVP)** — knowledge base, connectors, agents with approvals *(knowledge base with citations and permission filtering; projects; MCP HTTP + allowlisted stdio; OpenAPI JSON + YAML; native GitHub/Slack/Jira/Notion/Nextcloud; OAuth PKCE with refresh; approvals; optional SQLite/Postgres snapshot persistence; vector table; agent runner with triggers, workflow steps, sub-agents, chat `/run`, output checks, auto-pause, run leases, retries and checkpoint resume)*
- [x] **Phase 4 (MVP, complete)** — meetings, chat bots and hardening. Built: upload-first meetings pipeline, optional Whisper endpoint, ingest tokens, background queue, gap-based speaker split plus pluggable neural diarisation, summaries, action items with due dates, keyword/semantic/hybrid masked search with stored segment embeddings and a separate meeting vector index, calendar `.ics` export, RBAC, signed recording links, retention, audit, snapshot persistence, transcript text editing, meeting Q&A, edit version history, recording encryption at rest, outbound meeting.processed webhook, remote capture endpoint; meetings page with drop zone, ingest tokens, calendar export and edit controls; Telegram/Slack/Teams bot webhooks; PWA files; Helm chart; air-gap bundle script; CycloneDX SBOM; security review checklist. **Remaining external deliverables:** full OAuth-based automatic calendar/Teams/Zoom capture, browser extension, native apps, live transcription. **Verified:** Helm chart installs on a kind cluster (all pods Ready); air-gap bundle builds, loads via docker load, and runs offline (gateway /healthz ok)
- [ ] **Phase 5** — vibe-coding agent, native apps, more connectors

## Contributing

Read [`CONTRIBUTING.md`](.github/CONTRIBUTING.md). Good first issues carry the
`good first issue` label.

## Security

Read [`SECURITY.md`](.github/SECURITY.md). Please report vulnerabilities privately —
never in a public issue.

## License

[AGPL-3.0](LICENSE) — see the file for the full text. Every third-party component
keeps its own licence; [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md) is the inventory.

---

*OpenNodeShift is an independent open-source project. It is not affiliated with or
endorsed by NodeShift. NodeShift is a trademark of its owner. All product facts in
`research/` come from NodeShift's public website, read on 2026-12-15.*
