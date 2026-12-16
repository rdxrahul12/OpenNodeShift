# SPEC — Admin, roles, audit, budgets and white-label

Status: **Draft v0.1** (Phase 1, prompt P4). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's admin console, workspaces, roles,
   model governance, usage and budgets, audit and SIEM export, white-label and
   mobile admin, taken from public pages and from REA website analysis.
   Written in our words. No NodeShift code, page copy, or assets are copied.
2. **Our spec** (OpenNodeShift): our role and permission model, usage and
   budget rules, audit event schema, SIEM export formats, white-label settings
   and retention, with failure modes and test cases. Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE` + `REA`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries. The public
client code of the admin page has no admin, audit or SIEM logic (`REA`), so
functional behaviour comes from public pages (`AI-RE`). Everything we will
build is our own design (`Rebuild`).

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/admin> | Public page text (`AI-RE`) + REA browser evidence (`REA`) | 2026-12-16 | Main behaviour facts: dashboard demo, workspaces, roles, model governance, budgets, audit/SIEM, white-label, mobile |
| <https://nodeshift.com/uae/platform> | Public page text (`AI-RE`) | 2026-12-16 | Admin & analytics area (8 features) |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | FAQ: audit trail, roles, retention, SIEM names incl. ArcSight, 30-day deletion at exit, compliance rows |
| `research/specs/guardrails-probes.md` | our earlier SPEC | 2026-12-16 | SSO, domain verification, ban, Access Matrix, audit base schema |
| `research/specs/model-gateway.md` | our earlier SPEC | 2026-12-16 | Usage metering source, model allowlist and kill switch |

REA evidence (local temp bundles, not committed; page text belongs to a third
party and is not copied here):

- `analyze-web-bundle` on `https://nodeshift.com/uae/admin`, headless Chrome 158
  over loopback CDP, allowed origin `https://nodeshift.com`.
  Parent evidence id `ev_188cb40de677feefe6de24738a78c142625125a86876fe289e2d752b80c3ce60`;
  summary view evidence id `ev_fadec359245d86f35ee11ccf8ac4568b29c716f4bae96f77b82cbc4f63eaa338`.
- `inspect-web-page` on the same page, with accessibility text.
  Parent evidence id `ev_71ba02d228dc145f51e709553598462de045072011896a0319680620492972b3`;
  summary view evidence id `ev_4e257a81e04b7cfb9a2e4b3fbafa1867630a22950d8fe8e0b51e6f38ae2ed1ed`.

REA findings `[REA]`:

- The admin page runs **Vite + Astro**. 21 scripts seen, 21 parsed, 0 parse
  failures, 162,453 AST nodes. Inferences: `Vite` (medium confidence),
  `astro-island` (low, unverified network receiver), `$enabled_feature_flags`
  (low, PostHog key-value read). 0 routes and 1 endpoint found: `/api/analytics`
  (a fetch call). 6 low-confidence route strings (for example `/blog`).
- The public bundle has **no** audit, SIEM, SSO, RBAC/roles, usage, budget or
  white-label endpoint or logic. Static analysis does not execute JavaScript.
  The backend is not observed.
- Page capture: 2,143 DOM nodes, 972 accessibility nodes, 21 scripts,
  37 resources, 0 console events, 0 network requests during the window.
- The page HTML contains the demo component name `AdminDash`. It is a
  marketing demo block; it does not show real admin logic.
- Key page text confirmed in the captured accessibility text: the headline and
  dashboard figures (`1,018`, `84.2M`, `$6,410`, `64% of budget`,
  `Cost by workspace`, `Top users`, `Spike`), white-label names (`Emerald`,
  `Sand`, `Crimson`, `White-label it`), people block labels (`A workspace per
  team or client`, `Auto-join by email domain`, `SSO with group mapping`,
  `Ban a user everywhere at once`), `40+ permission families`,
  `Delegate admin jobs`, model governance lines (`Turn models on or off, per
  workspace`, `Bring your own models and keys`, `Set the default models`,
  `Decide what Auto mode may do`, `Auto mode may`), usage lines (`Spend by
  model, user and workspace`, `Spike alerts for users and agents`,
  `Caps with alerts at 80 to 100%`, `Rate limits per key, user or workspace`),
  audit labels (`590`, `16 categories`, `Sign-ins`, `Personal-data rules`,
  formats `LEEF`, `CEF`, `JSON`, transports `Syslog over TLS`, `Mutual TLS`,
  `QRadar`, `Splunk`, `Wazuh`, `Never sent`, `Message text`, `Credentials`,
  `Search queries`, `Audited CSV export`), white-label line `Your name, colors,
  logo and CSS`, `Branded presentations`, `Skill catalog`,
  `Administer on the go`, `from your phone`, `Personal`.
- Some labels appear only in the page HTML fetch, not in the accessibility
  capture: `Hidden in Finance`, `llama-3-70b`, `Web search`, `Deep Research`,
  `Images`, `Documents`, `Presentations`, `HTML pages`, `Asks first`,
  `Alerts at 80`, `80% alert sent`, `Each member Weekly`, `Agents Monthly`,
  `Finance reviewer`, `Data retention`, `90 days`, `Light`, `Dark`,
  `Connector approvals`, `At least: Ask before changes`,
  `Never remember Client account numbers`, and the sample member names. The
  page says `1,240 in 9 workspaces`; the accessibility capture confirms the
  numbers around it.

Not in scope: NodeShift binaries, private APIs, logged-in areas, and any
non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 Console overview (dashboard demo) `[AI-RE]` `[REA]`

The page shows an admin dashboard mock titled `Admin · User Analytics` for a
`Last 30 days` range:

| Tile | Sample value |
|---|---|
| Users | `3`; `1,240 in 9 workspaces` |
| Active users | `1,018`, `+8% vs last period` |
| Tokens | `84.2M`, `+12% vs last period` |
| Cost | `$6,410`, `64% of budget` |

- Chart: `Tokens per day` (Thu to Wed).
- `Cost by workspace`: Finance 34%, Legal 22%, Operations 18%, Client · Atlas
  14%, Other 12%.
- `Top users`: `omar.h $412 Spike ×3.1`, `Agent · Weekly report $298
  Spike ×2.4`, `fatima.m $260`.
- Theme switcher: `White-label it` with sample theme names (`NodeShift`,
  `Emerald`, `Sand`, `Crimson`).

### 2.2 Workspaces, members and people controls `[AI-RE]` `[REA]`

- A workspace per team or client, plus a **private** workspace for each person.
- `Members · Acme` sample: tabs or groups `Finance`, `Legal`, `Client ·
  Atlas`, `Personal`. Members list sample:

  | Member | Workspaces | Role |
  |---|---|---|
  | Layla Haddad | Finance · Legal | Admin |
  | Omar Khalil | Finance | Collaborator |
  | Sara Mansour | Finance · Client · Atlas | Finance reviewer |

- `Invite` button.
- `Auto-join by email domain`: `Anyone with an @acme.ae email`.
- `SSO with group mapping`.
- `Ban a user everywhere at once`; the panel text says ban signs them out
  everywhere and **stops their automations**.
- `Data retention`: sample control shows `Chats and files are kept for 90
  days` with a `90 days` value.
- Platform page (Admin & analytics): "A workspace per team or client, plus a
  private one for each person."
- `llms-full.txt` compliance rows: each workspace has its own documents and
  permissions; single sign-on with the identity provider; roles across 40+
  permission areas; one action removes a user everywhere.

### 2.3 Roles and permissions `[AI-RE]` `[REA]`

- Built-in roles: `Admin`, `Collaborator`, plus `unlimited custom roles`.
- `40+ permission families`.
- Line: "Delegate admin jobs, not ownership."
- Matrix shown with role columns `Admin`, `Collaborator`, `Finance reviewer`.
  Eight permission-family rows are named in the demo: `Models`, `Connectors`,
  `Knowledge`, `Automations`, `Analytics`, `API keys`, `SIEM`, `Code`. The page
  does not list the other families.
- Platform page: "Custom roles across more than 40 permission families."
- `llms-full.txt` FAQ: role-based access control maps to the organisation;
  people only see the models, documents and data their role allows. Another
  row says "roles across 40+ permission areas".
- The security page (P2 SPEC) adds a custom-role editor and an **Access
  Matrix**, SSO group→role mapping, and `Require SSO`.

### 2.4 Model governance `[AI-RE]` `[REA]`

Four controls listed on the admin page:

1. Turn models on or off, per workspace.
2. Bring your own models and keys.
3. Set the default models.
4. Decide what Auto mode may do.

Model panel sample (organisation view):

| Item | Sample value |
|---|---|
| `Claude` | `Default for chat` |
| `ChatGPT` | `All workspaces` |
| `Gemini` | `All workspaces` |
| `DeepSeek` | `Hidden in Finance` |
| `llama-3-70b` | `Your self-hosted endpoint`, status `Healthy` |

- `Auto mode may`: `Web search`, `Deep Research`, `Images`, `Documents`,
  `Presentations`, `HTML pages`. The label `Asks first` is also shown next to
  this panel; its meaning is not clear from the page.
- Platform page: "Choose the models, the defaults and what Auto mode may do."
- `llms-full.txt`: admins can switch any model off, and the gateway has a kill
  switch; the admin console lists the models enabled for each workspace,
  including your own.

### 2.5 Usage, cost, budgets and limits `[AI-RE]` `[REA]`

Page features listed:

- Spend by model, user and workspace (User Analytics).
- Spike alerts for users and agents.
- Caps with alerts at 80 to 100%.
- Rate limits per key, user or workspace.
- Section title: `Budgets and limits`, with `Alerts at 80 · 90 · 95 · 100%`.

Budget panel samples:

| Scope | Period and metric | Sample state |
|---|---|---|
| Finance workspace | monthly, USD | `$1,640 of $2,000`; bar with `80%` and `100%` marks; `80% alert sent` |
| Organization | Yearly · USD | `64%` |
| Each member | Weekly · tokens | `45%` |
| Agents | Monthly · USD | `30%` |

- `Spend by model`: Claude `$2.1k`, ChatGPT `$1.6k`, Gemini `$0.9k`.
- FAQ: yes, token or dollar limits for the organisation, each workspace, each
  member and agents, with alerts.
- FAQ: User Analytics breaks spend down by user and workspace for chargeback.
- Platform page: "Token and USD caps, with alerts at 80, 90, 95 and 100%."

### 2.6 Audit trail and SIEM export `[AI-RE]` `[REA]`

- Headline: `590 audit actions in 16 categories`. Only 9 category names are
  shown on the page: `Sign-ins`, `Access`, `Files`, `Permissions`, `API keys`,
  `Settings`, `Automations`, `Guardrails`, `Personal-data rules`.
- Formats: `LEEF`, `CEF`, `JSON`.
- Transport: `Syslog`, `Syslog over TLS`, `Mutual TLS`, `HTTPS`.
- Destination: `IBM QRadar`, `Splunk`, `Wazuh`, `Any collector`, then `Your
  SIEM`. The admin page lists QRadar, Splunk, Wazuh and any collector;
  `llms-full.txt` adds `ArcSight` in several rows (for example the compliance
  and comparison assets).
- `Never sent`: `Message text`, `Credentials`, `Search queries`.
- `Routed per organization`.
- `Certificate and lost-event alerts`.
- `Audited CSV export`.
- Text under the audit block: supports SOC 2 and ISO 27001 (their claim about
  the product; we make no such claim).
- Platform page: `590 audit actions`, streamed to QRadar, Splunk, Wazuh and
  more.
- `llms-full.txt` FAQ: every guardrail block or flag, every approval and every
  change an agent makes in connected systems goes into an **append-only** audit
  trail that admins can search. Export audit packs for internal reviews or
  regulators, or stream events to the SIEM in real time. Conversations are
  kept as long as the retention setting allows.
- `llms-full.txt` compliance rows: 590 audited actions; audit packs for any
  period; events logged against a named user; guardrail blocks, sign-ins and
  policy changes stream to the SIEM as they happen.

### 2.7 White-label, skills, policies and memory rules `[AI-RE]` `[REA]`

- `Make it yours`: `Light`, `Dark`, `White-label`.
- White-label items: `Your name, colors, logo and CSS`.
- `Branded presentations`: every AI deck uses the organisation template.
- `Skill catalog`: approved skills, one click to install.
- `Connector approvals`: at least `Ask before changes` (organisation minimum,
  matching the guardrails SPEC).
- `Approval and memory rules`: set once for everyone; example `Never remember
  Client account numbers`.
- Platform page: "White-label: Your name, colors, logos and branded
  presentations."

### 2.8 Mobile admin `[AI-RE]` `[REA]`

- "Administer on the go. Members, models, SSO, usage and limits, from your
  phone."
- Phone mock navigation: `Organization settings`, `Members`, `Roles`, `Models`,
  `SSO`, `Usage`, `User analytics`, `Limits`, `SIEM`.
- Platform page: "Members, models, SSO, usage and limits from the mobile app."

### 2.9 Retention and data exit `[AI-RE]` `[REA]`

- Admin page: sample `Data retention` control with `90 days` for chats and
  files.
- `llms-full.txt`: conversations are kept for as long as the retention setting
  allows. Retention periods are set by the customer. On your own servers,
  records sit in databases you control. On exit, NodeShift returns or deletes
  customer data within 30 days (their standard agreement).
- Guardrails SPEC: exports leave out message text; views of another person's
  messages are audited.

### 2.10 What the public pages do not say (unknowns)

- The full list of 40+ permission families (only 8 are named) and which
  permissions each built-in role has by default.
- What the cells in the sample role matrix show (ticks, partial, empty), and
  what `Code` covers.
- The full list of 16 audit categories and 590 audit action names.
- What "Delegate admin jobs, not ownership" allows in practice.
- How audit packs are produced (format, manifest, signature) and how long the
  audit trail is kept by default.
- Whether the append-only audit trail is tamper-evident (hash chain, WORM
  storage) or simply append-only by policy.
- How SIEM delivery handles retries, duplicates and order; what a "lost-event
  alert" checks; where certificate alerts are sent.
- Whether CSV export of audit data is itself audited (the page calls it an
  "audited CSV export").
- Budget enforcement: whether the 100% threshold only alerts or blocks
  requests; how periods reset; how tokens are counted for unpriced models.
- How spike detection is calculated (baseline window, multiplier, minimum
  spend).
- How rate limits are set and enforced, and whether they are separate from
  budgets.
- What `Asks first` next to Auto mode means; how Auto mode actions are limited
  per workspace.
- How auto-join by email domain interacts with domain verification and SSO.
- Whether private workspaces can be shared or seen by admins.
- What a skill in the skill catalog is and who approves it.
- Scope of custom CSS in white-label, and whether security notices can be
  changed.
- Which admin actions are available on mobile versus web.
- Default retention values and minimum/maximum retention windows.
- How usage data and audit logs are removed on user deletion or ban.

## 3. OUR spec (OpenNodeShift) — all `[Rebuild]`

### 3.1 Goals and non-goals

Goals:

- One administration service that owns organisations, workspaces, members,
  roles, invites, domains, retention, budgets, branding and audit export.
- A small, extensible permission model with central checks on every API call.
- An append-only, tamper-evident audit log with a stable schema. No raw PII in
  audit, logs, metering or exports.
- Usage and cost views by model, user, workspace and agent, with spike
  detection and budgets that alert at 80/90/95/100% and can stop spend.
- SIEM export in JSON, CEF and LEEF over syslog/TLS or HTTPS, with delivery
  alerts.
- White-label settings for name, colours, logo and presentation template.
- Retention rules that are enforced by a job and audited.

Non-goals for Phase 2 MVP: parity with 590 audit actions or 40+ permission
families, a skill marketplace, mobile apps (the admin web UI is responsive
first), and custom raw CSS.

### 3.2 Components and interfaces

The `admin` service runs beside the gateway, detection and policy services.
It owns the tables below and exposes the admin API behind login and RBAC. The
existing `authorize(actor, action, resource)` function is the only place that
decides access; UI menus and the Access Matrix are built from the same
permission table.

Admin API (selected; full REST surface in `api.md`, P9):

- `GET/POST /api/workspaces`, `GET/PATCH/DELETE /api/workspaces/{id}`
- `GET/POST /api/members`, `PATCH /api/members/{id}`, `POST /api/members/{id}/ban`
- `GET/POST /api/roles`, `GET/PATCH/DELETE /api/roles/{id}`
- `GET/PUT /api/model-governance/{workspace_id}`
- `GET /api/usage/summary?range=30d&group_by=workspace|user|model|agent`
- `GET/POST /api/budgets`, `GET/PATCH/DELETE /api/budgets/{id}`
- `GET /api/audit/events?range=...&category=...&actor=...&q=...`
- `POST /api/audit/exports` (audit pack), `GET /api/audit/exports/{id}`
- `GET/PUT /api/siem`, `POST /api/siem/test`
- `GET/PUT /api/branding`
- `GET/PUT /api/retention`
- `GET /api/access-matrix` (read-only, built from the permission table)

### 3.3 Workspaces, members and people

Data model:

```json
{
  "workspace": {
    "id": "ws_...",
    "org_id": "org_...",
    "name": "Finance",
    "kind": "team | client | private",
    "domain_auto_join": "acme.ae",
    "retention_days": 90,
    "created_at": "2026-12-16T10:00:00Z"
  },
  "membership": {
    "user_id": "usr_...",
    "workspace_id": "ws_...",
    "role_ids": ["role_collaborator"],
    "joined_at": "2026-12-16T10:00:00Z"
  }
}
```

Rules:

- Every user gets one **private** workspace (`kind: "private"`) at first
  login. It cannot be deleted, cannot have other members, and is not visible
  to workspace admins. Organisation admins see only its usage and audit
  metadata (no text), per the guardrails SPEC analytics rules.
- Team and client workspaces are created by a user with `workspace.create`.
- **Invites:** an admin creates an invite for an email and workspace with one
  or more roles. The invite expires after 7 days. Accepting requires login with
  that email (or SSO when the domain requires it). Audit `member.invited`,
  `member.joined`.
- **Auto-join by email domain:** only for a domain verified by DNS TXT (per
  guardrails SPEC). When on, a new user whose email domain matches joins the
  workspace with the default role set by the admin (`auto_join_role_ids`,
  default: Collaborator). An existing user is also added on next login. Audit
  `member.auto_joined`.
- **Ban a user everywhere:** sets `banned=true` on the user in the
  organisation, signs them out everywhere, revokes API keys, pauses their
  automations, and disconnects personal connector tokens (guardrails SPEC
  §3.6). A banned user cannot join by auto-join or accept an invite. Last
  owner cannot be banned (`409 last_owner`).
- Removing a member from a workspace ends their access to that workspace's
  documents, projects, knowledge bases and conversations at once. Content
  they created stays in the workspace.
- Members appear in lists with display name, email (if the viewer has
  `members.view_contact`) and roles. The member directory follows the same
  rule (chat-knowledge SPEC §3.6).

### 3.4 Role and permission model

Keep it small but extensible: permissions are named by family and verb, roles
are named sets of permissions, and nothing in code checks a role name.

**Permission families (MVP: 18 keys, one or more per family):**

| Family | Permissions | What it gates |
|---|---|---|
| Workspace | `workspace.view`, `workspace.manage` | See and edit workspace settings, rename, retention, delete |
| Members | `members.view`, `members.manage`, `members.ban` | See directory, invite/remove, ban everywhere |
| Roles | `roles.manage` | Create and edit custom roles, assign roles |
| Models | `models.manage` | Model allowlist, defaults, Auto mode actions, kill switch |
| Knowledge | `knowledge.manage` | Knowledge bases and documents in the workspace |
| Connectors | `connectors.manage` | Connector presets, approvals, MCP servers |
| Automations | `automations.manage` | Agents and workflows |
| Guardrails | `guardrails.manage` | Probes, screening settings, fail mode |
| Data rules | `datarules.manage` | Custom entities, approval and memory rules |
| Anonymisation | `anonymization.settings` | Workspace masking toggles and custom entity types |
| API keys | `apikeys.manage`, `apikeys.view` | Create, revoke and list scoped keys |
| Usage | `usage.view` | Usage and cost reports |
| Budgets | `budgets.manage` | Budgets, caps, alerts, rate limits |
| Analytics | `analytics.view` | Security Analytics (guardrails SPEC) |
| Audit | `audit.view`, `audit.export` | Search audit, make audit packs |
| SIEM | `siem.manage` | SIEM destinations and test event |
| Branding | `branding.manage` | White-label name, colours, logo, deck template |

18 keys. Adding a family means adding a key to this table and its tests; the
Access Matrix page reads the table at runtime.

**Built-in roles:**

| Role | Scope | Permissions (default) |
|---|---|---|
| `owner` | Organisation | All permissions; only role that can manage other owners and delete the organisation. Cannot be removed from the last owner. |
| `org_admin` | Organisation | All permissions except transferring ownership; can manage workspaces and members. |
| `workspace_admin` | Workspace | `workspace.manage`, `members.manage`, `models.manage`, `knowledge.manage`, `connectors.manage`, `automations.manage`, `guardrails.manage`, `datarules.manage`, `anonymization.settings`, `apikeys.manage`, `apikeys.view`, `usage.view`, `budgets.manage`, `analytics.view`, `audit.view`, `audit.export`, `siem.manage`, `branding.manage` |
| `collaborator` | Workspace | `workspace.view`, `members.view`, `knowledge.manage` (own documents), `usage.view` (own usage only) |
| `auditor` | Organisation | `audit.view`, `audit.export`, `analytics.view`, `usage.view` (read-only) |
| `finance` | Organisation | `usage.view`, `budgets.manage`, `audit.view` (read-only) |

- **Custom roles:** unlimited named roles, scoped to one workspace or the
  organisation, each with a list of permission keys from the table. `owner`
  and `org_admin` cannot be edited or deleted.
- **Effective permissions** = union of all role permissions across the user's
  org membership and workspace memberships. Org-scoped permissions apply to
  every workspace in the org; workspace roles apply to that workspace only.
- **No escalation:** a user can grant only permissions they hold themselves.
  Creating a role or assigning a role with a permission the actor lacks →
  `403 cannot_grant_unpermitted`. Only an owner or org_admin can grant
  `roles.manage`, `members.ban` and `budgets.manage` on the organisation.
- **Access Matrix:** `GET /api/access-matrix` returns role × permission cells
  (`true`/`false` per key) computed from the same table the API uses. It is
  read-only; edits happen in the role editor (each change audited).
- **Deny by default:** a request with no matching permission gets
  `403 permission_denied`, audited as `access.denied` with the permission key
  and target id (no content). Unmapped SSO users get no role (guardrails SPEC).
- **Policy:** permissions are evaluated in `authorize()`; no route or UI
  component checks a role name directly. A test walks every route and checks
  it calls `authorize()`.
- **Scoped API keys** carry a subset of their creator's workspace permissions
  and a workspace scope. A key cannot have more permission than its creator at
  the time of each call (guardrails and API SPEC, P9).

### 3.5 Model governance (admin side)

Per workspace, held in `model_governance` and enforced by the gateway
(`model-gateway.md` §3.4):

- `allowed_models[]`: subset of the organisation allowlist.
- `default_model`.
- `auto_mode`: `enabled` (default true), `candidates[]`,
  `allowed_actions` {search, think_longer, make_file}.
- `providers_enabled[]` and the kill switch `gateway_stopped` (org-level).

The admin UI shows each model with one of three states in the workspace:
`Default for chat`, `All workspaces`, or `Hidden in <workspace>` (our own
wording for the same idea). BYO endpoints show a health check result
(`ok | degraded | down`) refreshed every 5 minutes and on demand. Every change
writes `model.governance_changed` with before/after ids (no secrets).

### 3.6 Usage, cost, spikes and budgets

**Usage records** come from the gateway metering row per request
(`model-gateway.md` §3.8). The admin service aggregates them into hourly and
daily buckets by `workspace_id`, `user_id`, `model_id`, `channel` and
`actor_type` (`user | agent | api_key | bot`). Aggregates contain numbers
only: requests, input tokens, output tokens, cost USD, unpriced request count.

**User Analytics** (`GET /api/usage/summary`):

- Totals for the range: users (active in range / known members), active users,
  tokens, cost, budget percentage of the primary org budget.
- `tokens_per_day` series; `cost_by_workspace`; `top_users` (users and agents
  by cost, with spike marker); `spend_by_model`.
- A member without `usage.view` on the whole workspace sees only their own
  usage. Agents appear next to users with their agent name.

**Spike detection** (our rule; the public page only shows the label `Spike
×3.1`):

- Baseline: median daily cost of the same actor over the previous 7 complete
  days (require at least 4 days with data; else no spike).
- Today's spend ≥ 2.0 × baseline **and** ≥ $5 absolute min (both
  workspace-configurable). Ratio shown as `Spike ×N.N`.
- Runs hourly; when first crossing the rule for an actor, writes audit
  `usage.spike_detected` and notifies workspace admins with `budgets.manage`
  or `usage.view` (in-app; optional email/Slack webhook). No content in the
  alert, only actor id, amount and ratio.

**Budgets and limits** schema:

```json
{
  "id": "bdg_...",
  "org_id": "org_...",
  "scope": "org | workspace | member | agent",
  "scope_id": "ws_... | usr_... | agt_...",
  "period": "weekly | monthly | yearly",
  "metric": "usd | tokens",
  "limit": 2000,
  "alerts": [80, 90, 95, 100],
  "action_at_limit": "block | alert",
  "timezone": "Asia/Dubai",
  "enabled": true
}
```

Rules:

- A budget can exist at org, workspace, member and agent scope, in USD or
  tokens (observed scopes and periods). Periods reset at 00:00 in the budget's
  timezone (default workspace timezone; org default `Asia/Dubai`, configurable
  to UTC).
- **Alert thresholds** 80, 90, 95 and 100% by default. Each threshold fires at
  most once per budget per period. Threshold crossing writes audit
  `budget.threshold_reached` and notifies users with `budgets.manage` (and the
  member for a member budget). 100% also writes `budget.limit_reached`.
- **Enforcement:** each request checks the most specific budget that applies
  (member > workspace > org; token budgets counted separately from USD).
  - If projected spend after this request would cross 100% and
    `action_at_limit = block`: new requests for that scope get
    `429 budget_exceeded` (with the budget id and reset time). Streaming
    requests in flight are not cut. Agents pause new runs.
  - If `action_at_limit = alert`: requests continue; admins get an alert each
    time spend increases by another 10% over the limit (no alert storm: one
    per 10% step per period).
- **USD budgeting with unpriced models:** requests with `cost_status=priced`
  count to USD budgets; `unpriced` and `free` count 0 USD and are always
  counted in token budgets. The budget page shows "N requests unpriced".
- **Manual overrides:** an owner can raise a budget or set `overage_allowed`
  for the rest of the period; audited `budget.overridden` with before/after.
- **Rate limits** are separate from budgets: sliding-window limits per API key,
  per user and per workspace in requests per minute and (optional) tokens per
  minute, stored in Redis. Exceeded → `429 rate_limited` with `Retry-After`.
  Rate-limit hits are audited as `usage.rate_limited` (count per minute, not
  one event per rejected request to avoid log floods; first hit and every 10×
  audited individually).
- Budget checks read from the usage counter store (Redis) that the gateway
  increments after each metering row; the hourly aggregate job reconciles
  counters with the metering table and fixes drift (audit
  `usage.counter_reconciled`).

### 3.7 Audit log

**Properties:** append-only, tamper-evident by a hash chain, searchable,
exportable. No raw PII, no message text, no credentials, no search queries.

**Event schema:**

```json
{
  "event_id": "evt_01J...",
  "seq": 1823401,
  "ts": "2026-12-16T10:00:00.000Z",
  "org_id": "org_...",
  "workspace_id": "ws_...",
  "category": "guardrails",
  "action": "guardrail.blocked",
  "actor": {"type": "user | agent | api_key | system", "id": "usr_...", "display_label": "Omar K."},
  "target": {"type": "probe | conversation | model | member | workspace | file | role | budget | siem_destination", "id": "prb_..."},
  "decision": "allow | deny | block | route | warn | error",
  "outcome": "success | failure",
  "reason_code": "policy_match",
  "request_id": "req_...",
  "ip_hmac": "hex...",
  "hashes": {"content_hmac": "hex...", "before_hmac": "hex...", "after_hmac": "hex..."},
  "metadata": {"rule_ids": ["rul_..."], "model_id": "openai/gpt-example"},
  "prev_hash": "hex...",
  "hash": "hex..."
}
```

Rules:

- `hash` = SHA-256 over the canonical JSON of the event without `hash` plus
  `prev_hash`. The first event of the day chains from the previous day's
  `chain_head`; the org has one chain. A daily job writes `chain_head` to a
  separate anchored table and to SIEM (`audit.chain_anchored`, with the head
  hash and event count).
- `display_label` is a short display label the admin typed (no email, no
  phone). `metadata` is an allowlisted typed map (ids, counts, booleans, enum
  values, hashes) with a size cap of 1 KB. Free text is rejected by schema.
- `content_hmac` is HMAC-SHA256 with a rotating workspace hash key over the
  **masked** content (same approach as the guardrails SPEC); it links related
  events without storing text.
- `ip_hmac`: HMAC of the client IP with a daily rotating key, kept 90 days for
  abuse investigation, then dropped. Never the raw IP.
- The `audit_events` table allows only `INSERT`. A database trigger rejects
  `UPDATE` and `DELETE`; tests try both and must fail. Deletion happens only
  through retention (partition drop after the retention window), and the
  chain head of each dropped period is kept in the anchored table.
- **Search:** by time range, category, action, actor id, workspace, target id,
  decision, request id. Full-text search over free text is not offered (there
  is no free text).
- **Named-user principle:** every user-initiated event has `actor.id`; system
  jobs have `actor.type=system` and a job name in `metadata`.
- **Audit pack export:** JSONL of events + CSV summary (one row per event with
  the same fields, flattened) + `manifest.json` with range, counts, first and
  last `event_id`, chain head, SHA-256 of each file, and the HMAC signature
  with the workspace export key. The pack is written to the audit log
  (`audit.pack_exported`, with pack id and hash) — so exports are audited like
  the observed page says ("audited CSV export"). A pack is downloadable once
  by the requester and expires after 24 hours.
- **Exports never include:** message text, prompt text, answer text,
  credentials, keys, search queries, raw IP addresses, original PII.

**Action catalogue (MVP, our own names, about 60 actions; not 590):**

| Category | Actions (MVP) |
|---|---|
| `auth` | `signin_succeeded`, `signin_failed`, `signout`, `sso_mapped`, `session_revoked` |
| `access` | `denied`, `role_denied`, `impersonation_blocked` |
| `members` | `invited`, `joined`, `auto_joined`, `removed`, `banned`, `unbanned`, `invite_expired` |
| `roles` | `created`, `updated`, `deleted`, `assigned`, `unassigned` |
| `workspaces` | `created`, `updated`, `deleted`, `retention_changed` |
| `models` | `enabled`, `disabled`, `default_changed`, `governance_changed`, `byo_added`, `byo_removed`, `key_rotated`, `provider_disabled`, `gateway_stopped` |
| `files` | `uploaded`, `downloaded`, `deleted`, `artifact_created` |
| `knowledge` | `base_created`, `document_ingested`, `document_failed`, `document_deleted`, `chunk_flagged` |
| `connectors` | `preset_changed`, `action_blocked`, `approval_requested`, `approval_granted`, `approval_denied`, `approval_expired` |
| `automations` | `created`, `updated`, `run_started`, `run_finished`, `paused`, `resumed`, `deleted` |
| `guardrails` | `probe_created`, `probe_updated`, `probe_deleted`, `allowed`, `blocked`, `routed`, `failed_closed`, `failed_open`, `setting_changed` |
| `data_rules` | `custom_entity_changed`, `memory_rule_changed`, `approval_rule_changed` |
| `api_keys` | `created`, `revoked`, `rotated`, `used_denied` |
| `settings` | `changed`, `branding_changed`, `siem_changed`, `budget_changed`, `budget_overridden` |
| `usage` | `spike_detected`, `rate_limited`, `budget_threshold_reached`, `budget_limit_reached`, `counter_reconciled` |
| `audit` | `exported`, `pack_exported`, `chain_anchored`, `siem_delivered`, `siem_failed`, `siem_destination_tested` |

Category names closer to the observed nine labels (`Sign-ins`, `Access`,
`Files`, `Permissions`, `API keys`, `Settings`, `Automations`, `Guardrails`,
`Personal-data rules`) plus our additions. We do not claim their category count
or action count.

### 3.8 SIEM export formats

**Configuration** (`org` level, `siem.manage`):

```json
{
  "enabled": true,
  "destinations": [
    {"id": "siem_1", "format": "cef | leef | json",
     "transport": "syslog_tls | mtls | https | syslog_tcp",
     "host": "siem.example.ae", "port": 6514,
     "tls": {"verify": true, "ca_ref": "vault://siem/ca", "client_cert_ref": null},
     "token_ref": null,
     "filters": {"categories": [], "min_severity": "info"}}
  ]
}
```

- **Formats:** JSON (our canonical event, one JSON object per line); CEF
  (`CEF:0|OpenNodeShift|OpenNodeShift|<version>|<action>|<action>|<severity>|`
  then extension keys); LEEF 2.0 (`LEEF:2.0|<Vendor>|<Product>|<version>|<action>|^|` then `key=value` pairs with `^` delimiter).
- **Transport:** `syslog_tls` (RFC 5424 over TLS, port 6514), `mtls` (same
  with client certificate), `https` (webhook POST, JSON body, optional bearer
  token from vault), `syslog_tcp` (unencrypted, allowed only with an explicit
  warning and an audit event). Mutual TLS and "Syslog over TLS" match the
  labels observed on the public page.
- **Field mapping** (examples):

| Canonical | CEF extension | LEEF key | JSON |
|---|---|---|---|
| `ts` | `rt` (epoch ms) | `devTime` | `ts` |
| `action` | Signature ID and Name | `cat` | `action` |
| `actor.id` | `suser` | `actorId` | `actor.id` |
| `actor.type` | `spriv` | `actorType` | `actor.type` |
| `org_id` | `cs1` | `orgId` | `org_id` |
| `workspace_id` | `cs2` | `workspaceId` | `workspace_id` |
| `target.type`, `target.id` | `cs3`, `cs4` | `targetType`, `targetId` | `target` |
| `decision` / `outcome` | `outcome` | `decision` | `decision` |
| `reason_code` | `reason` | `reasonCode` | `reason_code` |
| `request_id` | `cs5` | `requestId` | `request_id` |
| `severity` (derived: info/warn/error) | `sev` | `severity` | `severity` |

No field ever carries message text, prompt, answer, credentials, keys, search
queries, raw IP or original PII. The event schema makes that impossible.

- **Delivery:** an outbox table holds unsent events per destination. A worker
  sends in `seq` order with at-least-once delivery; the event id lets a
  collector remove duplicates. Retry with exponential backoff (5 s to 10 min);
  after 24 hours of failure the event goes to a dead-letter table and admins
  get a "lost events" alert. An alert fires when the oldest unsent event is
  older than 5 minutes. A daily certificate check alerts 30 days before any
  TLS certificate expires (and at 7 and 1 days).
- **Health:** `POST /api/siem/test` sends a test event (`audit.siem_destination_tested`)
  and shows the result. A destination that fails its test cannot be set
  `enabled` until it passes or the admin confirms a warning.
- **Routing:** all events of the organisation go to its destinations, with
  optional category filters. Workspaces cannot add their own destinations in
  MVP.
- **Audit of the SIEM layer itself:** `siem_changed`, `siem_destination_tested`,
  `siem_delivered` (daily summary count), `siem_failed` (on dead-letter entry).
  Failures are never silent.

### 3.9 White-label and branding

`GET/PUT /api/branding` (org level, `branding.manage`):

```json
{
  "product_name": "Acme AI",
  "logo_ref": "file_...",
  "favicon_ref": "file_...",
  "colors": {
    "primary": "#1F6F5C",
    "accent": "#C8A24A",
    "background": "#FFFFFF",
    "surface": "#F5F7F6",
    "text": "#101828"
  },
  "theme": "light | dark | system",
  "presentation_template": {"logo_ref": "file_...", "footer_text": "Acme AI"},
  "login_tagline": "Acme AI — internal AI workspace"
}
```

Rules:

- **Name:** shown in the top bar, login page, chat sender labels, generated
  deck/report footers. Empty string or invalid characters (control chars,
  newlines, > 60 chars) rejected.
- **Logo:** PNG or SVG, max 1 MB. SVG is sanitised (no scripts, no external
  references, no event handlers). Stored as a file; access by URL with a
  signed, short-lived link in the UI.
- **Colours:** five hex values only. Contrast check against WCAG AA
  (4.5:1 for text on background/surface; 3:1 for large text and UI). A failing
  pair is rejected with the failing pair named. There is no raw custom CSS in
  v1 (the public page shows custom CSS as a feature; we keep this out until
  our own sanitizer is tested, and record it as a gap).
- **Theme:** light/dark/system is per user; white-label colours apply to both.
- **Presentation template:** used by the artifact generator (`chat-knowledge.md`
  §3.8) for decks and reports: logo, footer text, primary/accent colours.
  Nothing from a third-party brand.
- **Security notices cannot be white-labelled:** policy block notices, audit
  export warnings, fail-open warnings and legal text keep our standard
  wording. The admin "About OpenNodeShift" page (licence, version, source
  link) stays available; white-label never hides it.
- **Login page:** product name, logo and tagline. SSO button text follows the
  configured IdP.
- **Audit:** every branding change writes `settings.branding_changed` with
  changed field names only (no colour values needed; hashes of logo files).
- Branding in emails: product name and logo only; no custom CSS.

### 3.10 Retention and deletion

- `/api/retention` holds org defaults and optional per-workspace overrides:

| Data class | Default | Range | Notes |
|---|---|---|---|
| Chat conversations and messages | 90 days | 1–3650 | Matches the 90-day sample; after this, chats are deleted (user can still see a "deleted by retention" notice in their account) |
| Files and artifacts | 90 days | 1–3650 | Includes generated decks, charts, uploads |
| Knowledge documents and chunks | Until deleted | — | Managed by admins; no automatic deletion unless a period is set |
| Placeholder maps | 30 days after last activity | 1–90 | Per `anonymization.md` |
| Audit events | 365 days | 30–2555 | Partitioned table; SIEM copy is kept by the customer's SIEM |
| Usage metering rows | 400 days | 90–1100 | Aggregates kept 3 years (numbers only) |
| Audit packs | 24 hours after creation | fixed | Deleted after expiry |
| Dead-letter SIEM events | 30 days | 1–90 | After fix, replayed |
| Memory items and custom instructions | Until user deletes, or account deletion | — | Private to user |

- A daily job (`retention.run`) deletes expired rows by workspace, time
  buckets, and cascades to embeddings, placeholder maps and cached files.
  Each run writes `retention.purged` with counts per data class per workspace
  (no ids of users or content). Deleting a workspace deletes its data the
  same way.
- Admins with `workspace.manage` can set a shorter retention for their
  workspace; they cannot set longer than the org maximum. Org owners set the
  maximum. Changes are audited `workspaces.retention_changed`.
- **Deletion at exit:** an owner can request a full org export and deletion.
  Export contains chats (as stored), files, knowledge documents, audit events
  (metadata) and usage aggregates, delivered as an archive with a manifest.
  Deletion is scheduled 30 days after the request (matching the public "within
  30 days of exit" statement), with an audit trail of the request and
  completion. Legal hold can pause deletion if an owner sets one (audited).
- **User deletion / ban:** deleting a user removes personal data (profile,
  private workspace, personal memory, personal API keys, BYO keys); workspace
  content they created stays and shows `Deleted user` as the author. Ban
  keeps data (it is reversible) but blocks access.

### 3.11 Mobile admin

The admin web UI is responsive and works on phone browsers (PWA later). The
same API and the same permission checks apply; there is no separate "mobile
admin" permission. A small-screen view shows: organisation settings, members,
roles, models, SSO, usage, user analytics, limits, SIEM. Destructive actions
(ban, delete workspace, purge) require a typed confirmation on small screens.

### 3.12 Failure modes

| Case | Behaviour |
|---|---|
| Audit log insert fails | The guarded action fails too (no action without an audit row for security-critical actions: block, ban, role change, key revoke, export). For low-risk read events, drop is not allowed either: request returns `503 audit_unavailable` and the caller retries. |
| Audit chain hash mismatch detected | Writes pause for that org; alert to owners; admin page shows "audit integrity check failed" with the seq; no automatic repair. |
| SIEM destination down | Events queue in the outbox; retry with backoff; alert after oldest event > 5 min; dead-letter after 24 h. |
| SIEM test fails | Destination cannot be enabled (unless admin confirms warning); test result shown. |
| TLS certificate near expiry | Alert 30, 7 and 1 days before; certificate not auto-renewed by us. |
| Budget counter store (Redis) down | Gateway falls back to metering table sum for the current period (slower, still correct); alert to admins; requests not blocked by cache failure. |
| Budget reached with `action_at_limit=block` | New requests for the scope get `429 budget_exceeded`; audit `usage.budget_limit_reached`; in-flight streams finish. |
| Spike job fails | Retry next hour; an error alert to admins `usage.spike_job_failed`; no data loss. |
| Permission check service error | Deny by default (`403 permission_denied` or `503`), never allow. |
| Branding logo has script or external URL | Rejected at upload with the finding named; previous branding kept. |
| Branding colour contrast fails | Rejected with the failing pair; previous colours kept. |
| Retention job fails half-way | Job is idempotent and resumable; partial counts logged; next run continues; alert if it fails twice in a row. |
| Invite email already a member | Returns `409 already_member`; no duplicate membership. |
| Ban the last owner | `409 last_owner`; nothing changed. |
| Custom role edit removes the last `roles.manage` | Rejected `409 last_role_manager`; prevents lockout. |

## 4. Edge cases (design decisions)

| Case | Decision |
|---|---|
| User belongs to several workspaces with different roles | Permissions are checked for the workspace in the request; org-scoped permissions apply everywhere in the org. |
| Org admin removes a workspace admin who is the only `members.manage` there | Allowed; org admins keep access; a warning is shown. |
| SSO group maps to a custom role | Mapping updates memberships on next login (guardrails SPEC); existing sessions re-check permissions at each request. |
| Private workspace usage shows in org analytics | Only numbers (tokens, cost), no titles or text; the private workspace has no text-level analytics for org admins. |
| A member deletes their own account while they are the last owner | Blocked `409 last_owner`; must transfer ownership first. |
| Budget in tokens and unpriced model | Token budget counts tokens normally; USD budget counts 0 for unpriced. |
| Two budgets apply (member and workspace) | Most specific scope blocks or alerts first; all applicable alerts still fire once per threshold per period. |
| Budget period changes mid-period | New period starts immediately at the next boundary in the new timezone; thresholds reset; audited. |
| Spike on a brand-new user with no baseline | No spike flag until 4 complete days with data exist. |
| Spike on a private agent | Agent appears in top users by id and name only if the viewer has `usage.view`; no owner PII in the label beyond the agent name. |
| Audit export requested twice | Two separate packs; both audited; both expire 24 h after creation. |
| Audit event for an action on a private workspace | `workspace_id` present; only org admins with `audit.view` see it; actor and target ids keep no content. |
| SIEM destination removed while events are queued | Queued events for that destination are deleted after 24 h and logged as `siem_failed`; re-adding uses a new destination id. |
| White-label with custom CSS requested | Not supported in v1; API rejects `400 custom_css_not_supported` (listed as a gap). |
| White-label colour change after decks were made | Existing files keep the colours they were made with; new files use the new template. |
| Retention set shorter than existing data age | Next daily run deletes the expired data; a confirmation screen shows the count first. |
| User deleted who has audit events | Events stay (they reference `usr_...`), display label shows `Deleted user`. |
| Mobile browser opens SIEM settings | Allowed with the same permission; layout stacks fields; destructive actions need typed confirmation. |
| Owner tries to remove their own owner role | Blocked unless another owner exists; audited `roles.unassigned`. |

## 5. Test cases (≥10)

Tags: `O` = uses an observed public example, `D` = derived from an observed
sample or our design.

| # | Tag | Setup / Input | Expected |
|---|---|---|---|
| T01 | O | Create workspace `Finance` (team) and `Client · Atlas` (client); new user Layla joins `Finance` and `Legal`; check her private workspace. | Layla gets a private workspace invisible to workspace admins; she is a member of Finance and Legal only; org analytics counts her private usage as numbers only. |
| T02 | O | Invite `omar@acme.ae` to Finance as Collaborator; before accept, remove `Finance` from his list check; then accept. | Invite expires in 7 days; after accept Omar has Collaborator in Finance; audit `member.invited` and `member.joined`. |
| T03 | O | Verify domain `acme.ae` by DNS TXT; enable auto-join with default role Collaborator; new user `sara@acme.ae` signs in. | Sara auto-joins Finance as Collaborator; audit `member.auto_joined`; a user with `@other.ae` does not join. Unverified domain cannot enable auto-join (`409 domain_not_verified`). |
| T04 | O | Ban Omar with an active session, an API key and an automation. | Omar is signed out, key revoked, automation paused; login fails `401 user_banned`; audit `members.banned`; reversal (unban) restores rights but not the revoked key. |
| T05 | O | Role matrix sample: built-in Admin (workspace_admin), Collaborator, and custom role `Finance reviewer` with `usage.view`, `budgets.manage`, `audit.view`. | `GET /api/access-matrix` shows role × permission from the 18-key table; permission keys match API checks; built-in roles show the documented defaults. |
| T06 | D | Custom role `Finance reviewer` has `budgets.manage` only; user with that role calls `GET /api/audit/events` and `PUT /api/model-governance/ws_...`. | Both return `403 permission_denied`; audit `access.denied` written with permission key and target id, no content. |
| T07 | D | Non-owner with `roles.manage` creates a role with `members.ban` (a permission they lack). | `403 cannot_grant_unpermitted`; role not created. Owner can create it. |
| T08 | O | Model governance: admin sets Claude default for chat, hides DeepSeek in Finance, allows Auto mode actions Web search and Deep Research only, sets `llama-3-70b` local endpoint healthy. | Finance requests to DeepSeek get `403 model_not_allowed`; default is Claude; Auto mode plan never returns search/make-file; health shows ok/down based on endpoint check; every change audited `models.governance_changed` without keys. |
| T09 | O | Usage summary for last 30 days with sample-shaped data: cost by workspace, top users, agents, spikes. | API returns totals (users, active users, tokens, cost, budget %), cost_by_workspace shares, top_users incl. an agent with `spike_ratio`, spend_by_model; no prompt or answer text; a user without `usage.view` gets only their own usage (403 for the org summary). |
| T10 | D | Actor spends $12 on day 8 after 7 days of about $3/day (baseline median $3). Another actor spends $6 after $1/day but has only 2 days of history. | First actor flagged `Spike ×4.0`; second gets no spike (fewer than 4 baseline days); audit `usage.spike_detected`; alert contains numbers only. |
| T11 | O | Budget Finance workspace monthly USD $2,000 with alerts 80/90/95/100; spend reaches $1,600, then $1,900, then $2,000 with `action_at_limit=block`. | Alerts fire once each at 80% and 95%; audit `usage.budget_threshold_reached`; at 100% audit `usage.budget_limit_reached`; next request gets `429 budget_exceeded`; alert not repeated for 80% or 95% in the same period. |
| T12 | D | Budget with `action_at_limit=alert` reaches $2,200 (110%). | Requests are not blocked; one extra alert at 110% (one per 10% step); audit entries for 100% and 110%; owner sees "over limit" state. |
| T13 | D | Budget in USD $100; 5 unpriced model requests and 1 priced $10 request occur. | USD spend counts only $10; page shows "5 requests unpriced"; token budget (if set) counts all 5 requests' tokens. |
| T14 | O | Rate limit per API key 60 req/min; send 70 requests in one minute. | First 60 pass; rest get `429 rate_limited` with `Retry-After`; audit `usage.rate_limited` follows the first-hit + every 10× rule; other keys of the same user are not blocked unless a user limit applies. |
| T15 | O | Generate audit events for guardrail block, sign-in, role change, ban, export. | Events have category, action, actor id, target, decision, hashes, `prev_hash`/`hash` chain; no message text, credentials, search queries, raw IP; searching by actor, category, action and workspace returns them. |
| T16 | D | Try `UPDATE audit_events SET ...` and `DELETE FROM audit_events ...`. | Both statements fail (trigger rejects); chain verification passes for all rows; a manually edited row breaks verification and raises the integrity alert. |
| T17 | O | Request an audit pack for 7 days (JSONL + CSV + manifest); open it once; then try again after 24 h. | Pack contains events without text, manifest has counts, first/last event id, chain head, file SHA-256 and HMAC; audit `audit.pack_exported` exists; second download after 24 h returns 410. |
| T18 | O | SIEM destinations: CEF over `syslog_tls`, LEEF over `mtls`, JSON over `https`, plus `syslog_tcp` with warning. Send events; stop one destination for 10 minutes. | Each format matches the field map; JSON has full canonical event; no message text/credentials/search queries; delivery at-least-once with event id; stalled destination raises a lost-event alert and queues events; `POST /api/siem/test` writes `audit.siem_destination_tested`. |
| T19 | O | Branding: set name `Acme AI`, valid logo SVG, colours with AA contrast; then try a script SVG and a low-contrast pair; generate a deck. | Valid branding saved and shown in UI; deck uses template logo/colours; script SVG rejected; low-contrast pair rejected; audit `settings.branding_changed` has field names only; "About OpenNodeShift" page remains. |
| T20 | O | Retention: set Finance chats/files retention to 7 days; create a chat and file 8 days old; run retention job. | Old chat and file deleted with embeddings and map; newer items stay; audit `retention.purged` with counts only; audit events themselves are kept (365-day default) and still show `audit.pack_exported`/ban history. |
| T21 | D | User self-deletion request; org owner tries to delete own account as last owner. | Last owner gets `409 last_owner`; normal user deletion removes profile, private workspace, memory, personal keys; authored workspace content stays labelled `Deleted user`; audit records counts only. |
| T22 | D | Invite a user already in the workspace; ban the last owner; edit the only role that has `roles.manage` to drop it. | `409 already_member`, `409 last_owner`, `409 last_role_manager`; nothing changes; each rejection audited or logged without PII. |

Each test must also assert: no raw PII, message text, credentials, keys or
search queries in audit rows, audit packs, SIEM output, usage reports or
notifications; all admin actions check `authorize()`; and audit rows are
append-only.

## 6. Open questions for Phase 2

- Should audit event rows be stored per org or per workspace for partitioning?
  Proposal: one partitioned table by month, `org_id` column, chain per org.
- Do we need a separate legal-hold table or a simple flag on workspaces?
  Proposal: flag with audit and a hard cap warning.
- Should white-label include raw custom CSS? NodeShift's public page shows
  custom CSS as a feature. Proposal: no in v1; add only after a sanitizer and
  tests; list in the README gap list until then.
- Email delivery for invites and budget alerts: reuse an SMTP config (own
  settings) or only in-app notices? Proposal: in-app first, optional SMTP.
- Default org budget: no budget by default; the dashboard shows "no budget
  set" instead of a percentage. Confirm UX.
- Should path/route permission keys be published as a stable list with the
  API docs? Proposal: yes, document the 18 keys with the API SPEC (P9).
- How many audit retention partitions to pre-create? Proposal: 12 months
  ahead; a maintenance job creates partitions.
- What exact "skill catalog" means for us: a list of approved agent skills
  (MCP tools/prompt packs) that admins can enable in one click. Scope for
  Phase 3; record as a gap for now.

## 7. Evidence log

| Claim | Source | Tag |
|---|---|---|
| Admin console headline; dashboard tiles (Users 1,240 in 9 workspaces, Active users 1,018, Tokens 84.2M, Cost $6,410 / 64% of budget); cost by workspace; top users with `Spike ×3.1` / `×2.4`; theme names | uae/admin page; REA accessibility evidence `ev_71ba02d2…` | AI-RE / REA |
| Workspace per team or client plus private per person; auto-join by email domain; SSO group mapping; ban everywhere signs out and stops automations; members list sample; 90-day retention sample | uae/admin page; uae/platform; REA accessibility evidence | AI-RE / REA |
| Roles: Admin, Collaborator, unlimited custom roles; 40+ permission families; "Delegate admin jobs"; sample matrix rows (Models, Connectors, Knowledge, Automations, Analytics, API keys, SIEM, Code); `Finance reviewer` column | uae/admin page; uae/platform; llms-full.txt; REA accessibility evidence for the core labels; `Finance reviewer` in HTML fetch only | AI-RE / REA |
| Model governance: on/off per workspace, BYO models/keys, defaults, Auto mode actions; sample model states; `Healthy`; `Asks first` label; platform model governance line | uae/admin page; uae/platform; llms-full.txt; REA accessibility evidence for the control lines; sample states in HTML fetch only | AI-RE / REA |
| Usage/cost/budgets: spend by model/user/workspace; spike alerts for users and agents; caps with alerts 80–100%; rate limits per key/user/workspace; budget samples ($1,640 of $2,000, 80/90/95/100, 80% alert sent, org/member/agent budgets, spend by model); FAQ token or dollar limits and chargeback | uae/admin page; uae/platform; llms-full.txt FAQ; REA accessibility evidence for the feature lines and `Spend by model` | AI-RE / REA |
| Audit/SIEM: 590 audit actions in 16 categories; 9 category names shown; formats LEEF/CEF/JSON; transports Syslog, Syslog over TLS, Mutual TLS, HTTPS; QRadar, Splunk, Wazuh, Any collector; ArcSight in llms-full; never sent message text, credentials, search queries; routed per org; certificate and lost-event alerts; audited CSV export; append-only audit trail; audit packs any period; 30-day deletion at exit | uae/admin page; uae/platform; llms-full.txt; REA accessibility evidence for key labels (`590`, `16 categories`, formats, transports, QRadar/Splunk/Wazuh, `Never sent`, `Audited CSV export`) | AI-RE / REA |
| White-label: light/dark/white-label; name, colours, logo, CSS; branded presentations; skill catalog; connector approvals minimum `Ask before changes`; approval and memory rules (`Never remember Client account numbers`) | uae/admin page; uae/platform; REA accessibility evidence for `Your name, colors, logo and CSS`, `Branded presentations`, `Skill catalog`, `Approval and memory rules`; some labels in HTML fetch only | AI-RE / REA |
| Mobile admin: members, models, SSO, usage, limits from phone; phone mock sections | uae/admin page; uae/platform; REA accessibility evidence | AI-RE / REA |
| Public bundle: Vite + Astro, 21 scripts, 0 parse failures, 1 endpoint `/api/analytics`, 6 low-confidence route strings, no audit/SIEM/SSO/RBAC/usage logic | REA `analyze-web-bundle` evidence `ev_188cb40d…` | REA |
| Page capture: 2,143 DOM nodes, 972 accessibility nodes, 21 scripts, 37 resources, 0 console, 0 network | REA `inspect-web-page` evidence `ev_71ba02d2…` | REA |
| 18-key permission model, built-in roles, budget and spike rules, audit event schema and action catalogue, SIEM formats and delivery, white-label rules, retention table, failure modes, tests T01–T22 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
