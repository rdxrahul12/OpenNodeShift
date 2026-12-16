# P11 — Feature audit sweep

Date: 2026-12-16. Status: **report only** (no code started in this pass).
Companion to [`PLAN.md`](PLAN.md), [`NEXT_STEPS.md`](NEXT_STEPS.md) and
[`../research/01-nodeshift-uae.md`](../research/01-nodeshift-uae.md).

Columns: **spec** = SPEC exists in `research/specs/`; **code** = built in repo;
**tests** = automated tests pass for the built part; **evidence** = public
source link recorded in the SPEC and still valid (all SPEC evidence was read
on 2026-12-15/16; no link was re-checked after that date).

| Area / feature | Spec | Code | Tests | Gap / action |
|---|---|---|---|---|
| **Anonymisation** — detect, mask `<PERSON_1>`, restore, fail-closed | done (`anonymization.md`) | partial (rules + heuristic names, in-memory map, HTTP detect service) | pass (30 detect+gateway cases in 33 tests) | Add local NER model (EN/AR), encrypted persistent map store, custom entity admin API, streaming restore, Lab UI |
| Anonymisation — 200+ types, images, Lab page | done | missing | missing | Not in MVP scope yet; keep marked Planned |
| **Model gateway + chat** — `/v1/chat/completions`, `/v1/models` | done (`model-gateway.md`, `api.md`) | partial (non-streaming chat, echo + OpenAI-compatible upstream, auth by static keys) | pass (gateway tests) | Add `/v1/responses`, streaming with boundary-safe restore, Auto mode, provider adapters (Anthropic/Google), usage metering/DB, rate limits |
| Chat knowledge — web search, memory, projects, KB/RAG, files | done (`chat-knowledge.md`) | missing | missing | Phase 2/3 after web chat exists |
| **Guardrails / probes** — plain-language policy, block/reroute, approvals | done (`guardrails-probes.md`) | missing | missing | Highest-value next MVP gap; deterministic keyword/regex probes first, then guard-model option |
| Approval levels, SSO, Security Analytics | done | missing | missing | After probes; Keycloak later |
| **Admin / RBAC / audit** — workspaces, roles, usage, budgets, audit export, SIEM | done (`admin-rbac-audit.md`) | audit row + Postgres persistence (JSONL + `onds_audit_events`, `onds_usage_metering`, `onds_detection_maps`) | partial (audit no-PII assertions) | Add auth/roles, audit query+export; keep 18-key model |
| **Connectors + MCP / OpenAPI** | done (`connectors.md`) | missing | missing | Phase 3 |
| **Agents / triggers / approvals** | done (`agents.md`) | missing | missing | Phase 3 |
| **Meetings / transcription** | done (`meetings.md`) | missing | missing | Phase 4 (upload-first local Whisper) |
| **Deployment** — Compose one-server, air-gapped, Helm, backup | done (`deployment.md`) | partial (MVP compose for detect + gateway only; install.sh; unpinned base image) | not run (Docker build not tested in dev env) | Run `docker compose up --build` on a clean host; pin image by digest; add Postgres/volumes/backup |
| **API** — OpenAI-compatible `/v1`, platform `/api/v1`, webhooks, bots | done (`api.md`) | partial (`/v1/models`, `/v1/chat/completions`, `/healthz`) | pass for built part | Platform API, idempotency, rate limits, webhooks, bots |
| **Clients** — web app (EN/AR RTL), PWA, bots, desktop/mobile | no separate SPEC (covered in `api.md`, `chat-knowledge.md`) | missing | missing | Web chat UI is the next demo blocker (needed for real demo GIF/tag `v0.1.0`) |

## Next 3 highest-value gaps (priority order)

1. **Guardrails/probes + approvals (MVP gate).** The SPECs define it and the
   MVP acceptance needs block/reroute and approval-before-write. Build the
   deterministic probe layer beside the detect service and route every gateway
   request through it.
2. **Web chat UI + Postgres persistence (MVP gate + demo).** Without a UI
   there is no real demo GIF, no `v0.1.0` launch, and the map/audit/usage
   cannot survive a restart. Start with a minimal EN/AR chat screen that talks
   to `/v1/chat/completions`.
3. **Finish the anonymiser for the MVP promise.** Add a local multilingual
   NER model (EN/AR) to replace the heuristic name detector, persist the
   placeholder map encrypted, and add the Anonymisation Lab endpoint UI.
   (Model choice and licence check come first — see `anonymization.md` §6.)

After these: admin/roles/usage/budgets, then knowledge, connectors, agents,
meetings, clients.
