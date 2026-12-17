# Changelog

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
