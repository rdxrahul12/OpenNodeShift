# SPEC — Connectors, MCP and OpenAPI tools

Status: **Draft v0.1** (Phase 1, prompt P5). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's connectors directory, approval flow,
   MCP servers, custom HTTP APIs and OpenAPI import, taken from public pages
   and from REA website analysis. Written in our words. No NodeShift code,
   page copy, or assets are copied.
2. **Our spec** (OpenNodeShift): the connector interface, approval levels per
   action, the MCP client, OpenAPI-to-tools rules, secret handling,
   permission-respecting access, audit events, and the first five native
   connectors, with failure modes and test cases. Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE` + `REA`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries. The public
client code of the connectors page has no connector, MCP, OAuth or approval
logic (`REA`), so functional behaviour comes from public pages (`AI-RE`).
Everything we will build is our own design (`Rebuild`).

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/connectors> | Public page text (`AI-RE`) + REA browser evidence (`REA`) | 2026-12-16 | Main behaviour facts: headline, hero demo, directory counts and categories, popular list, search, MCP/API/OpenAPI note |
| <https://nodeshift.com/uae/platform> | Public page text (`AI-RE`) | 2026-12-16 | Connectors area (4 features: connectors, MCP servers, custom APIs, approval controls) |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | FAQ: what it connects to, access by role, audit of connected-system changes; approval levels; no oversharing wording |
| `research/specs/guardrails-probes.md` | our earlier SPEC | 2026-12-16 | Approval levels, four presets, org minimum, blocked tools leave the toolset, ask flow, unattended trigger rules |
| `research/specs/admin-rbac-audit.md` | our earlier SPEC | 2026-12-16 | Permission keys, audit event base schema and categories, secrets/vault refs, workspace model |
| `research/specs/chat-knowledge.md` | our earlier SPEC | 2026-12-16 | Knowledge retrieval permissions, tool-result screening |

REA evidence (local temp bundles, not committed; page text belongs to a third
party and is not copied here):

- `list-browser-targets` on loopback CDP
  `http://127.0.0.1:9333`, allowed origin `https://nodeshift.com`.
  Evidence id `ev_d64dbe333b0c90ec66d391db565c39e3cc44596f271669454e43b233cba902bf`.
  One page target: title `Connectors · NodeShift`, URL
  `https://nodeshift.com/uae/connectors`.
- `analyze-web-bundle` on that target, headless Chrome 158 over loopback CDP,
  allowed origin `https://nodeshift.com`, observation 1,500 ms, source maps
  requested.
  Parent evidence id `ev_773cfe424ad9804997d6503821bb1e04d145697419a3cd5253b822406c24b9d7`;
  summary view evidence id `ev_8cf98495cf7677098bc26d42fec137e92f815372f2d5e313724d5ea5c619f1a7`.
- `inspect-web-page` on the same target, with accessibility text.
  Parent evidence id `ev_aebaa0beec32647ea7417dd3e0b8c407f7777950e2109a7c10a29f11197cf52a`;
  summary view evidence id `ev_0ecbdb83b9520c3559cf243b9438a808fcb8be51309ed9c47b9cf2da5b1f4361`.

REA findings `[REA]`:

- The connectors page runs **Vite + Astro**. 20 scripts observed, 20 parsed,
  0 parse failures, 150,259 AST nodes. Completeness status `partial`:
  the alias-selection budget (512 states) was reached, so some paths remain
  unknown. Inferences: `Vite` (medium confidence), `astro-island` (low,
  unverified network receiver), `$enabled_feature_flags` (low, PostHog
  key-value read). 1 endpoint found: `/api/analytics` (a fetch call).
  0 application routes; 1 low-confidence route pattern (`/blog`) with 6
  string-constant occurrences.
- The public bundle has **no** connector, OAuth, MCP, OpenAPI or approval
  endpoint or logic. Static analysis does not execute JavaScript. The backend
  is not observed.
- Page capture: 3,573 DOM nodes, 2,030 accessibility nodes, 20 scripts,
  47 resources, 0 console events, 0 network requests during the 1,500 ms
  window (2026-12-16T04:38:27Z to 04:38:29Z).
- The page HTML contains two demo components: `ConnectorHub` (hero animation)
  and `ConnectorsPage` (Astro island `/_astro/ConnectorsPage.B9_4PZQR.js`).
  The island props are only `{region: "uae", suffix: "", slug: "connectors"}`.
  The page HTML also contains `Directory-list`. No connector catalogue file
  or connector API is loaded by the public page. The catalogue shown was
  rendered in the server HTML / DOM (not fetched during the window).
- Head metadata in the page HTML points agents to a site search API:
  `GET https://nodeshift.com/.well-known/search?q={query}` (documented as a
  Cloudflare AI Search endpoint). This is a site-wide marketing search hint,
  not a connector API. Recorded, not used.
- Key page text confirmed in the captured accessibility text: `3,000+ tools.
  One set of guardrails.`, `3,380 connectors in 21 categories`,
  `Search all 3,380 connectors.`, `Popular`, all 21 category names and counts,
  `3,380` in the `All` filter, the first entries of each category, `Jira`,
  `Approve`, `MCP server`, `OpenAPI`, `HTTP API`, and the closing line about
  connecting any HTTP API, importing an OpenAPI spec or plugging in an MCP
  server.
- Some hero-demo words appear only in the page HTML fetch, not in the
  accessibility capture: `NodeShift wants to create a Jira issue`,
  `Project OPS`, `Renew the supplier contract`, `Deny`, `OPS-142`, and the
  result line `Issue OPS-142 created and logged`. The accessibility capture
  sees `Approve` and `Jira` only.

Not in scope: NodeShift binaries, private APIs, logged-in areas, and any
non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 Headline and hero demo `[AI-RE]` `[REA]`

- Headline: `3,000+ tools. One set of guardrails.`
- Sub-line: connects Google Workspace, Microsoft 365, Slack, Jira, GitHub and
  thousands more; the AI asks before it writes or deletes anything.
- Buttons: `Book a demo`, `See all features`. A stat tile shows `3,000+`.
- Hero demo (a marketing animation, not a real UI capture): a card says
  `NodeShift wants to create a Jira issue`, with fields `Project OPS`,
  `Title Renew the supplier contract`, buttons `Deny` and `Approve`, and a
  result line `Issue OPS-142 created and logged`. The card has label `Jira`.
- This is the only approval flow example on the page. It shows: the AI
  proposes a **create** action, a person approves or denies, and a result is
  shown and logged. The page does not show what happens on Deny, how long an
  approval lasts, or what the AI says after a decision.

### 2.2 Directory: 3,380 connectors in 21 categories `[AI-RE]` `[REA]`

- Search box: `Search all 3,380 connectors.` with a `Search connectors`
  placeholder. An `All` filter shows `3,380`.
- The 21 categories, as observed, with counts:

| Category | Count |
|---|---:|
| AI, models & agents | 294 |
| CRM & sales | 142 |
| Marketing & email | 266 |
| Communication & meetings | 95 |
| Project & work management | 184 |
| Developer & DevOps | 305 |
| Data, analytics & BI | 136 |
| Finance, payments & accounting | 233 |
| E-commerce & retail | 121 |
| HR & recruiting | 128 |
| Customer support & service | 102 |
| Documents & e-signature | 110 |
| Files & storage | 42 |
| Scheduling & calendars | 95 |
| Forms & surveys | 77 |
| Security, identity & compliance | 93 |
| Web, content & CMS | 155 |
| Telephony & messaging | 117 |
| Logistics & field ops | 71 |
| Data enrichment & scraping | 189 |
| Everything else | 425 |
| **Sum** | **3,380** |

- The counts add up to exactly 3,380. They are a claim by NodeShift; we did
  not count the connectors, and only a sample per category is shown.
- Each category block shows `See all <count>` and a short list of names (not
  all entries). Examples observed per category: `AI/ML API`, `Anthropic
  (Claude)`, `CiviCRM`, `HubSpot`, `Odoo`, `Braze`, `Gmail`, `Discord`,
  `Google Meet`, `Airtable`, `Confluence`, `AWS`, `Azure DevOps`, `Databricks`,
  `Google Sheets`, `Adyen`, `Shopify`, `ADP`, `Greenhouse`, `Chatwoot`,
  `ServiceNow`, `Adobe Acrobat Sign`, `iLovePDF`, `Box`, `Nextcloud`,
  `Cal.com`, `Google Calendar`, `Typeform`, `Okta`, `VirusTotal`, `Canva`,
  `Figma`, `Twilio`, `Aircall`, `DHL`, `FedEx`, `Apify`, `FireCrawl`,
  `AccuWeather`, `ERPNext`.
- The page uses both `3,000+` (headline, meta description) and `3,380`
  (directory, search) for the total. `llms-full.txt` says `3,000+`. Record
  the variance; we make no count claim for ourselves.
- Some entries have variant rows, for example `HubSpot` and `HubSpot
  (Developer App)`, `Salesforce` and `Salesforce (REST API)`, `Gmail` and
  `Gmail (Consumer)`, `Google Chat` with `(Developer App)` and `(Service
  Account Key)` variants, `Airtable` and `Airtable (OAuth)`, `Help Scout`
  and `Help Scout (API Keys)`. This suggests one app can appear under several
  auth modes.
- Several entries are rendered with a two-letter badge before the name (for
  example `BH BambooHR`, `CF CrowdStrike Falcon`, `AA Adobe Acrobat Sign`);
  the accessibility text reads badge and name together. These badges are not
  part of the connector name.

### 2.3 Popular connectors `[AI-RE]` `[REA]`

Under `Popular`, 24 names are listed in this order: Gmail, Google Drive,
Microsoft Outlook, Microsoft Teams, Microsoft OneDrive, Slack, Jira,
Confluence, GitHub, GitLab, Notion, HubSpot, Zendesk, Salesforce, Zoho CRM,
Asana, Linear, Trello, Dropbox, Nextcloud, Microsoft Power BI, Databricks,
BambooHR, CrowdStrike Falcon.

`llms-full.txt` FAQ names: Google Workspace, Microsoft 365, Slack, Jira,
Confluence (with Data Center noted on the platform page), GitHub, Notion,
HubSpot, Zendesk, Salesforce, plus MCP servers and custom APIs.

### 2.4 Approval controls on the platform page `[AI-RE]`

The platform page lists Connectors as one of 10 areas, with 4 features:

| Feature | Statement (paraphrased) |
|---|---|
| 3,000+ connectors | Google Workspace, Microsoft 365, Slack, Jira, Confluence (Data Center too), GitHub and more |
| MCP servers | Plug in any MCP server |
| Custom APIs | Connect any HTTP API, or import an OpenAPI spec |
| Approval controls | The AI asks before it writes or deletes anything |

`llms-full.txt` adds the words "send" and "pay" in several places:

- "You set approval levels for each connector and action. Outside triggers
  cannot send, post, delete or pay."
- "Each connector has approval levels, so Claude asks before it writes, sends
  or deletes."
- "Agents ask before they write or delete."
- "Only if you allow it" (answer to whether the AI can delete or send things
  on its own).
- FAQ: every guardrail block or flag, every approval and **every change an
  agent makes in its connected systems** goes into an append-only audit trail.

The security page evidence in the P2 SPEC shows the four connector presets
(`Never ask`, `Ask before important actions`, `Ask before changes`, `Always
ask`), the three per-action choices (Allow / Ask / Block), the organisation
minimum `Ask before changes`, and that a blocked action is "removed from the
AI's toolset". This SPEC uses those rules as given.

### 2.5 MCP servers, custom HTTP APIs and OpenAPI import `[AI-RE]` `[REA]`

- Platform page: "Plug in any MCP server"; "Connect any HTTP API, or import
  an OpenAPI spec".
- Connectors page closing line: "Not on the list? Connect any HTTP API,
  import an OpenAPI spec or plug in an MCP server."
- `llms-full.txt` FAQ and comparison rows repeat: "3,000+ connectors … plus
  MCP servers and custom APIs"; "3,000+ connectors, any API, any MCP server".
- The public pages do not list which MCP transports, auth methods, or
  OpenAPI versions are supported. They show no MCP server examples, no
  OpenAPI file sample, and no tool-generation rules.

### 2.6 Access and permissions claims `[AI-RE]`

- FAQ "Can we control who has access to what?": role-based access control
  maps to the organisation; people only see the models, documents and data
  their role allows.
- Compliance rows: each workspace has its own documents and permissions;
  admins see every model, agent and connector in use (this supports the
  admin inventory; our admin SPEC already covers it).
- Comparison page: "NodeShift only reaches the sources you connect" (in a
  paragraph about not over-sharing like Copilot).
- **Not found on the public connectors page or in `llms-full.txt`:** a
  statement that a connector call or a synced index uses the acting user's
  own permissions at the source system (per-user permission trimming during
  sync). The prompt for P5 cites this from `llms-full`; we searched the text
  fetched on 2026-12-16 and did not find that wording. We record the nearest
  claims above and treat strict per-user permission at source as our own
  design choice and as an open question about NodeShift (§2.7).

### 2.7 What the public pages do not say (unknowns)

- How many of the 3,380 connectors are native, how many are built from an
  OpenAPI spec or HTTP calls, and which licence the connector definitions
  come from. The category names and sample entries look like a directory of
  third-party integrations; the page does not say how they are built.
- What the real (logged-in) connectors page looks like: connect button flow,
  account selection, scopes requested, status and reconnect controls, per-user
  versus workspace credentials.
- Which MCP transports (stdio, SSE, Streamable HTTP) and auth types are
  supported; how MCP tool annotations affect approval levels; how tool names
  are exposed to the model.
- Which OpenAPI versions (2.0, 3.0, 3.1) are accepted; how operations map to
  actions and approval levels; how many tools one import may create; how
  re-imports are handled; what happens to server URLs that point at private
  or internal hosts.
- Whether "any MCP server" includes stdio servers launched locally and how
  they would be isolated.
- What Deny does in the approval demo (does the model get a reason, retry,
  or stop); approval timeout; who else may approve (admin, workspace owner);
  whether approvals can be batched or remembered.
- Whether connector calls use per-user credentials, one workspace service
  account, or both; and how retrieval or sync respects source permissions.
- Rate limits, retry policy, response size limits and timeouts for connector
  calls.
- Whether connector secrets are stored in a vault, and how rotation works.

## 3. Our spec (OpenNodeShift) `[Rebuild]`

### 3.1 Goals and non-goals

**Goals (Phase 3, see `docs/PLAN.md`):**

- A connector framework that exposes external system actions to chat, agents
  and the OpenAI-compatible API under the same guardrails, approvals and
  audit rules as the rest of the platform.
- Three ways to add tools: **native connectors** (our code, shipped in the
  repo), **MCP servers** (remote or admin-installed local), and **OpenAPI
  imports** (spec to tools). One internal tool interface for all three.
- Safe defaults: read actions may be allowed; write, send, delete and pay
  actions always ask unless an admin lowers them; the organisation minimum
  can only be made stricter (guardrails SPEC §3.5).
- Credentials are never shown to the model, never put in prompts, never
  written to logs or audit rows.
- Every connector call, approval decision, config change and tool-list change
  is audited.

**Non-goals (v1):**

- No claim of parity with a 3,380-entry directory. Our catalogue is built
  from a config file plus the three extension paths. No scraped or copied
  connector definitions.
- No background two-way sync of whole mailboxes or drives in v1. Read tools
  fetch on demand. Knowledge indexing from connectors is Phase 3b (see §3.10).
- No arbitrary code execution as a connector (no "Bash" style tool), no
  connector that runs in a loop on its own, no auto-approval (AI cannot
  approve its own action).
- No custom JavaScript/TypeScript connector SDK in v1. Native connectors use
  our Python connector interface; external integrations use MCP or OpenAPI.
- No OAuth dynamic client registration for MCP servers in v1. Admin enters
  client id/secret or a bearer token.

### 3.2 Core data model

All tables have `org_id`. Ids are opaque prefixes.

| Table | Key fields | Notes |
|---|---|---|
| `connectors` | `id (con_...)`, `kind (native\|mcp\|openapi)`, `native_id` or `server_id` or `import_id`, `workspace_id?`, `display_name`, `status (active\|disabled\|needs_attention)`, `credential_mode (per_user\|workspace_service)`, `host_allowlist[]`, `created_by`, timestamps | One configured connection per workspace (or org-wide when `workspace_id` is null). |
| `connector_actions` | `id`, `connector_id`, `action_key` (e.g. `issues.create`), `tool_name`, `class (read\|write\|send\|delete\|pay)`, `approval_level (allow\|ask\|block)`, `input_schema`, `output_schema`, `schema_hash`, `source (native\|mcp\|openapi)`, `enabled`, `review_state (approved\|pending_review)`, `idempotent bool` | Effective level is computed, not stored here (§3.4). |
| `connector_credentials` | `id (cred_...)`, `connector_id`, `owner (workspace\|user_id)`, `auth_type (oauth2\|api_key\|bearer\|basic)`, `secret_ref`, `scopes[]`, `account_label` (masked), `fingerprint` (first 8 hex of SHA-256 of the secret), `status (active\|expired\|revoked)`, `expires_at`, `last_used_at` | Only `secret_ref` points at the secret store. No secret value. |
| `oauth_states` | `state` (random, hashed), `connector_id`, `user_id`, `pkce_verifier_ref`, `redirect_uri`, `expires_at` | One-time, 10-minute lifetime. |
| `approval_requests` | `id (apr_...)`, `workspace_id`, `conversation_id?`, `run_id?`, `user_id`, `connector_id`, `action_key`, `args_sha256`, `args_preview` (masked, JSON), `reason`, `status (pending\|approved\|denied\|expired\|cancelled)`, `decided_by`, `decided_at`, `expires_at` | `args_preview` holds masked values only. Execution re-checks `args_sha256`. |
| `connector_calls` | `id (cal_...)`, `connector_id`, `action_key`, `actor_id`, `trigger (chat\|api\|agent\|schedule\|webhook\|test)`, `approval_id?`, `args_keys[]`, `args_sha256`, `status (ok\|error\|denied\|blocked\|timeout\|expired)`, `result_sha256`, `result_bytes`, `duration_ms`, `error_code?`, `started_at` | No arguments, no results, no headers. |
| `mcp_servers` | `id (mcp_...)`, `workspace_id?`, `name`, `transport (http\|sse\|stdio)`, `url?`, `command?` (stdio allowlist only), `auth_type`, `secret_ref?`, `allowed_tool_names[]`, `tool_manifest_hash`, `last_discovered_at`, `status` | Discovery result kept in `connector_actions` plus raw manifest in object storage (screened). |
| `openapi_imports` | `id (oai_...)`, `workspace_id?`, `spec_sha256`, `spec_version`, `servers[]` (admin-approved), `selected_ops[]`, `excluded_ops[]` (with reason), `imported_at`, `imported_by`, `version` | The uploaded spec is stored as a file (encrypted at rest) for diffing on re-import. |

### 3.3 Connector interface

Every connector (native, MCP, OpenAPI) presents the same manifest to the tool
router.

**Manifest (internal, JSON):**

```json
{
  "connector_id": "con_01H...",
  "display_name": "Jira",
  "kind": "native",
  "auth": {
    "type": "oauth2 | api_key | bearer | basic | oauth2_pkce | personal_access_token",
    "credential_mode": "per_user",
    "scopes": ["read:jira-work", "write:jira-work"],
    "authorize_url": "https://auth.atlassian.com/authorize",
    "token_url": "https://auth.atlassian.com/oauth/token",
    "hosts": ["api.atlassian.com", "*.atlassian.net"]
  },
  "actions": [
    {
      "action_key": "issues.create",
      "tool_name": "jira.issues.create",
      "title": "Create Jira issue",
      "class": "write",
      "default_level": "ask",
      "idempotent": false,
      "input_schema": { "type": "object", "properties": { "...": {} }, "required": ["project", "title"], "additionalProperties": false },
      "output_schema": { "type": "object", "properties": { "key": {"type": "string"}, "url": {"type": "string"} } }
    }
  ]
}
```

Rules:

- **`action_key`** is stable, snake/dot lower case, 1–64 chars, unique inside
  the connector. **`tool_name`** is what the model sees: `<connector_slug>.<action_key>`,
  lower case, `[a-z0-9_.]` only, max 64 chars. On collision add `_2`, `_3`.
- **`class`** is one of `read`, `write`, `send`, `delete`, `pay`. It sets the
  preset behaviour and the unattended-trigger rule (guardrails SPEC §3.5):
  `send`, `delete` and `pay` can never be `allow` for schedule, webhook or
  event triggers.
- **`default_level`** is `allow` for `read` actions that cannot change state,
  and `ask` for every other action. A connector manifest may not set a write,
  send, delete or pay default lower than `ask`; the loader rejects such a
  manifest at startup (`manifest_invalid`).
- **`input_schema`** is JSON Schema draft 2020-12 object with
  `additionalProperties: false`. Before a tool call runs, the router
  validates arguments against it; unknown fields are rejected, not stripped.
  String limits: max 8,000 chars per value, total arguments JSON max 64 KB.
- **`output_schema`** is advisory for UI rendering; the model gets a
  normalized, size-capped JSON text (see §3.5 step 7).
- **Idempotency:** actions marked `idempotent: true` may be retried on
  network error (max 2 retries, exponential backoff starting at 500 ms).
  Others never auto-retry after a request was sent.
- **Connector auth** is applied only by the connector service at egress. The
  tool router, model gateway and model never see credentials. A connector
  module has one entry point: `call(action_key, args, credential_ref, context) -> result`.
- **Host allowlist:** each manifest lists its allowed egress hosts (exact
  host or one leading `*.` wildcard). The egress proxy allows only HTTPS to
  those hosts, resolves and pins DNS, blocks loopback, link-local,
  multicast and cloud metadata addresses (`169.254.0.0/16`,
  `fd00:ec2::254`, `metadata.google.internal`), and allows at most 3
  redirects, each re-checked against the allowlist.

### 3.4 Effective approval level and tool list

For a tool call by user `U` in workspace `W` for action `A` of connector `C`:

```
effective = strictest(org_min[A.class], workspace_policy[W, C, A],
                      connector_preset[C], member_choice[U, C, A])
order: allow < ask < block
```

- `block` actions are **not placed in the model's tool list** at all (matches
  the observed "removed from the AI's toolset" behaviour and guardrails SPEC).
  A forced call to a blocked action returns `connector.action_blocked`.
- `ask` actions are listed with a short hint that the user must approve.
- **Unattended triggers:** for `trigger ∈ {schedule, webhook, event, agent}`,
  `send`, `delete` and `pay` actions are forced to `ask` (human approval step)
  or `block`. They never become `allow`. The approval must come from a person
  with workspace rights, not from the trigger.
- **Member loosen:** members can only make their own level stricter. Only an
  org owner can lower a connector default below `ask`, and only if the org
  minimum permits it; the change is audited and shown in change history.
- The **tool list sent to the model is computed per request** from the
  acting user, workspace, trigger and current settings. Cached for at most
  60 seconds with a key that includes all inputs; invalidated on any change.

### 3.5 Execution pipeline

1. **Propose.** The model returns a tool call `{tool_name, arguments}`. If
   `tool_name` is not in the request's tool list, reject with
   `tool_not_available` (do not hint at hidden tools).
2. **Validate.** Parse arguments; validate against `input_schema`; enforce
   size limits. On failure return a tool error with field names only.
3. **Policy screen.** Run the guardrails decision on the action proposal
   (plain-language probes apply to tool calls, per guardrails SPEC). A
   `block` stops the call. Untrusted arguments (for example text taken from
   a web page or a previous tool result) keep their taint flag through this
   step.
4. **Effective level (§3.4).**
   - `block` → `connector.action_blocked`, return "blocked by policy".
   - `allow` → continue to step 6.
   - `ask` → step 5.
5. **Approval.**
   - Build `args_preview`: the arguments with PII masked by the anonymization
     service, secrets redacted, long values cut to 300 chars, and a diff-like
     plain rendering for the approver (for example project, issue type,
     summary, description preview).
   - Create `approval_requests` row with `args_sha256` over the canonical
     JSON of the unmasked arguments. Send an approval request to the chat UI
     (and to the mobile/PWA view). Expiry 15 minutes by default (org setting
     1–60 minutes).
   - A person clicks **Approve** or **Deny** (permission `connector.approve`,
     or the acting user for their own request):
     - **Deny:** `status=denied`; nothing is sent; the model is told
       `User denied this action.`; audit `connector.action_denied`. The model
       may explain or propose another action, but must not re-propose the
       same action with the same arguments in the same turn.
     - **Approve:** `status=approved`, `decided_by=user_id`. Before executing,
       re-compute `args_sha256` from the pending call state; if it differs
       from the approved hash, reject and create a new approval request
       (`approval_args_changed`). Approval binds to exact arguments, the
       acting user, the connector and one execution.
     - **Timeout / cancel / user leaves:** `status=expired` or `cancelled`;
       nothing is sent; `connector.approval_expired`.
   - Only the executor holding the approved row may run the call once
     (`UPDATE ... WHERE status='approved' AND executed_at IS NULL`).
6. **Execute.** Connector service loads the credential (§3.9), calls the
   external system with a 30-second default timeout (manifest may set
   5–120 s), max 256 KB response body read. Writes a `connector_calls` row.
   - 401/403 from the source: mark credential `expired` or `needs_attention`,
     return `connector_auth_failed` to the model (no source error body), and
     notify the credential owner. Do **not** retry with a new token more than
     once per call.
   - 429: honour `Retry-After` up to 10 s for idempotent reads only; else
     return `connector_rate_limited`.
   - 4xx from the source (for example "not found" or "no permission"): map
     to `connector_source_error` with the HTTP status only. Source messages
     can contain data, so they are not passed verbatim to the model; the
     connector may map known codes to safe text (for example "Issue not
     found or you do not have access").
7. **Screen and return.** Treat the result as **untrusted**:
   - Run the guardrails screen (`tool_result`) for prompt injection. A
     blocked result is withheld from the model and the tool returns
     "Result withheld by policy."
   - Mask PII in text results through the anonymization service before the
     model sees them (using the same chat placeholder map when inside a
     chat). Real values are restored only in the final answer shown to the
     user, per `anonymization.md`.
   - Convert to a compact JSON text; cap at 32,000 tokens or 128 KB,
     whichever is smaller; if cut, append a clear `truncated: true` field.
     Binary content (files, images) is not inlined; return a file reference
     the user can download through the platform, subject to workspace ACL.
8. **Audit.** Write `connector.called` with metadata only (§3.12).
9. **Answer.** Pass the tool result back to the model.

**Tool errors** are always structured: `{error: {code, message, retryable}}`
with codes `tool_not_available`, `invalid_arguments`, `blocked_by_policy`,
`denied_by_user`, `approval_expired`, `connector_auth_failed`,
`connector_rate_limited`, `connector_source_error`, `connector_timeout`,
`result_withheld`, `connector_unavailable`. Messages never include source
error bodies, credentials or URLs with tokens.

### 3.6 MCP client

Supported transports:

| Transport | Status | Auth | Notes |
|---|---|---|---|
| Streamable HTTP | Default | none, bearer, OAuth 2.1 with pre-registered client | One URL per server; TLS required except loopback in dev |
| SSE (legacy HTTP+SSE) | Opt-in per server | same as above | For older servers; marked legacy in UI |
| stdio | Admin-installed only | none; process environment from `secret_ref` only | Server runs as a sandboxed sidecar container: no shell, read-only root filesystem, no host mounts, dedicated network policy matching `host_allowlist`, CPU/memory limits, runs as non-root |

Registration and discovery:

- An admin with `connectors.manage` adds a server (`POST /api/mcp-servers`)
  with name, transport, URL or (for stdio) one allowlisted image/command,
  auth, and an optional tool allowlist. Until the admin saves the server it
  is `pending_review`.
- On save, the client connects, calls `initialize` and `tools/list`, and
  stores each tool as a `connector_actions` row with
  `review_state=pending_review`. The UI shows a preview: tool name,
  description, input schema, inferred class and default level.
- Default class mapping for MCP tools (annotations are **hints only**): if
  the tool has `readOnlyHint: true` **and** no `destructiveHint: true`,
  preview suggests `read` / `allow`; if `destructiveHint: true`, suggests
  `delete` / `ask`; in every other case suggests `write` / `ask`. The admin
  must confirm each tool (or "confirm all read-only") before it can be
  enabled. We never trust server annotations to lower a level automatically.
- The stored manifest has a hash. A daily check, and a check on each connect,
  compares hashes. If a tool was added, removed or changed (name,
  description, schema, annotations), the changed tools go back to
  `pending_review` and are removed from tool lists until an admin reviews
  the diff. Audit `mcp.tool_list_changed`.
- Tool names are mapped to `mcp.<server_slug>.<sanitized_tool_name>`; the
  original name is kept in the row. Descriptions are stripped of HTML,
  capped at 512 characters, scanned for injection patterns, and shown to
  the admin before approval.
- Page-declared WebMCP metadata, or any tool metadata found in web content,
  is never registered automatically. Only admin-added servers exist.

Call restrictions (v1):

- Server-initiated requests are refused: `sampling/createMessage`,
  `elicitation/create`, `roots/list` and any server-to-client tool call get
  an error response and are audited (`mcp.server_request_refused`). The
  server cannot borrow the platform's model or ask the user for data.
- Tool results are untrusted (§3.5 step 7). Text content is screened and
  masked; image content passes only if the target model accepts images, and
  is capped at 2 MB and formats PNG/JPEG/WebP; embedded resources are not
  auto-fetched from URLs.
- Pagination: `tools/list` follows at most 10 pages at discovery. Tool calls
  that return cursors do not auto-paginate; at most 3 pages or 200 items are
  fetched per call when the tool exposes a cursor and the action is `read`.
- Limits: connect 10 s, call 30 s default (max 120 s), response 256 KB;
  max 200 listed tools per server. A server that fails its health check
  three times in a row is marked `needs_attention` and removed from tool
  lists until fixed. No automatic re-enable.

### 3.7 OpenAPI to tools — generation rules

Input handling:

- Accept OpenAPI **3.0.x and 3.1.x** in JSON or YAML, max 5 MB, max 2,000
  paths. Swagger/OpenAPI 2.0 is rejected in v1 with
  `unsupported_openapi_version` and a message to convert to 3.x. (Conversion
  is listed as a later option.)
- `$ref` resolution is local only (`#/...`), with a depth cap of 20 and cycle
  handling (a cyclic object becomes an open object with a note). **External
  refs are never fetched**; an external ref excludes that operation and the
  preview lists the reason.
- `servers`: at least one server URL is required. Only `https` is accepted.
  Every host must be approved by the admin in the import preview and added
  to the connector's host allowlist. Server variables must be filled with
  admin-entered values. Hosts on loopback, link-local, private ranges or
  metadata endpoints are refused at preview (`host_not_allowed`), because
  the spec is untrusted input.
- Import is always **two-step**: `POST /api/connectors/openapi/preview`
  parses and returns the tool list, classes, hosts, security choices and
  excluded operations with reasons; then `POST .../confirm` creates the
  connector and actions. Nothing is callable after preview only.

Per-operation generation:

| Rule | Value |
|---|---|
| Included | Operations with an `operationId` (or derived `m_<method>_<path>` if missing); `deprecated: true` excluded by default (admin may include) |
| Limit | Max 100 tools per import; extra operations are excluded with reason `limit` |
| Tool name | `<connector_slug>.<slug(operationId)>`, lower snake case `[a-z0-9_]`, max 48 after prefix; collisions get `_2`, `_3` |
| Description | `summary` + `description`, HTML stripped, 512-char cap; parameter descriptions go into schema property descriptions |
| Class | `GET`/`HEAD` → `read`; `PUT`/`PATCH` → `write`; `POST` → `write` by default; `DELETE` → `delete`. Admin may mark a `POST` as `send` or `pay`; only an org owner may reclassify a write to `read`/`allow`, with reason and audit |
| Default level | `read` → `allow`; all other methods → `ask` |
| Input schema | Combine path, query and header parameters (not `Authorization`/`Cookie`/`X-Api-Key` — those come from credentials) plus `requestBody` (JSON only) into one closed object (`additionalProperties: false`). Required list comes from the spec. Keep JSON Schema keywords `type`, `properties`, `required`, `enum`, `items`, `minimum`, `maximum`, `minLength`, `maxLength`, `pattern` (safe-regex check, max 200 chars), `format` (string formats passed as hints), `default`, `description`. Unknown or remote constructs are dropped with a note in the preview |
| Unsupported body types | `multipart/form-data`, `application/x-www-form-urlencoded` and binary bodies are excluded in v1 (reason `unsupported_body`) |
| Security | One scheme per import supported: `apiKey` (header or query), `http` bearer, `http` basic, `oauth2` authorization code. `openIdConnect` and multi-scheme AND requirements exclude the operation with reason `unsupported_security`. OAuth scopes requested are the union of selected operations, shown in preview |
| Server override | Per-operation and path-level `servers` are accepted only if their host is in the approved list; otherwise the operation is excluded |

Runtime:

- The service builds the request only from: approved server URL (template
  filled at import), path with URL-encoded argument values, allowlisted
  query parameters, JSON body matching the schema, and credentials injected
  at egress. The model cannot supply a URL, host header, content type or
  extra header.
- Retries only for `GET`/`HEAD` (idempotent); POST/PUT/PATCH/DELETE never
  auto-retry. Response bodies capped at 256 KB and passed through §3.5
  step 7.
- **Re-import:** uploading a new spec creates a new version. Tools whose
  method, path and input schema hash are unchanged keep their approval
  settings. New or changed tools start `pending_review` with default level;
  removed tools are disabled. Audit `connector.openapi_reimported` with a
  count and hashes, not spec content.

### 3.8 Native connectors — first five

Selection rules: licence compatibility with AGPL-3.0, effort to build and
test, value for regulated teams (including self-hosted and air-gapped use),
and whether the API is stable and documented. All five use our own code
behind the connector interface; client libraries are used only where their
licence is permissive and recorded in `docs/THIRD_PARTY.md`.

| # | Connector | Client / protocol and licence | Auth | Effort | Why in the first five |
|---|---|---|---|---|---|
| 1 | **GitHub** | REST API v3 over HTTPS; optional official SDK (`octokit`/`PyGithub`, MIT) | Personal access token, fine-grained token, or GitHub App installation | Low | Popular list; first-class API; token auth needs no OAuth app; read actions (repos, issues, PRs, search) plus write actions (issue, comment, PR) give a complete read/write test bed; used by many teams |
| 2 | **Slack** | Web API; official `slack_sdk` (MIT) | OAuth 2.0 bot token (user token optional, off by default) | Low | Popular list; official SDK; clear read vs send/delete split matches approval classes; tests unattended "cannot send" rule |
| 3 | **Jira** (Cloud and Data Center) | Atlassian REST API v3 (Cloud) and v2 (Data Center) over HTTPS; small own REST client | Cloud: OAuth 2.0 (3LO) or API token; Data Center: personal access token or basic auth | Medium | Shown in the observed approval demo; supports both cloud and self-hosted Data Center, which fits on-prem customers; creates issues, reads and comments |
| 4 | **Notion** | REST API; official `notion-client` SDK (MIT) | Internal integration token or OAuth 2.0 | Low | Popular list; clean page/database API; official MIT SDK; one clear write action (create/append page) and read/search actions |
| 5 | **Nextcloud** | WebDAV (RFC 4918) and OCS API; no special SDK (own client, HTTP/XML) | App password (basic auth over HTTPS) | Low–Medium | Popular list; self-hosted, AGPL ecosystem, fits air-gapped and sovereign installs; no third-party cloud dependency; file read, list, upload and share operations |

**Deferred, with reason:** Google Drive, Gmail, Google Calendar and Microsoft
365 (Graph) are high-value and on the observed popular list, but need OAuth
app verification, tenant admin consent and restricted-scope review; in an
air-gapped install they also need internet egress. They are planned after
the first five, reusing the OAuth client built for Jira. Confluence (same
vendor as Jira) comes right after Jira.

Each native connector defines read actions with default `allow`,
write/send/delete actions with default `ask`, strict input schemas, and tests
that run against a local mock server (no live third-party account needed in
CI). Example action sets:

- **GitHub:** `repos.get` (read), `issues.list` (read), `issues.get` (read),
  `issues.create` (write), `issues.comment` (write), `pulls.list` (read),
  `pulls.create` (write), `search.code` (read).
- **Slack:** `channels.list` (read), `messages.history` (read),
  `messages.search` (read), `messages.post` (send), `messages.delete` (delete).
- **Jira:** `projects.list` (read), `issues.search` (read), `issues.get`
  (read), `issues.create` (write), `issues.comment` (write),
  `issues.transition` (write).
- **Notion:** `search` (read), `pages.get` (read), `blocks.list` (read),
  `pages.create` (write), `blocks.append` (write).
- **Nextcloud:** `files.list` (read), `files.read` (read), `files.upload`
  (write), `files.create_folder` (write), `files.delete` (delete).

### 3.9 Secret handling

- **Secret store interface:** `put(ref, value)`, `get(ref)`, `delete(ref)`,
  `rotate(ref, value)`. Production uses OpenBao (from `GOAL.md`); a
  development profile uses an encrypted local store. Connector and OAuth
  secrets live only in this store, under
  `vault://connectors/<connector_id>/<credential_id>`.
- **Database stores** only the reference, the credential type, scopes,
  `account_label` (masked, for example `o***@acme.ae`), a fingerprint (first
  8 hex characters of SHA-256 of the secret), status and expiry. The
  fingerprint lets us detect duplicates and show which credential is used
  without revealing it.
- **OAuth flow:** authorization code + PKCE (S256) where the provider
  supports it, `state` stored hashed with a 10-minute lifetime, redirect URI
  fixed to `https://<platform-host>/api/connectors/oauth/callback`. Tokens
  are written to the secret store before the connector is marked connected.
  Access tokens are held in memory only for the duration of a call; refresh
  tokens stay in the store. Refresh happens at least 2 minutes before expiry;
  a failed refresh marks the credential `expired` and alerts the owner in
  the UI.
- **API key / bearer / basic:** entered in a write-only field, sent to the
  server once, stored in the secret store, never returned by any API. The
  read API returns `status`, `account_label`, `scopes`, `fingerprint` and
  `last_used_at` only. The UI shows "Replace key" instead of the current key.
- **Never to the model:** credentials are not in tool schemas, prompts, tool
  results or approval previews. A tool argument that matches a known
  credential fingerprint of the connector is redacted from the preview and
  rejected if it appears verbatim in a call (`secret_in_arguments`).
- **Logs and errors:** structured logging has a redaction filter for
  `Authorization`, `Cookie`, `Set-Cookie`, `X-Api-Key` and any query
  parameter whose name contains `key`, `token`, `secret`, `password` or
  `signature`. Outbound error bodies are not logged at info level and never
  forwarded to the model.
- **Rotation and revocation:** an admin with `connectors.manage` can rotate a
  workspace credential; a user can replace their own. Disconnect, user ban
  (guardrails SPEC), user deletion and workspace deletion revoke tokens at
  the store; for OAuth providers we also call the provider's revoke endpoint
  when one is documented, best effort (audited if it fails). On credential
  revoke, the credential row is marked `revoked` and all its pending
  approvals are cancelled.
- **Least privilege:** each connector requests the smallest documented
  scope set for the enabled actions; when an admin disables an action, the
  UI notes if the granted scope is now broader than needed and suggests
  reconnecting. Extra user tokens (for example Slack user tokens) are off by
  default.

### 3.10 Permission-respecting access

This section is our design choice (`Rebuild`); see §2.6 for what public pages
do and do not say.

- **Per-user mode (default for user data systems):** each user connects their
  own account. Tool calls run with that user's credential, so the source
  system applies its own permissions. We never call the source with another
  user's credential. Results that the source refuses appear as
  `connector_source_error` with status only.
- **Workspace service mode (for shared systems):** an admin connects one
  account for the workspace (for example a shared service desk or a project
  mailbox). Every member who has the connector permission in that workspace
  can use its actions. The connect screen states clearly that the model acts
  as the service account, and the owner must confirm it. Use is limited to
  the workspace where the connector is configured.
- **No cross-user reuse:** a credential belongs to one owner (`workspace` or
  `user_id`). The executor checks `owner == acting_user` for per-user mode
  on every call. Cache keys for tool results include the credential owner.
- **No ambient admin authority:** an admin cannot use another member's
  per-user credential. Support/impersonation-style access is not in v1.
- **Approval previews** show masked arguments only; the approver sees
  connector, action, target identifiers that are not PII, and masked text.
  If the approver cannot see the underlying data in the source (for example
  per-user mode where the approver is a workspace admin), the approval card
  says "You may not have access to this item at the source".
- **Knowledge/retrieval sync (Phase 3b):** when connector content is indexed
  for search or knowledge, each item stores a source ACL snapshot (user and
  group ids) from the acting user's credential, and retrieval filters by the
  acting user using that snapshot. If the source cannot supply ACLs, the
  connector is not indexed; its read tools stay on-demand under the user's
  credential. Re-index runs refresh ACLs; an ACL removal removes the item
  from retrieval in the same run. This is our answer to "the user sees only
  what they could see at the source", and it is **not** verified as NodeShift
  behaviour.

### 3.11 API surface (platform API, session or API key)

| Method and path | Permission | Purpose |
|---|---|---|
| `GET /api/connectors` | `connectors.view` | List configured connectors, status, credential state (no secrets) |
| `POST /api/connectors` | `connectors.manage` | Add a native connector to a workspace |
| `POST /api/connectors/{id}/connect` | acting user (per-user) or `connectors.manage` (service) | Start auth: returns provider URL (OAuth) or accepts key fields (write-only) |
| `POST /api/connectors/{id}/disconnect` | owner or `connectors.manage` | Revoke and mark disconnected |
| `GET /api/connectors/{id}/actions` | `connectors.view` | List actions with class, default and effective levels |
| `PUT /api/connectors/{id}/actions/{action_key}` | `connectors.manage` | Change level (stricter freely; looser rules §3.4); audited |
| `GET /api/connectors/{id}/calls` | `audit.view` | Call metadata for a connector (no args or results) |
| `GET /api/approvals?status=pending` | `connector.approve` or own requests | Pending approvals |
| `POST /api/approvals/{id}/decide` | `connector.approve` or own request | `{decision: "approve" \| "deny"}` |
| `GET/POST/PATCH/DELETE /api/mcp-servers` | `connectors.manage` | Manage MCP servers |
| `POST /api/mcp-servers/{id}/discover` | `connectors.manage` | Re-run discovery; returns preview with changes |
| `POST /api/mcp-servers/{id}/tools/confirm` | `connectors.manage` | Confirm tool preview / review changed tools |
| `POST /api/connectors/openapi/preview` | `connectors.manage` | Upload spec; returns tools, classes, hosts, exclusions |
| `POST /api/connectors/openapi/confirm` | `connectors.manage` | Create connector from a preview id |
| `PUT /api/connectors/{id}/credentials/rotate` | owner or `connectors.manage` | Replace a secret |

Errors use the standard `{error: {code, message}}` shape. Bulk list endpoints
paginate with a cursor; limits are enforced server-side.

### 3.12 Audit events

Base schema and categories follow `admin-rbac-audit.md` §3.7. Event fields
include `actor`, `workspace_id`, `target {type, id}`, `decision`,
`reason_code`, `request_id`, `prev_hash`, `hash`. Connector events never
contain arguments, results, credentials, tokens, headers or URLs with query
strings.

| Category | Action | Extra fields (safe) |
|---|---|---|
| `connectors` | `connected`, `disconnected`, `credential_rotated`, `credential_expired`, `auth_failed`, `reconnect_required`, `action_changed`, `action_blocked`, `called`, `call_failed`, `openapi_imported`, `openapi_reimported`, `mcp_server_added`, `mcp_server_removed`, `mcp_tool_list_changed`, `mcp_server_request_refused` | `connector_id`, `kind`, `action_key`, `tool_name`, `class`, `old_level`, `new_level`, `credential_mode`, `args_sha256`, `args_keys[]`, `result_sha256`, `result_bytes`, `duration_ms`, `http_status` (number only), `trigger`, `server_id` |
| `approvals` | `requested`, `approved`, `denied`, `expired`, `cancelled`, `args_changed` | `approval_id`, `connector_id`, `action_key`, `args_sha256`, `expires_at`, `decided_by`, `latency_ms` |

- Change history for a connector is the filtered audit stream for that
  connector (`connectors.*` + `approvals.*`), matching the observed
  "Change history" panel.
- A call from an unattended trigger records `trigger` and the approval id; a
  missing approval for a send/delete/pay class is impossible by constraint
  and raises a server error plus `call_failed`.
- Customer SIEM export sees the same events (admin SPEC §3.8).

### 3.13 Failure modes

| Case | Behaviour |
|---|---|
| Credential secret missing from store | Connector marked `needs_attention`; calls return `connector_auth_failed`; admin alerted; no retry loop. |
| OAuth state invalid, reused or expired | Callback returns `400 oauth_state_invalid`; no credential stored; logged without token values. |
| OAuth provider returns no refresh token | Connection allowed only if expiry is within session rules; UI warns "reconnect will be needed"; credential marked `expired` at expiry. |
| Source returns 401/403 | Credential marked `expired`/`needs_attention`; model gets `connector_auth_failed`; owner notified; pending approvals for it cancelled. |
| Source returns 429 | Idempotent read retries once after `Retry-After` (≤10 s); else `connector_rate_limited`; not audited as failure detail beyond status. |
| Source timeout | 30 s default; return `connector_timeout`; no auto-retry for non-idempotent actions. |
| Source response larger than 256 KB | Read stops at 256 KB; result marked `truncated: true`; no unbounded memory use. |
| Egress host not on allowlist or resolves to blocked IP | Request never sent; `connector_source_error` with `egress_blocked`; audit `call_failed`. |
| Tool arguments fail schema validation | Nothing sent; tool error lists field names only. |
| Approval arguments differ from approved hash | No execution; old approval marked `args_changed`; new approval requested. |
| Two approvers click at once | First decision wins (conditional update); second gets `409 already_decided`. |
| Approver lacks permission | `403 permission_denied`; audit `access.denied` (admin SPEC). |
| MCP server changes a tool after approval | Changed tools return to `pending_review`, removed from tool lists until reviewed; other tools stay. |
| MCP server sends a sampling or elicitation request | Refused with JSON-RPC error; audit `mcp.server_request_refused`; connection stays. |
| MCP stdio command not in allowlist | Server cannot be created (`400 stdio_command_not_allowed`). |
| OpenAPI spec has external `$ref` or non-HTTPS/private server | Preview succeeds with those operations or hosts excluded and reasons shown; nothing enabled for them. |
| OpenAPI import of Swagger 2.0 | `400 unsupported_openapi_version`; nothing created. |
| Re-import removes an action that has pending approvals | Approvals cancelled; audit `approvals.cancelled`. |
| Secret store unavailable | Connector calls fail closed (`connector_unavailable`); connect/rotate fails with `503 secret_store_unavailable`; no plaintext fallback. |
| Prompt-injection text inside a tool result | Withheld by the guardrail screen; model told the result was withheld; audit `guardrail.blocked` (source `tool_result`). |

## 4. Edge cases (design decisions)

| Case | Decision |
|---|---|
| Two connectors of the same app in one workspace (for example two Jira sites) | Allowed; each has its own `connector_id`, display name and egress hosts. Tool names get the connector slug; collisions get `_2`. |
| One user connects two GitHub accounts | Allowed per connector; the acting credential is chosen per connector, not per call. The UI shows the masked account label on the approval card. |
| Tool call arrives after the connector was disabled | Rejected `tool_not_available`; the running chat refreshes its tool list at the next turn. |
| Approval requested, then the connector's action level is raised to `block` | Pending approval is cancelled when the call would now be blocked; the model is told the action is blocked. |
| Actor deleted or banned with a pending approval | Pending approvals for that actor expire/cancel; tokens revoked. |
| Model proposes the same denied action again in the same turn | Rejected with `denied_by_user`; no new approval card until the user writes a new message. |
| Read tool returns many records (for example 100 issues) | Connector defaults to a page limit in the schema (≤50 records, ≤128 KB); truncation noted. Pagination is a separate explicit tool call only when the action defines it. |
| Connector result contains PII already in the chat's placeholder map | Replaced with the same placeholder; restored once in the final answer. |
| Connector result contains new PII not seen before | New placeholder added to the chat map; anonymization rules from P1 apply. |
| Native connector's manifest changes a schema at upgrade | Changed actions go to `pending_review` like MCP/OpenAPI changes; admin reviews the schema diff. |
| API key pasted into chat as a tool argument | Redacted in the approval preview and rejected by `secret_in_arguments` if it equals the stored credential; never propagated to a known-host third party. |
| OpenAPI tool name collides with a native tool | Prefixes differ (`jira.` for native and OpenAPI uses its connector slug, which is unique per workspace); collision suffix `_2` applies if still equal. |
| Workspace service connector in a second workspace | Not shared; each workspace adds its own connector and credential. |
| `DELETE` action called from a schedule trigger | Forced to `ask`; waits for a human approver; if nobody approves within the timeout, expires without execution. |
| MCP server unreachable during discovery | Server stays `needs_attention`, old approved tools stay listed only if the last health check was less than 24 h ago; otherwise removed from tool lists until a successful discovery. |

## 5. Test cases (≥10)

Tags: `O` = uses an observed public example, `D` = derived from an observed
sample or our design.

| # | Tag | Setup / Input | Expected |
|---|---|---|---|
| T01 | O | Jira connector with `issues.create` at `ask`, user asks the AI to create issue in project OPS, title "Renew the supplier contract"; user clicks Approve. | Approval card shows project, title and masked preview; nothing sent before Approve; after Approve one Jira call runs; result returns key/URL; audit has `approvals.requested`, `approvals.approved`, `connectors.called` with `args_sha256`, no argument text. |
| T02 | O | Same setup; user clicks Deny. | No Jira API call is made; model is told `User denied this action.`; `approvals.denied` + `connector` call row not created; repeating the same call in the same turn returns `denied_by_user` without a new card. |
| T03 | O | Org minimum `Ask before changes`; workspace admin tries to set Gmail `Send an email` to `Allow`. | Rejected `409 below_org_minimum`; setting unchanged. Org owner can lower the org minimum, and the change is audited and shown in change history. |
| T04 | O | Connector action `Delete an email` set to `Block`; inspect the tool list sent to the model. | The blocked action is absent from the tool list; a forced call returns `connector.action_blocked`; audit `connectors.action_blocked`; no source call. |
| T05 | D | Schedule-triggered agent calls Slack `messages.post` while the connector preset is `Never ask`; no human approves. | Effective level is forced to `ask`; no message is posted; approval expires after the timeout and is audited `approvals.expired`; agent run reports "waiting for approval" then stops. |
| T06 | O | Add an MCP server with tools `search` (`readOnlyHint: true`) and `delete_file` (`destructiveHint: true`); confirm in preview; then the server changes `search`'s description. | Before confirm, nothing is callable. After confirm, `search` is `read`/`allow` and `delete_file` is `delete`/`ask`. After the change, `search` returns to `pending_review`, leaves the tool list, audit `mcp.tool_list_changed`; `delete_file` stays. |
| T07 | D | MCP server sends `sampling/createMessage`, and returns a tool result containing an injection sentence. | Server request is refused with an error and audited `mcp.server_request_refused`; the injection result is withheld by the guardrail screen, the model sees "withheld", audit `guardrail.blocked` with source `tool_result`. |
| T08 | O | Import an OpenAPI 3.0 spec with `GET /projects`, `POST /issues`, `DELETE /issues/{id}`, a deprecated operation, a multipart operation, and an external `$ref`; preview then confirm. | Preview lists `read`/`allow` for GET, `write`/`ask` for POST, `delete`/`ask` for DELETE; deprecated, multipart and external-ref operations are excluded with reasons; nothing callable before confirm; confirm creates tools with closed input schemas. |
| T09 | D | OpenAPI specs with `http://` server, server `https://localhost`, `https://169.254.169.254`, and `https://api.example.ae` not yet approved; then an approved HTTPS host. | First three are refused at preview (`host_not_allowed`); the approved host imports; a runtime attempt to use a host outside the allowlist is blocked by the egress proxy and audited `call_failed` with `egress_blocked`. |
| T10 | D | Imported tool `get_issue` with path param `{id}`; call with `id = "../admin"`, then with an extra field `url: "https://evil.example"`. | Path value is URL-encoded (no traversal); extra field is rejected by schema validation (`invalid_arguments`); no request leaves the platform for the second case. |
| T11 | D | Approval is shown for `issues.create` with title A; the pending call state is changed to title B before the approver clicks Approve. | Execution is refused (`approval_args_changed`); old approval marked `args_changed`; a fresh approval card is shown for title B; no Jira call with either title yet. |
| T12 | D | Approval requested with a 15-minute timeout; no decision; another test: two approvers decide at the same moment. | After timeout, status `expired`, nothing sent, `approvals.expired` audited. Concurrent decisions: exactly one wins, the other gets `409 already_decided`; only one execution can happen. |
| T13 | D | Connect a connector with an API key; call `GET /api/connectors`, `GET /api/connectors/{id}/actions`, and read the logs and audit rows. | Responses show `status`, masked `account_label`, `fingerprint`, `scopes`; no secret anywhere (API, logs, audit, preview); the key appears only in the outbound Authorization header. Passing the key as a tool argument returns `secret_in_arguments`. |
| T14 | D | OAuth credential refresh fails (provider returns `invalid_grant`); user then tries a tool call twice. | First call returns `connector_auth_failed`; credential marked `expired`; owner sees a reconnect notice; pending approvals cancelled; second call fails without a refresh storm (at most one refresh attempt per call). |
| T15 | O | Per-user mode: Layla's GitHub token cannot see repo `acme/secret`; Omar's account can. Each asks the AI to list its issues. | Layla's call returns source 404 mapped to "not found or no access" (status only, no source body); Omar's call succeeds; Omar's credential is never used for Layla; result cache keys differ by owner. |
| T16 | O | Ban a user who has connector credentials and a pending approval. | Tokens revoked at the store; connector shows `revoked`; pending approval cancelled; next call fails `connector_auth_failed`; audit shows ban event (admin SPEC). |
| T17 | D | Tool returns a 2 MB JSON body and 100 items; another returns 500 KB of text; a third times out. | Bodies cut at 256 KB and results capped at 128 KB/token limit with `truncated: true`; timeout returns `connector_timeout` after the configured timeout with no auto-retry for the non-idempotent action; all three write `connectors.call_failed` or `connectors.called` with bytes/latency only. |
| T18 | O | Re-import the OpenAPI spec with `POST /issues` unchanged and `GET /projects` gaining a new required query parameter. | `POST /issues` keeps its approval level; `GET /projects` moves to `pending_review` and leaves the tool list until confirmed; `connector.openapi_reimported` records counts and hashes; pending approvals for removed actions are cancelled. |
| T19 | O | Inspect the built-in native connectors GitHub, Slack, Jira, Notion and Nextcloud. | Each manifest passes validation; read actions default `allow`; write/send/delete default `ask`; each has an egress host allowlist; mock-server tests pass for every listed action; none requires a live third-party account. |

Each test must also assert: no credential, token, source error body,
argument value or result text appears in audit rows, logs, SIEM output or
approval previews (previews are masked); every call checks `authorize()` and
the effective approval level; blocked tools never reach the model; and audit
rows are append-only (admin SPEC).

## 6. Open questions for Phase 2 / Phase 3

- Do we ship `slack_sdk`, `PyGithub` and `notion-client` as dependencies, or
  write thin REST clients for all five natives to keep the dependency list
  small? Proposal: use the official SDKs for Slack and Notion, thin REST for
  GitHub, Jira and Nextcloud; record every library in `docs/THIRD_PARTY.md`.
- Should a workspace service connector be allowed for read actions only in
  v1? Proposal: allow all classes with explicit owner confirmation; revisit
  after user testing.
- Should the approval timeout be 15 minutes for chat and longer (for example
  24 hours) for agent runs? Proposal: org setting with different defaults
  for interactive (15 min) and unattended (4 h, max 24 h) requests; keep one
  table field.
- Do we need a dedicated "tool gateway" service, or can the connector service
  run inside the existing gateway process for the MVP? Proposal: separate
  Python package (`services/connectors`) with its own worker so egress and
  stdio sidecars are isolated; measure before splitting into a new deployable.
- Stdio MCP servers in Docker Compose: one sidecar per server or one
  supervisor container? Proposal: one supervisor container that spawns
  allowlisted servers under a restricted user, with a network policy that
  only allows their hosts.
- How many OpenAPI tools before the model tool list becomes too long?
  Proposal: cap 100 per import and 128 tools per request; if more are
  available, the chat uses a tool-search step (planned with the agents
  SPEC, P6).
- Should approval decisions be possible from mobile push notifications?
  Proposal: push is Phase 4; the PWA approval page works first.
- Exact list of connector-specific permissions for the admin role model
  (`connectors.view`, `connectors.manage`, `connector.approve`): add them to
  the API SPEC (P9) and the admin console matrix.
- When connector content is indexed for knowledge (Phase 3b), do we store
  ACL snapshots per item or query the source at retrieval time? Proposal:
  snapshots first; source-time check only if a connector supports fast
  permission lookups.

## 7. Evidence log

| Claim | Source | Tag |
|---|---|---|
| Headline `3,000+ tools. One set of guardrails.`; sub-line naming Google Workspace, Microsoft 365, Slack, Jira, GitHub; hero demo `NodeShift wants to create a Jira issue` → `Deny`/`Approve` → `Issue OPS-142 created and logged` with `Project OPS`, `Renew the supplier contract`; `3,380` search and `All` filter; 21 category names with counts summing to 3,380; 24 popular names; category sample entries and `See all` links; closing line about any HTTP API, OpenAPI spec or MCP server | uae/connectors page; REA accessibility evidence `ev_aebaa0be…` for most labels; hero demo fields (`Deny`, `Project OPS`, `Renew the supplier contract`, `OPS-142`) in HTML fetch only | AI-RE / REA |
| Connectors area: 4 features (3,000+ connectors; MCP servers; custom APIs; approval controls: asks before writes or deletes); Confluence Data Center | uae/platform page | AI-RE |
| FAQ: connects to 3,000+ connectors incl. Notion, HubSpot, Zendesk, Salesforce plus MCP servers and custom APIs; "any API, any MCP server"; people only see what their role allows; "NodeShift only reaches the sources you connect"; approvals for each connector and action; outside triggers cannot send, post, delete or pay; every approval and change in connected systems goes to the audit trail; `3,000+` repeated on several country pages | llms-full.txt | AI-RE |
| Approval presets and per-action Allow/Ask/Block, org minimum, blocked action removed from toolset, ask flow, unattended trigger rule | guardrails-probes.md (P2) using the uae/security page | AI-RE / REA |
| Public bundle: Vite + Astro, 20 scripts observed/parsed, 0 parse failures, 150,259 AST nodes, completeness `partial` (alias budget 512), inferences Vite (medium), astro-island and `$enabled_feature_flags` (low), 1 endpoint `/api/analytics`, 0 routes, 1 low-confidence route pattern `/blog` (6 occurrences), no connector/MCP/OAuth/OpenAPI/approval logic | REA `analyze-web-bundle` evidence `ev_773cfe42…`, view `ev_8cf98495…` | REA |
| Page capture: 3,573 DOM nodes, 2,030 accessibility nodes, 20 scripts, 47 resources, 0 console events, 0 network requests (1,500 ms window); components `ConnectorHub` and `ConnectorsPage`, Astro island props `{region, suffix, slug}`, `Directory-list`; site search meta hint `/.well-known/search` | REA `inspect-web-page` evidence `ev_aebaa0be…`, view `ev_0ecbdb83…`; HTML fetch | REA |
| Connector interface, data model, effective approval computation, execution pipeline, MCP client rules, OpenAPI generation rules, first five native connectors, secret handling, permission-respecting access, API surface, audit events, failure modes, edge cases, tests T01–T19 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
