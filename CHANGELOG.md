# Changelog

## Unreleased — Phase 3 (2026-12-17)

### Added

- **Knowledge base (RAG)** (`onds_gateway/knowledge.py`): knowledge bases,
  document ingest (TXT/MD/CSV/HTML/DOCX/PPTX/XLSX, best-effort PDF), chunking,
  local hashed embeddings, hybrid keyword + vector retrieval, citations with
  file name and page/slide/sheet, document and knowledge-base allow lists
  trimmed before scoring. Admin API under `/api/v1/knowledge-bases` (create,
  list, upload, list documents, delete, query). Chat and `/v1/responses` accept
  `knowledge_base_ids`; chunks are screened at stage `knowledge_base`, masked
  through the detection service, wrapped as untrusted text, and returned as a
  `citations` list. Markers with no source in the turn are removed
  (`citations_removed` warning).
- **Connectors** (`onds_gateway/connectors.py`): generic MCP servers
  (Streamable HTTP JSON-RPC `initialize`, `tools/list`, `tools/call`; tool
  annotations are hints only; changed tools return to `pending_review`;
  server-initiated requests are refused) and OpenAPI 3.0/3.1 JSON import
  (two-step preview + confirm, local `$ref` only, deprecated/multipart/external
  refs excluded, re-import keeps unchanged tools). Effective levels
  `allow`/`ask`/`block` with organisation minimum; unattended triggers cannot
  allow send/delete/pay. Approvals API with argument hash binding, one-time
  execution, deny memory per turn and expiry. Encrypted in-memory secret store
  (`ONDS_SECRET_KEY`), egress host allowlist, private/loopback/metadata IP
  block, response size caps, masked approval previews, guardrail screen on tool
  results, audit events with hashes/keys only. Chat accepts `connector_ids` and
  returns `tool_results` for model-proposed tool calls.
- **Web chat page** (`apps/web`): zinc hairline theme from the UI rules, a
  knowledge base picker (chips for selected sources, saved in the browser),
  citation chips under answers, and an Approvals panel to approve or deny
  pending actions. New route `GET /api/v1/knowledge-bases/available` lists the
  knowledge bases a chat key may read.
- **Connector and knowledge completion**: OpenAPI YAML input through a small
  stdlib subset parser (`yamlmini.py`); native connectors for GitHub, Slack,
  Jira, Notion and Nextcloud (`native.py`, our own request manifests with
  overrideable `base_url`); allowlisted stdio MCP transport with subprocess
  JSON-RPC; OAuth authorization code + PKCE S256 with hashed state TTL, token
  exchange and refresh; optional OpenAI-compatible embeddings endpoint with a
  local hash-vector fallback.
- **Persistence** (`persistence.py`): optional JSON snapshots in `onds_state`
  via SQLite (`ONDS_STATE_PATH`) or Postgres (`ONDS_DATABASE_URL`); memory only
  when neither is set. Covers knowledge, connectors, approvals, encrypted
  connector secrets, projects and agents. Set `ONDS_SECRET_KEY` so secrets stay
  decryptable after a restart.
- **Projects** (`projects.py`): name, description, instructions, default model,
  KB ids and member ids. `project_id` in a chat request adds trusted
  instructions to the system prompt, uses the project default model for `auto`,
  and scopes retrieval to the project's knowledge bases.
- **Agents** (`agents.py`): versioned agent definitions, manual/chat/schedule/
  webhook/event triggers, cron in an IANA time zone with a 15-minute misfire
  policy, HMAC webhook signature with replay window, body limit, schema check,
  secret rotation overlap and idempotency, event allowlist with loop block, run
  history and stats, connector tool calls through approvals with a listener
  that resumes or fails the run, strict output-check contract, auto-pause after
  3 consecutive failures. A `tool_calls` loop with up to 30 steps runs inside
  the gateway process; cron ticks through an optional thread
  (`ONDS_AGENTS_SCHEDULER=1`).
- API routes: `/api/v1/projects`, `/api/v1/agents`, `/api/v1/agent-templates`,
  `/api/v1/runs/{id}`, `/api/v1/events/{type}`, `/api/hooks/{endpoint_token}`,
  `/api/v1/connectors/native`, `/api/v1/connectors/{id}/oauth/start` and the
  public `/api/v1/connectors/oauth/callback`.
- 14 new tests (`tests/test_phase3_finish.py`); the full suite has 118 tests
  (112 pass locally, 6 Postgres tests skip without a DB). All 118 passed against
  a live Postgres 16 database on 2026-12-18.
- Phase 3 Postgres fixes found by the live run: approvals now store `run_id` at
  creation time (not after the connector snapshot is saved), and webhook
  trigger secrets now save the connector secret snapshot on create, rotate and
  delete so they decrypt after a restart.
- **Phase 3 completion (2026-12-18)**:
  - Agent queue and recovery: run leases (`attempt`, `lease_owner`,
    `lease_until`), `process_queue` worker loop (`ONDS_AGENTS_WORKER=1`),
    transient provider retries (default backoff 2 s and 8 s), masked checkpoints
    after each step, runs left `running` flagged `interrupted` on restart or
    lease expiry, and `POST /api/v1/runs/{id}/resume` from the last checkpoint.
    A mutating call with no saved result fails closed as
    `side_effect_state_unknown`. Cancelling a parent run cancels active children.
  - Sub-agents: the `run_subagent` tool is offered for `nested_agents_json` and
    starts child runs with `parent_run_id`, `depth`, `root_run_id` and trigger
    `agent`. Limits: depth 3, 5 children per run, 10 in a chain. Refusal codes:
    `subagent_not_allowed`, `subagent_depth_exceeded`, `subagent_fanout_exceeded`,
    `subagent_cross_workspace_denied`.
  - Workflow steps execute in order: `agent_task` (model loop with tools
    narrowed to the agent allowlist), `ask_approval` (approval queue with
    `step_id` and `next_on_deny`), `tool` (connector action through the approval
    pipeline) and `emit` (platform event); `next_on_failure` routes failures.
  - Chat slash commands: `/run` lists visible agents; `/run <name|id|@alias>`
    starts an agent run with trigger `chat` and returns `agent_run` in the
    response (streaming and non-streaming).
  - Vector table: chunk vectors move to the `onds_vectors` table in SQLite
    (`ONDS_VECTOR_STORE=sqlite` with `ONDS_STATE_PATH`) or Postgres
    (`ONDS_DATABASE_URL`) so they stay out of the JSON state snapshot; the JSON
    snapshot keeps vectors when no table is configured.
  - 9 new tests (`tests/test_phase3_complete.py`): workflow approval/deny, chat
    slash commands, sub-agent tree and limits, retries, queue leases, checkpoint
    resume, side-effect fail-closed and the vector table. Full suite: 127 tests
    (120 pass locally, 7 Postgres tests skip without a DB); all 127 passed
    against a live Postgres 16 database on 2026-12-18 (temporary container,
    removed after the run).

### Known limits (still Planned)

- Embeddings are local hash vectors by default; a semantic model needs an
  OpenAI-compatible endpoint (`ONDS_EMBEDDING_URL`).
- The web UI for the new Phase 3 features has not been viewed in a browser.

## v0.1.0 — 2026-12-17

First MVP core release. All checks below were run locally on Python 3.12. The
full suite passed against a live Postgres 16 database (84 tests, OK, including
the encrypted map row and raw-row no-PII check), and the Docker Compose stack
built and ran with all four services healthy (verified 2026-12-17).

### Added

- **Detection service** (`services/detect`): rules and checksums for emails,
  phones, Emirates ID, IBAN, cards, TRN, IPs, API keys/secrets, health context,
  amounts and confidentiality markers. Local English NER model (spaCy
  `en_core_web_sm`, `ONDS_NER_MODEL`) with a heuristic fallback. Per-conversation
  placeholder map, alias reuse, restore warnings, fail-closed behaviour and an
  ephemeral anonymisation lab endpoint.
- **Postgres persistence** (optional): detection maps, audit rows and usage rows.
  Detection maps are encrypted at rest with AES-256-GCM (`ONDS_DETECTION_MAP_KEY`);
  a missing or bad key fails closed.
- **Guardrails service** (`services/guardrails`): deterministic keyword/regex
  policy probes with allow/block/reroute/warn decisions and optional outbound
  screening.
- **Gateway** (`services/gateway`): `/v1/chat/completions`, `/v1/responses`
  (streaming SSE, stored responses), `/v1/models`, `/v1/models/{id}`, health.
  Masking before every provider call and restore in the reply. Echo,
  OpenAI-compatible, Anthropic and Google adapters. Per-key rate limits
  (`ONDS_RATE_LIMIT_RPM`), token budgets with `429 budget_exceeded`, JSONL + Postgres
  audit log with no raw PII.
- **Admin API** (`ONDS_ADMIN_KEYS`): roles, access matrix, audit query with filters
  and cursor paging, JSON/CSV audit export, usage summary by model/user/workspace,
  budget CRUD.
- **Web chat page**: minimal English UI served by the gateway at `/`.
- **React studio** (`apps/studio`): node-graph workspace with React Flow, ELK auto
  layout, typed nodes, inspector drawer, motion and animated metrics. Not yet served
  by the gateway.
- **Docker Compose** stack for detect, guardrails, gateway and Postgres, with pinned
  base images and an `.env.example`.

### Known limits (still Planned)

- No login/SSO, SIEM export, USD pricing, budget alert thresholds or budget
  persistence across restarts.
- No demo GIF yet.
- Arabic is not supported in the UI or NER in this release.

### Upgrade / run

See the Quickstart in `README.md`. No previous release exists.
