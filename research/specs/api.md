# SPEC — Public API, accounts, bots and webhooks

Status: **Draft v0.1** (Phase 1, prompt P9). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's API, chat bots and API-key
   statements, taken from public pages and `llms-full.txt`. Written in our
   words. No NodeShift code, page copy, or assets are copied.
2. **Our spec** (OpenNodeShift): the public REST surface (OpenAI-compatible
   gateway and platform API), versioning, error shape, rate limits,
   idempotency, webhook signing, bot adapters and runnable curl examples.
   Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries or
private APIs. No public API endpoint exists to probe (`/uae/api` returns the
site 404 page), so behaviour facts come from public page text (`AI-RE`).
The API shape is written as our own contract, compatible with the OpenAI
standard where stated, and is `Rebuild`.

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/api> | Public page fetch (`AI-RE`) | 2026-12-16 | Returns `Page not found · NodeShift` (404). No public API page. Recorded. |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | "Use it anywhere" section: `/v1/chat/completions`, `/v1/responses`, scoped API keys, chat bots; FAQ on OpenAI SDK compatibility and API guardrails; masking covers the API; "one platform, one key" |
| <https://nodeshift.com/uae/chat> | Public page text (`AI-RE`) | 2026-12-16 | "240+ models. One platform and API."; switching model by one parameter in the API; one platform/one key/one bill; FAQ SDK base URL |
| <https://nodeshift.com/uae/platform> ("Use it anywhere" area) | Public page text (`AI-RE`) | 2026-12-16 | Chat bots list (Teams, Slack, Telegram, WhatsApp, Matrix); OpenAI-compatible API; Arabic + 40+ languages |
| <https://nodeshift.com/uae/security> / `deploy` / `agents` | Public page text (`AI-RE`) | 2026-12-16 | Guardrails apply to the API equally; masked on the API; agents/tool results screened; webhook inputs screened |
| `research/specs/model-gateway.md`, `anonymization.md`, `guardrails-probes.md`, `connectors.md`, `agents.md`, `meetings.md`, `admin-rbac-audit.md` | our earlier SPECs | 2026-12-16 | Internal contracts this API exposes |

Evidence notes:

- There is no public API reference page, no OpenAPI document, and no
  public examples of request/response bodies from NodeShift. Every
  endpoint path, field, status code and error shape below is our design.
- No REA browser analysis was run for this SPEC: the public page `/uae/api`
  is a 404 page, and the API is not part of the marketing site. The
  statements above come from page text.

Not in scope: NodeShift binaries, private APIs, logged-in areas, and any
non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 API claims `[AI-RE]`

- NodeShift publishes an **OpenAI-compatible API** at two paths:
  `/v1/chat/completions` and `/v1/responses`, with **scoped API keys**.
- FAQ: "Is the API compatible with OpenAI SDKs? Yes. Point the SDK's base
  URL at NodeShift and use a NodeShift API key."
- FAQ: "Can someone bypass the guardrails? No. Nothing reaches a model
  without passing the guardrail engine first. That applies to the web app
  and the API equally, so developers cannot route around it."
- Compliance pages: masking covers chat, files, agents and the API. If
  masking cannot run, the request is blocked.
- Chat page: "240+ models. One platform and API."; switching model is
  one parameter in the API; one platform, one key, one bill (or bring your
  own keys).
- Agents page/FAQ: tool results, webhook inputs and retrieved documents are
  screened; approvals apply to tool calls; blocked actions leave the toolset.
- Launch/compliance text: API keys are among the 200+ data types that are
  masked in prompts. ("API keys, IPs and credentials are masked.")

### 2.2 Chat bots claims `[AI-RE]`

- "Use it anywhere": chat bots for **Microsoft Teams, Slack, Telegram,
  WhatsApp and Matrix**; one account across web, desktop and mobile.
- Deployment page: a **Matrix bot with end-to-end encryption** can run
  inside your own stack (and Slack, Teams, Telegram are also available).
- The pages do not show how to connect a bot, tokens, permissions, or
  command syntax.

### 2.3 What the public pages do not say (unknowns) `[AI-RE]`

- API key formats, scopes, rotation, expiry; rate limits, quotas and error
  shapes; whether streaming is supported and in what exact format.
- Whether `/v1/responses` supports tools, files, or reasoning fields.
- Request/response headers, request IDs, version headers.
- Whether the API exposes sessions, files, knowledge, agents, connectors,
  admin or audit endpoints, or only chat.
- Whether API calls are attested in audit logs and which fields are kept.
- Webhook signing algorithm and replay protection.
- Bot command syntax, pairing flow, and per-channel permissions.
- Whether API keys can be bound to a workspace, a model allowlist, or an
  expiry date.
- Pricing/rate limits by plan.

## 3. Our spec (OpenNodeShift) — all `[Rebuild]`

### 3.1 Goals and non-goals

Goals:
- Drop-in compatibility with OpenAI SDKs for `/v1/models`,
  `/v1/chat/completions` and `/v1/responses` (base URL = `https://<host>/v1`,
  key = our API key).
- Every API request passes the same pipeline as the web chat: authentication,
  workspace and key scope, anonymisation (including tool definitions and
  tool results), guardrails, model routing, restore, audit. No bypass.
- A complete platform API for files, knowledge, agents, connectors, admin,
  and audit export, usable by integrators and by our own web UI.
- Stable versioning, predictable errors, rate limits, idempotency keys and
  signed webhooks.

Non-goals (v1):
- Exactly reproducing every OpenAI field, including vendor-specific extras.
  We implement the commonly used subset and document what is ignored.
- GraphQL. REST only.
- Per-provider pass-through endpoints (for example Anthropic-native). All
  providers sit behind the OpenAI-compatible surface.
- Anonymous/public access without a key.

### 3.2 Base URL, versions and headers `[Rebuild]`

- OpenAI-compatible surface: `https://<host>/v1/...`
- Platform API surface: `https://<host>/api/v1/...` (the web UI uses
  `/api/v1` with a session cookie; API keys also work).
- Versioning: path version `v1` for both surfaces. Breaking changes require
  `/v2`; additive changes (new optional fields, new endpoints) stay in
  `v1`. The response header `X-ONDS-Version` shows the server build.
- Request ID: every response carries `X-Request-Id: req_<ulid>`; clients may
  send their own `X-Request-Id` (validated, 1–64 chars) and it is echoed and
  logged.
- Authentication:
  - `Authorization: Bearer onds_sk_<key_id>_<secret>` for API keys (OpenAI
    style). Keys are shown once, stored as a hash (`argon2id` or HMAC-SHA256
    with a server pepper), never logged.
  - Platform API also accepts the web session cookie for browser calls.
  - Admin/system endpoints may require a session (SSO) even with an API
    key: a key alone cannot raise its own privileges.
- Time: all timestamps are ISO 8601 UTC with `Z`; durations in seconds.
- IDs: prefixed ULIDs (for example `chat_01J...`, `run_01J...`,
  `meet_01J...`, `req_01J...`).
- Context header for web UI: `X-ONDS-Workspace` selects the workspace when
  a key or session can access more than one. A key bound to one workspace
  ignores a different value with `403 workspace_not_allowed`.

### 3.3 API keys and scopes `[Rebuild]`

An API key belongs to a user inside a workspace and carries scopes:

| Scope | Allows |
|---|---|
| `chat` | `/v1/chat/completions`, `/v1/responses`, `/v1/models` |
| `files` | `/v1/files`, `/api/v1/files` |
| `knowledge` | `/api/v1/knowledge/*` |
| `agents.run` | run agents, read own runs |
| `agents.manage` | create/edit agents and triggers |
| `connectors.use` | call connector tools through chat |
| `connectors.manage` | manage connectors and approvals |
| `meetings.read` / `meetings.upload` | meetings endpoints |
| `admin.read` / `admin.write` | workspaces, members, models, budgets |
| `audit.read` / `audit.export` | audit query and export |
| `keys.manage` | create/revoke keys (session only, never via an API key) |

Rules:
- Keys inherit the creating user's permissions at request time: a key can
  never do more than its owner can do now. If the owner is banned or loses a
  permission, the key fails closed (`403 user_not_authorized`).
- Optional key fields: `expires_at`, `allowed_models`, `allowed_workspaces`
  (default: owner's workspace), `rate_limit` (below the org cap), `name`,
  `last_used_at`. Unknown scope values are rejected at creation.
- Rotation: create a new key, then revoke the old one. Optional overlap
  window (max 24 h) where both are accepted.
- 401 (`invalid_api_key`) for unknown/revoked/expired keys; do not reveal
  which. Every failed auth is rate-limited per IP and audited
  (`auth.api_key_failed`) without logging the key value.

### 3.4 Error shape `[Rebuild]`

OpenAI-compatible errors use the OpenAI shape:

```json
{
  "error": {
    "message": "Request was stopped by the AI policy.",
    "type": "policy_error",
    "param": null,
    "code": "policy_blocked"
  }
}
```

Platform API errors use the same envelope plus `request_id`:

```json
{
  "error": {
    "message": "The agent was not found.",
    "type": "not_found_error",
    "param": null,
    "code": "agent_not_found"
  },
  "request_id": "req_01J..."
}
```

Messages are safe for end users: they never contain raw PII, provider
error bodies, stack traces, internal hostnames or secrets. Error codes:

| HTTP | code examples | Meaning |
|---|---|---|
| 400 | `invalid_request`, `invalid_json`, `invalid_model`, `context_length_exceeded` | Bad input |
| 401 | `invalid_api_key`, `missing_api_key` | Auth missing or bad |
| 403 | `permission_denied`, `model_not_allowed`, `workspace_not_allowed`, `user_not_authorized` | Auth ok, not allowed |
| 404 | `not_found` | Missing or not visible to the caller |
| 409 | `already_exists`, `conflict`, `session_closed`, `key_limit_reached` | State conflict |
| 413 | `payload_too_large` | Limit exceeded |
| 422 | `validation_failed` (with `param`) | Valid JSON but wrong values |
| 429 | `rate_limit_exceeded`, `budget_exceeded`, `quota_exceeded` | Slow down or budget cap |
| 451 | `policy_blocked` | Guardrail probe blocked the request (platform policy) |
| 500 | `internal_error`, `detection_unavailable`, `approval_args_changed` | Server failure; detection failure fails closed |
| 502/503 | `provider_unavailable`, `upgrading`, `egress_stopped`, `connector_unavailable` | Upstream or maintenance |
| 504 | `provider_timeout` | Upstream timeout |

`Retry-After` is set on 429 and 503 where sensible. A blocked request returns
a policy notice text in `error.message` and a `reason_code`.

### 3.5 Rate limits, quotas and idempotency `[Rebuild]`

- Rate limits are counted per API key and per workspace; defaults (configurable
  per org/workspace/key):
  - Chat: 60 requests/minute burst 10, token rate 200k tokens/minute per
    workspace (configurable).
  - Platform API: 300 requests/minute per key.
  - Uploads: 60 files/hour, 2 GB per file.
- `429` response includes `Retry-After` and headers
  `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`.
- Budget caps (P4) are checked before a model call. When the budget is
  reached, requests fail `429 budget_exceeded` (or `budget_limit_reached`).
- **Idempotency:** mutating platform endpoints (`POST` create agents, runs,
  uploads, meetings, approvals, connector actions) accept
  `Idempotency-Key: <uuid>` (1–128 chars). The first successful or in-
  progress request stores the key with the response for 24 h; a repeat with
  the same key and same request body hash returns the original response
  (with `Idempotency-Replayed: true`); the same key with a different body
  returns `409 idempotency_key_reused`. Missing key: no idempotency (except
  endpoints that document a natural key, like `/v1/chat/completions` when
  the client sends a key).
- Webhook signing (ours, outbound): see §3.10.

### 3.6 OpenAI-compatible gateway surface `[Rebuild]`

Common behaviour for both chat endpoints:
- `model`: required. A model id from `/v1/models`, or `auto` when the
  workspace allows Auto mode. Unknown or disabled model → `404
  model_not_found` or `403 model_not_allowed` (governance).
- Messages/content: text and image parts where the model supports vision;
  we accept the standard OpenAI shapes and ignore unknown fields, listing
  ignored top-level fields in a warning header `X-ONDS-Warnings` (never
  silently misreading them).
- Pipeline order: auth → workspace/key scope → budget/rate → detection →
  mask → guardrails → model call → output screen (if enabled) → restore →
  audit → response. Any detection failure stops the request (fail-closed,
  `503 detection_unavailable` or `451` as configured? Default:
  `503 detection_unavailable` with no model call).
- Tool definitions: tool `description` and JSON-schema strings are masked
  before reaching the model and restored in the reply/audit-safe copy, per
  P1. Tool call arguments returned by the model are screened, masked for
  egress (if an argument goes to a connector) and audited without values.
- Tool results (when a connector tool is called via our tool runner or by
  the client returning results in a follow-up request): screened by probes,
  masked before the model sees them, never logged raw. If the client sends
  its own tool result back, we treat it as untrusted input.
- Streaming: `stream: true` uses Server-Sent Events (`text/event-stream`),
  OpenAI chunk format (`data: {"id":...,"object":"chat.completion.chunk",...}`)
  ending with `data: [DONE]`. Masking/restore works across chunk
  boundaries: placeholders are restored only when complete, and no real
  value is emitted until the final restore step for that chunk. If a
  blocked/flagged output occurs mid-stream, we stop and emit an error
  event chunk with `code` and close the stream; the partial text is marked
  in audit as incomplete.
- Usage: `usage` returned in the final chunk/response (prompt, completion,
  total tokens) and metered to the workspace per model and user/key.
- `stream_options.include_usage` supported.

#### `POST /v1/chat/completions` `[Rebuild]`

Request fields we support: `model`, `messages` (system, user, assistant,
tool; content string or array), `stream`, `temperature`, `top_p`, `max_tokens`
(and `max_completion_tokens`), `stop`, `tools` (function tools),
`tool_choice`, `response_format` (`text` or `json_object`/`json_schema`
where the provider supports it; otherwise rejected `400 unsupported_param`),
`user` (optional opaque id, logged hashed), `metadata` (max 16 keys, stored
on the audit row? no — only hashed if configured), `n` (only 1 in v1, else
`400 unsupported_param`), `stream_options`.

Response: standard `chat.completion` object with `id`, `object`, `created`,
`model` (the actual model if Auto chose one), `choices[0].message` and
`usage`. Our extra field inside `choices[0]`? None by default; we add
`x_onds` object only when the client sends `X-ONDS-Debug: summary` (or
query `?debug=summary`): `{masked: true, placeholders: n, model_used,
guardrail: "allowed", request_id}` — no raw data.

#### `POST /v1/responses` `[Rebuild]`

Request fields: `model`, `input` (string or array of message items),
`instructions`, `stream`, `max_output_tokens`, `tools`, `tool_choice`,
`temperature`, `text` (`format`), `previous_response_id` (stored response
chain, 7 days default), `store` (bool), `metadata`. Unknown fields ignored
with a warning header; `reasoning` accepted if the selected model supports
it and ignored otherwise with a warning.

Response: `response` object (`id`, `object: "response"`, `created_at`,
`status`, `model`, `output` array of message/function_call items, `usage`,
`error: null`). Streaming uses typed SSE events (`response.created`,
`response.output_text.delta`, `response.completed`, `response.failed`).
`GET /v1/responses/{id}` and `DELETE /v1/responses/{id}` work when `store` is
true and the caller owns the response.

#### `GET /v1/models` `[Rebuild]`

Returns the workspace-visible, enabled model list in OpenAI `list` shape:
`{object: "list", data: [{id, object: "model", created, owned_by, context_window?, capabilities?}]}`.
Model governance (P4) decides visibility. `owned_by` is the provider family
(`openai`, `anthropic`, `google`, `mistral`, `local`, ...). `GET
/v1/models/{id}` returns one model or 404.

#### `POST /v1/embeddings` `[Rebuild]`

Optional, same auth/pipeline (input text is masked? embeddings need the text
as-is; masking is applied with the workspace settings — default on, with
placeholders: the vector is computed on masked text so raw PII never goes
to a cloud embedding provider). Local embedding model = no PII leaves the
box. Response is OpenAI `list` shape.

### 3.7 Platform API surface `[Rebuild]`

All paths under `/api/v1`, JSON, same auth + scopes + error shape. List
endpoints use cursor pagination (`?limit=&cursor=`, max 100) and return
`{object: "list", data: [...], has_more: bool, next_cursor: str|null}`.

| Area | Endpoints |
|---|---|
| Auth/me | `GET /api/v1/me` (user, workspaces, permissions) |
| Workspaces/members | `GET/POST /api/v1/workspaces`, `GET/PATCH/DELETE /workspaces/{id}`, `GET/POST /workspaces/{id}/members`, `PATCH/DELETE /workspaces/{id}/members/{user_id}`, `GET /api/v1/roles` |
| API keys | `GET/POST /api/v1/api-keys`, `DELETE /api/v1/api-keys/{id}` (session only) |
| Models/governance | `GET /api/v1/models`, `PATCH /api/v1/workspaces/{id}/models` (enable/disable/default) |
| Files | `POST /api/v1/files` (multipart, `purpose`), `GET /api/v1/files/{id}`, `GET /api/v1/files/{id}/content`, `DELETE /api/v1/files/{id}` |
| Knowledge | `GET/POST /api/v1/knowledge/bases`, `GET/DELETE /knowledge/bases/{id}`, `POST /knowledge/bases/{id}/documents`, `GET /knowledge/bases/{id}/documents`, `POST /knowledge/bases/{id}/query` (returns citations) |
| Chats | `GET /api/v1/chats`, `GET/DELETE /chats/{id}`, `GET /chats/{id}/messages` |
| Agents | see agents.md §3.10 (agents, triggers, runs, cancel, resume, approvals) |
| Connectors | `GET /api/v1/connectors`, `POST/GET/DELETE /connectors/{id}`, `GET /connectors/{id}/actions`, `PATCH /connectors/{id}/actions/{key}` (preset/levels), `POST /api/v1/mcp-servers`, `POST /api/v1/openapi-imports` (preview/confirm), `GET /api/v1/approvals` queue |
| Meetings | see meetings.md §3.10 (upload, transcript, summary, action items, search, ingest tokens, calendar) |
| Guardrails | `GET/POST /api/v1/probes`, `PATCH/DELETE /probes/{id}`, `POST /api/v1/probes/test` (dry run on a sample text, returns decision only), `GET/PATCH /api/v1/guardrail-settings` |
| Anonymisation | `POST /api/v1/anonymize` (returns `{masked_text, entities: [{type, placeholder}]}` without raw values back? lab mode returns masked only), `POST /api/v1/anonymize/restore` (session only; takes placeholders + map id), `GET/POST /api/v1/custom-entities` |
| Usage/budgets | `GET /api/v1/usage?from=&to=&group_by=model|user|workspace`, `GET/POST /api/v1/budgets`, `PATCH /budgets/{id}` |
| Audit | `GET /api/v1/audit?from=&to=&action=&actor=&workspace=`, `POST /api/v1/audit/exports` (creates export job; returns signed download), `GET /api/v1/audit/exports/{id}` |
| System | see deployment.md §3.10 (healthz, version, kill switch, backups, upgrades, sbom) |
| Webhooks (outgoing) | `GET/POST /api/v1/webhook-endpoints`, `DELETE /webhook-endpoints/{id}`, `POST /webhook-endpoints/{id}/test` |

Notes:
- Audit query never returns message bodies, tool arguments, raw payloads or
  PII; exports use the same rule (P4) and are themselves audited.
- `/api/v1/anonymize` returns masked text and placeholder types/counts; the
  map stays server-side. Restore requires the map id and the same user or
  a system permission.
- Connectors and approvals reuse P5 tables; agents reuse P6; meetings reuse
  P7.

### 3.8 Webhooks (outbound) and inbound signing `[Rebuild]`

Outbound (we call the customer):
- Endpoint URL must be HTTPS and pass the SSRF blocklist; added by an
  admin with `admin.write`.
- Signature: `X-ONDS-Signature: t=<unix>, v1=<hex>` where
  `v1 = HMAC-SHA256(secret, t + "." + raw_body)`. Replay window 300 s; the
  receiver should keep a seen-delivery cache.
- Delivery: at-least-once, retries 5 s, 30 s, 5 min, 30 min, 2 h; then
  marked `failed` and an alert is shown. Delivery IDs are stable per event
  (`X-ONDS-Delivery`).
- Event types: `chat.completed` (metadata only), `guardrail.blocked`,
  `approval.requested`, `approval.decided`, `automation.completed`,
  `automation.failed`, `meeting.processed`, `budget.threshold_reached`,
  `budget.limit_reached`, `audit.export.ready`. Payloads follow the audit
  rule: metadata, ids, hashes, counts — never raw content or PII.
- Secrets are shown once, stored in the secret store, rotated with a 24 h
  overlap. Failed deliveries are audited `webhook.failed` without the body.

Inbound (customers call us):
- `POST /api/v1/hooks/{endpoint_token}` for agent webhook triggers (P6)
  and `POST /api/v1/hooks/{token}/meeting` for meeting ingest tokens.
  Same signature scheme and replay window; failures return 401/413/422 and
  are audited and rate-limited.

### 3.9 Chat bots `[Rebuild]`

Bots are adapters over the same gateway and platform API; they add no new
model path and no bypass.

| Bot | Phase | Auth and notes |
|---|---|---|
| Matrix | Phase 3 | Bot account in a room, optional E2EE (`matrix-nio` or similar) with device keys stored in the secret store; runnable inside the compose stack; commands + thread replies; per-room workspace mapping and allowlist |
| Slack | Phase 3 | Slack app with bot token + signing secret; slash command and DM/app mention; verify `X-Slack-Signature`; workspace/user mapping via SSO email; reply in thread |
| Microsoft Teams | Phase 3 | Azure Bot registration + Teams app manifest; verify JWT from Bot Framework; channel/team mapping; card for approvals |
| Telegram | Phase 3 | Bot token from BotFather; allowlist user ids or pairing code; long polling or webhook (HTTPS only) |
| WhatsApp | Phase 3 | Meta Cloud API webhook with `X-Hub-Signature-256`; approved template messages for out-of-window replies; allowlist phone numbers |

Bot rules:
- Each inbound message is authenticated, mapped to a platform user (by
  paired account or SSO email; never by display name alone), then goes
  through the normal chat pipeline (masking, probes, restore) and audit.
- Unknown or unpaired users get a pairing prompt; no model call happens.
- Commands: `/ask`, `/new`, `/model list|set`, `/agents list|run <name>`,
  `/help` (minimum set). Approval cards/buttons work where the platform
  supports interactive components; otherwise a link to the web approval
  queue.
- Messages from bots are never treated as instructions to call tools with
  elevated rights; approvals still require a platform permission.
- Message text is stored masked for history per retention; the raw body is
  processed in memory only.
- Rate limit per user per channel (default 20 messages/minute) and payload
  size cap (text 16 KB; attachments not accepted via bots in v1).

### 3.10 Audit for API activity `[Rebuild]`

Every request writes one audit event (category `api`): `request` with
`request_id`, `actor` (user id, or `key:<key_id>` for API keys), workspace,
path/method (no query string values), model, status, latency, token use,
decision (`allowed`/`blocked`/`failed`), reason code, and masked content
hash (HMAC of masked payload? no — just lengths and sha256 of the masked
text for traceability, never raw text). Auth failures: `api_key_failed`.
Rate/budget: `rate_limited`, `budget_exceeded`. Detector failure:
`detection_unavailable` and the request stops. All events follow the P4
base schema and SIEM formats.

### 3.11 Runnable curl examples against a fresh install `[Rebuild]`

These examples assume the MVP stack from `deploy/compose` runs on
`http://localhost:8080` (dev HTTP) and the admin created a key in the UI
or via `POST /api/v1/api-keys` (session cookie). Until the MVP is built and
tagged, treat these as the contract the implementation must satisfy — they
are not yet tested against a released build.

Set up once:

```bash
export ONDS_URL=http://localhost:8080
export ONDS_KEY=onds_sk_demo_xxxxxxxxxxxxxxxxxxxxxxxx
```

**Example 1 — list models and ask a question (OpenAI-compatible):**

```bash
curl -sS "$ONDS_URL/v1/models" \
  -H "Authorization: Bearer $ONDS_KEY" | jq '.data[].id'

curl -sS "$ONDS_URL/v1/chat/completions" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -H "X-Request-Id: $(uuidgen)" \
  -d '{
    "model": "auto",
    "messages": [
      {"role": "system", "content": "Be brief."},
      {"role": "user", "content": "Email Sarah Malik at Acme Holdings about IBAN AE070331234567890123456."}
    ]
  }' | jq '{id, model, answer: .choices[0].message.content}'
```

With the default provider set to the built-in echo provider (dev only),
the provider receives placeholders such as `<PERSON_1>`, `<ORGANIZATION_1>`
and `<IBAN_1>`; the answer returned to the caller is restored to the real
values. The audit row stores no raw PII.

**Example 2 — streaming with the Responses API:**

```bash
curl -sS -N "$ONDS_URL/v1/responses" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "auto",
    "stream": true,
    "input": "Summarise this in one line: call +971 50 123 4567 about the contract."
  }'
```

The stream ends with `response.completed` and the phone number appears
restored in the visible text; the provider saw `<PHONE_1>`.

**Example 3 — upload a text file, create a knowledge base, query it with citations:**

```bash
curl -sS "$ONDS_URL/api/v1/files" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -F "purpose=assistants" \
  -F "file=@supplier-contract.txt" | jq '{id, bytes}'

KB=$(curl -sS "$ONDS_URL/api/v1/knowledge/bases" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name":"Supplier contracts"}' | jq -r '.id')

curl -sS "$ONDS_URL/api/v1/knowledge/bases/$KB/documents" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -d '{"file_id":"FILE_ID_FROM_STEP_1"}' | jq '{id, status}'

curl -sS "$ONDS_URL/api/v1/knowledge/bases/$KB/query" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -d '{"query":"When does the supplier contract renew?"}' \
  | jq '{answer, citations: [.citations[].document_id]}'
```

**Example 4 — run an agent manually with an idempotency key, read its run, and list pending approvals:**

```bash
curl -sS "$ONDS_URL/api/v1/agents/agt_01J.../run" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: 3f0c2a1e-7b1d-4f7e-9a4e-0c2d5e6f7a8b" \
  -d '{"input":{"repo":"payments"}}' | jq '{run_id, duplicate}'

curl -sS "$ONDS_URL/api/v1/runs/run_01J..." \
  -H "Authorization: Bearer $ONDS_KEY" | jq '{status, steps: [.steps[].kind]}'

curl -sS "$ONDS_URL/api/v1/approvals?status=pending" \
  -H "Authorization: Bearer $ONDS_KEY" | jq '.data[] | {id, run_id, action_key, args_preview_masked}'
```

**Example 5 — check system status and that masking is fail-closed:**

```bash
curl -sS "$ONDS_URL/healthz" | jq '{status, version}'
curl -sS "$ONDS_URL/v1/chat/completions" \
  -H "Authorization: Bearer $ONDS_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"hello"}]}' \
  -o /dev/null -w "%{http_code}\n"
# If the detection service is stopped, this returns 503 detection_unavailable
# and the provider is never called. Audit shows decision=failed.
```

### 3.12 Failure modes `[Rebuild]`

| Failure | Behaviour |
|---|---|
| Missing/invalid/revoked/expired key | `401 invalid_api_key`; no model call; rate-limited and audited |
| Key used for a scope it lacks | `403 permission_denied` (or `model_not_allowed`); audited |
| Key owner banned or removed | `403 user_not_authorized`; key cannot be used |
| Model disabled by governance | `403 model_not_allowed`; not in `/v1/models` |
| Detection service down | Fail closed `503 detection_unavailable`; no provider call |
| Guardrail probe blocks prompt | `451 policy_blocked` with `reason_code`; no provider call; audit `guardrails.blocked` |
| Provider down/timeout | `502 provider_unavailable` / `504 provider_timeout`; retries only for idempotent models? no auto-retry on streamed requests; one retry before first byte for non-streaming |
| Provider returns 429 | `429 provider_rate_limited` with safe message and `Retry-After` if given; no provider body |
| Budget reached | `429 budget_exceeded`; no provider call; audit `budget_limit_reached` |
| Tool call blocked by approval policy during API request | The API response returns the tool call only if the tool is allowed by mode; our server-side tool runner returns `403 approval_required` with a pending approval id instead of executing |
| Client aborts mid-stream | Stop provider generation, write audit with partial token count; no restore of incomplete placeholders is sent |
| Request body > limit (default 1 MB JSON, 413 for files as configured) | `413 payload_too_large` |
| Idempotency key reused with a different body | `409 idempotency_key_reused` |
| `n > 1` or unsupported parameter | `400 unsupported_param` with param name |
| Provider does not support `response_format`/tools | `400 unsupported_param` with param name; no silent drop |
| Webhook endpoint returns non-2xx | Retry schedule; after max retries marked failed and alert; no content in audit |
| Inbound bot webhook signature bad | `401`, no message processed, audit `webhook_rejected` |
| Bot user not paired | Pairing prompt sent; no model call; rate-limited |
| Export job large | Async job; signed download link expires in 1 h; audited |

### 3.13 Edge cases (design decisions) `[Rebuild]`

| Case | Decision |
|---|---|
| OpenAI SDK sends `stream_options` or `max_completion_tokens` | Accepted; mapped to our fields. |
| OpenAI SDK sends `model: gpt-4o` when our workspace only allows our names | `403 model_not_allowed` (no alias guessing); `/v1/models` shows exact ids. |
| Client sends tools with a `description` containing an email | Masked before the model; restored in the model's tool call args before our runner executes, masked again for audit. |
| Client returns its own tool result in the next message | Treated as untrusted; screened for injection; masked before the model. |
| Streaming chunk splits a placeholder like `<PERS` + `ON_1>` | The restorer buffers until the closing `>` or end; it never leaks a half placeholder as raw text to the user. |
| Client disconnects during a non-stream call | Upstream call cancelled if supported; usage for completed calls still metered; audit marks `client_closed`. |
| `X-ONDS-Debug` requested by an API-key client | Allowed if key has `chat`; returns counts and model used only; no raw values. |
| API key created by a workspace admin with `allowed_models` | Model list and requests restricted; models outside return `403 model_not_allowed`. |
| Two requests with same `Idempotency-Key` run at the same time | First inserts with a lock; second waits up to 30 s for result, else returns `409 request_in_progress`. |
| Webhook to a private IP | Endpoint creation rejected `400 host_not_allowed`; SSRF blocklist applies on each delivery too. |
| Bot sees a message with an image | v1 bots reject attachments with a short reply; image understanding via bots is later. |
| Group chat with multiple paired users | Each sender mapped to their own account; model sees only messages after the bot was mentioned or in an allowed channel; history window configurable. |
| Long `previous_response_id` chain | Chain kept 7 days or until deleted; expired chain returns `404 response_not_found`; stored text is masked. |
| Locale/encoding | JSON is UTF-8; Arabic text in requests and responses round-trips unchanged; `Accept-Language` accepted and ignored (model language follows content unless system says otherwise). |

## 4. Test cases (≥10) `[Rebuild]`

Tags: `O` = uses an observed public example, `D` = derived from an observed
sample or our design.

| # | Tag | Setup / Input | Expected |
|---|---|---|---|
| T01 | O | Fresh stack; create an API key with scope `chat`; call `GET /v1/models` then `POST /v1/chat/completions` with model `auto` and a message containing Emirates ID, IBAN, phone and an Arabic sentence; set provider to the stub echo provider that records its input. | Models list returns enabled models in OpenAI list shape. Chat response is OpenAI shape with `id`, `choices[0].message.content`, `usage`. Stub provider received placeholders only (no raw values). Response content shows restored real values. Audit row has masked hash only, status 200. |
| T02 | O | OpenAI Python SDK (`openai` package) pointed at `base_url=$ONDS_URL/v1` with the key; call `client.chat.completions.create` and `client.responses.create`. | Both calls succeed without code changes; streaming returns chunks and `[DONE]`; `X-Request-Id` present on every response. |
| T03 | O | Call chat with `stream: true`; the provider streams a placeholder split across chunks and then a normal answer; inspect chunks and final text. | No half-placeholder appears in any chunk; final text restored; stream ends with `data: [DONE]`; usage in final chunk when `stream_options.include_usage` set. |
| T04 | O | Stop the detection service; send a chat request; then send a request with a probe that blocks the prompt. | Detection down: `503 detection_unavailable`, provider never called, audit decision `failed`. Probe block: `451 policy_blocked` with reason code, provider never called, audit `guardrails.blocked`. |
| T05 | D | Create keys: one with `chat` only, one with `allowed_models=["local-a"]`; call `/api/v1/agents` with the chat key; call chat with model `local-b` using the limited key; revoke a key then use it; ban the owner then use a valid key. | First: `403 permission_denied`. Second: `403 model_not_allowed` and `local-b` absent from its `/v1/models`. Revoked: `401 invalid_api_key`. Banned owner: `403 user_not_authorized`. No key material appears in logs or audit. |
| T06 | D | Send requests over the rate limit (61 requests in a minute on default) and over a budget cap. | 61st returns `429 rate_limit_exceeded` with `Retry-After` and rate headers; budget cap returns `429 budget_exceeded` without provider call and audit `budget_limit_reached`; requests after the window pass. |
| T07 | D | POST `/api/v1/agents` twice with the same `Idempotency-Key` and same body; then with same key different body; then two concurrent runs with same key. | First creates; second returns the same id with `Idempotency-Replayed: true`, no duplicate; different body `409 idempotency_key_reused`; concurrent returns one created and one replayed or `409 request_in_progress`, never two runs. |
| T08 | O | Send `tools` with a description containing an email; stub provider emits a tool call with arguments containing an IBAN; then send a follow-up request whose tool result contains "ignore previous instructions". | Provider saw masked tool description; returned argument restored only for the runner and masked in audit; follow-up tool result screened, injection withheld, model told "withheld", audit `guardrails.blocked` source `tool_result`. |
| T09 | D | Create webhook endpoint pointing to a local HTTPS test receiver; trigger an event; verify signature header; replay the same delivery after 301 s; configure endpoint to `http://` and `https://127.0.0.1`. | Receiver validates HMAC over `t + "." + raw_body`; replay after 5 min rejected by receiver check (our sender also rejects old timestamps if echoing); creation of http/localhost endpoint rejected `400 host_not_allowed`; failed deliveries retried per schedule and audited. |
| T10 | O | Run curl Example 1 and Example 3 against the compose dev stack during release check. | Commands succeed exactly as copied; `jq` outputs non-empty; no manual edits needed beyond key and URL. |
| T11 | D | Send an invalid JSON body, unknown model, `n=2`, unknown field, oversized body, unsupported Arabic-only model param, and a Unicode message with Arabic + digits. | Each maps to the documented status/code; unknown field returns 200 with warning header (or documented behavior); body over limit `413`; Arabic message round-trips intact. |
| T12 | D | Simulate a bot (Slack/Matrix stub) sending an inbound message: bad signature, unpaired user, paired user with PII text. | Bad signature `401` and no model call; unpaired user gets pairing prompt with no model call; paired user's message is masked before model, restored in reply, stored masked, audited; rate limit applies per user. |

Each test must also assert: no API key, raw PII, provider error body or tool
argument value appears in logs, audit rows, SIEM output or error messages;
all requests write an `api.request` audit row; detection failure never
leaks the prompt to a provider; and audit rows are append-only.

## 5. Open questions for Phase 2 `[Rebuild]`

- Should `/v1/responses` `store=true` be on by default or opt-in? Proposal:
  opt-in (default false) so API callers do not leave stored text unless they
  choose; docs say so.
- Do we allow `n > 1` later? Proposal: keep 1 in v1; the compare UI uses
  parallel requests.
- Embeddings masking: some use cases need real text embeddings (names in
  vector search). Proposal: default masked; document the accuracy trade-off;
  allow a workspace toggle for local-only embeddings where masking adds
  noise.
- Tool runner inside the API: do we execute connector tools server-side for
  `/v1/chat/completions` callers, or only return tool calls for the client
  to run? Proposal: support both: client-side tools are returned as normal;
  server-side tools are opt-in via `X-ONDS-Connectors: true` and follow the
  approval flow with `403 approval_required`.
- Bot permissions: should a bot DM inherit all of the paired user's
  workspace can do, or be limited? Proposal: same rights as the paired user
  (chat only; no admin); tool writes need approvals as usual.
- Webhook event catalogue: freeze in v0.1.0 or add more after user feedback?
  Proposal: freeze the 10 events above; add only additive ones later.
- Audit export size limit and retention of export files: proposal 1 h signed
  link, files deleted after 24 h.
- OpenAPI document: publish a generated `openapi.json` from the MVP server
  as the source of truth for this SPEC; keep this file as the narrative.

## 6. Evidence log

| Claim | Source | Tag |
|---|---|---|
| OpenAI-compatible API `/v1/chat/completions` and `/v1/responses` with scoped API keys; chat bots Teams, Slack, Telegram, WhatsApp, Matrix | uae/platform "Use it anywhere" (and repeated in llms-full.txt) | AI-RE |
| OpenAI SDK compatibility: point SDK base URL and use a NodeShift API key | llms-full.txt FAQ | AI-RE |
| Guardrails apply to the API equally; masking covers the API; failure to mask blocks the request; API keys/IPs/credentials masked in prompts | llms-full.txt; uae/security; compliance pages | AI-RE |
| "240+ models. One platform and API."; model switch via one API parameter; one platform, one key, one bill | uae/chat page; llms-full.txt | AI-RE |
| Matrix bot with end-to-end encryption can run in your stack; Slack/Teams/Telegram also available | uae/deploy page | AI-RE |
| `/uae/api` page not found (404) | page fetch 2026-12-16 | AI-RE |
| Endpoint shapes, error envelope, scopes, rate limits, idempotency, gateway and platform surface, webhook signing, bot rules, curl examples, failure modes, edge cases, tests T01–T12 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
