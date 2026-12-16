# SPEC — Model gateway and model catalogue

Status: **Draft v0.1** (Phase 1, prompt P3). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's model catalogue, model choice, Auto mode
   routing, bring-your-own models and API switching, taken from public pages and
   from REA website analysis. Written in our words. No NodeShift code, page copy,
   or assets are copied.
2. **Our spec** (OpenNodeShift): our provider adapter interface, model registry
   as config, per-workspace allowlist, key storage rules, streaming and usage
   metering, with failure modes and test cases. Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE` + `REA`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries. The public
client code of the chat page has no model API or gateway logic (`REA`), so
functional behaviour comes from public pages (`AI-RE`). Everything we will build
is our own design (`Rebuild`).

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/chat> | Public page text (`AI-RE`) + REA browser evidence (`REA`) | 2026-12-16 | Main behaviour facts: model groups, model names, feature list, FAQ |
| <https://nodeshift.com/uae/platform> | Public page text (`AI-RE`) | 2026-12-16 | Chat & models area (10 features), Admin: model governance |
| <https://nodeshift.com/uae> | Public page text (`AI-RE`) | 2026-12-16 | Hero claim `+240 AI models`, FAQ answer |
| <https://nodeshift.com/> | Public page text (`AI-RE`) | 2026-12-16 | Global site count check |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | FAQ answers: model list, own keys, own models, API |
| `research/01-nodeshift-uae.md` | Our earlier notes | 2026-12-15 | Earlier count observations (140+, 169) |

REA evidence (local temp bundles, not committed; page text belongs to a third
party and is not copied here):

- `analyze-web-bundle` on `https://nodeshift.com/uae/chat`, headless Chrome 158
  over loopback CDP, allowed origin `https://nodeshift.com`.
  Parent evidence id `ev_c771538bd13b8b3fe98119bfd28dc898ff0d4020afab7da08f147d6c96dc5b10`;
  summary view evidence id `ev_2076040243edaeab6bd96c476604a46a14e16c747b85ee2d8ad8ae97aece9543`.
- `inspect-web-page` on the same page, with accessibility text.
  Parent evidence id `ev_299e7bba8ab47ae8f5ea671ea357118bbd0fe16fc83dd13b39302f801257261c`;
  summary view evidence id `ev_c2f2409dd9cf6946dbe500b634c8b9d382d92f1b3bb3221447dc50bcfe4144fd`.

REA findings `[REA]`:

- The chat page runs **Vite + Astro**. 21 scripts seen, 21 parsed, 0 parse
  failures, 160,810 AST nodes. Inferences: `Vite` (medium confidence),
  `astro-island` (low, unverified network receiver), `$enabled_feature_flags`
  (low, PostHog key-value read). 0 routes and 1 endpoint found: `/api/analytics`
  (a fetch call). 6 low-confidence route strings (for example `/blog`).
- The public bundle has **no** `/v1/`, no `chat/completions`, no `openai`, no
  `ollama` and no `models` endpoint or gateway logic. Static analysis does not
  execute JavaScript. The backend is not observed.
- Page capture: 1,969 DOM nodes, 1,056 accessibility nodes, 21 scripts,
  51 resources, 0 console events, 0 network requests during the window.
- Key page text confirmed in the captured accessibility text: the four sample
  messages, family and model names (for example `Claude Fable 5.2`,
  `Falcon-Emirati`, `Jais 3`), `Any OpenAI-compatible or Ollama endpoint`,
  `Fine-tuned models`, `Internal models`, and the ten chat feature lines.
- The demo block shows `Auto mode picks for each message`, with a model chip
  (`Claude`) and two action chips (`And it`, `Thinks longer`, `Reads 1 file`).
  The labels `Thinks longer`, `Reads 1 file` and `Side by side` appear in the
  page HTML fetch, not in the accessibility capture.
- The page HTML contains the demo component name `ModelRouter` and the label
  `Some of the 240+ models`. This is the name of a marketing demo block; it
  does not show the real routing logic.

Not in scope: NodeShift binaries, private APIs, logged-in areas, and any
non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 Model count claim and variance `[AI-RE]` `[REA]`

| Page | Date read | Count shown |
|---|---|---|
| <https://nodeshift.com/uae> | 2026-12-16 | `+240 AI models`; FAQ says `240+` |
| <https://nodeshift.com/uae/chat> | 2026-12-16 | `240+ models`; list ends with `240+ models in total`; label `Some of the 240+ models` |
| <https://nodeshift.com/uae/platform> | 2026-12-16 | `240+ models` |
| <https://nodeshift.com/> | 2026-12-16 | `240+ other models` |
| <https://nodeshift.com/llms-full.txt> | 2026-12-16 | `240+` throughout; no `140+` or `169` text found |
| Our notes in `research/01-nodeshift-uae.md` | 2026-12-15 | Global page `140+`; `llms-full.txt` listed 169 |

Facts:

- On 2026-12-16 every page we read says **240+**. The earlier numbers (140+ on
  the global page, 169 in `llms-full.txt`) were recorded on 2026-12-15 and are
  not present in the pages fetched on 2026-12-16. The count changes over time.
- The chat page does **not** list all 240+ entries. It shows a sample of
  41 entries in 4 groups. The label says the list is only "some" of them.
- The number is a vendor claim. We did not count a real catalogue.

### 2.2 Model groups and sampled names `[AI-RE]` `[REA]`

The chat page groups the models into 4 groups. Names below are the labels shown
on the page (sample only; the page says the newest are listed first):

| Group | Page subtitle | Family (vendor) | Model labels shown |
|---|---|---|---|
| Public AI models | Cloud, anonymised first | Claude (Anthropic) | Claude Fable 5.2, Claude Opus 5.5, Claude Sonnet 5.5, Claude Haiku 5.5 |
| | | ChatGPT (OpenAI) | GPT-6 Astra, GPT-6.1 Sol, GPT-6.1 Terra, GPT-6 Luna |
| | | Gemini (Google) | Gemini 4 Carbon, Gemini 3.8 Flash, Gemini 3.1 Pro |
| | | Grok (xAI) | Grok 4.7, Grok 4.6 |
| | | Mistral (Mistral AI) | Mistral Large 4, Mistral Medium 3.5, Mistral Small 4, Devstral |
| Open-source AI models | Run them on your own servers | DeepSeek (DeepSeek) | DeepSeek V4.1 Flash, DeepSeek V4 Pro, DeepSeek V4 Flash |
| | | Qwen (Alibaba) | Qwen3.8-Max, Qwen3.8 27B, Qwen3-Coder |
| | | Llama and Muse (Meta) | Muse Spark Open, Llama 4 Maverick, Llama 4 Scout |
| | | Kimi (Moonshot AI) | Kimi K3, Kimi K2.6 |
| | | GLM (Z.ai) | GLM-5.3, GLM-5.2 |
| | | Gemma (Google) | Gemma 4 |
| | | gpt-oss (OpenAI) | gpt-oss-120b, gpt-oss-20b |
| Built in the UAE | Arabic-first, sovereign | Falcon (Technology Innovation Institute) | Falcon-H1R 7B, Falcon-H1 Arabic, Falcon-Emirati |
| | | K2 and Jais (MBZUAI and G42) | K2 Think V2, K2 Horizon, Jais 3 |
| Your own models | Any OpenAI-compatible or Ollama endpoint | (none shown) | Fine-tuned models, Internal models |

The page also shows a horizontal chip row earlier in the demo:
Claude, ChatGPT, Gemini, DeepSeek, Qwen, Llama, Mistral, Falcon, K2 Think,
then `240+ models`.

The FAQ says the catalogue includes UAE-built models such as Falcon and
K2 Think, plus internal models the customer already runs. A comparison table in
`llms-full.txt` also names Falcon and Jais as Arabic-first options that can run
on customer hardware.

### 2.3 Pick, compare and default `[AI-RE]` `[REA]`

- Pick a model from a list. Answers can be compared **side by side**.
- Defaults are set per workspace. Admin has a **model governance** control:
  choose which models are enabled, the defaults, and what **Auto mode** may do.
- Switching model in the API is "one parameter"; in the chat UI it is one
  click.
- One platform, one key, one bill. Customers do not manage separate provider
  accounts, rate limits or endpoints, but they **can** bring their own keys.
- `llms-full.txt` (compliance section) says admins can switch any model off,
  and the AI gateway has a kill switch. Models are described as interchangeable
  (no lock-in to one provider).

### 2.4 Auto mode `[AI-RE]` `[REA]`

- Page text: Auto mode picks the model for each message, and whether to
  **search**, **think longer** or **make a file**.
- Demo: `Auto mode picks for each message`, model chip `Claude`, then
  `And it` with chips `Thinks longer` and `Reads 1 file`.
- Demo sample messages (one is Arabic):
  - `Summarise this 60-page supplier contract`
  - `What changed in UAE data rules this month?`
  - `Turn these sales figures into a chart`
  - `اكتب ردًا مهذبًا على هذا البريد` (write a polite reply to this email)
- Admin controls what Auto mode may do (`[AI-RE]`, platform page).
- The public pages do not say which model decides, what rules it uses, or how
  a user can see why a model was picked.

### 2.5 Bring your own models `[AI-RE]` `[REA]`

Observed options on the chat page and platform page:

- Add **custom models**.
- Connect a **Claude subscription** or a **ChatGPT/Codex subscription**.
- Use provider **API keys**.
- Any **OpenAI-compatible** or **Ollama** endpoint.
- Fine-tuned and internal models host on your own servers.

The platform page also says any OpenAI-compatible or Ollama endpoint works,
"plus leading cloud models". The deployment FAQ says the same: "Any
OpenAI-compatible or Ollama endpoint."

### 2.6 API surface shown publicly `[AI-RE]`

- OpenAI-compatible API: `/v1/chat/completions` and `/v1/responses`, with
  scoped API keys (platform page; `llms-full.txt`).
- An SDK can be pointed at NodeShift by changing its base URL and using a
  NodeShift API key (`llms-full.txt` FAQ).
- Model switch in the API is one parameter (`llms-full.txt` FAQ).

The detailed API contract is in prompt P9 (`api.md`), not here.

### 2.7 Anonymisation and guardrails around the model call `[AI-RE]` `[REA]`

- Public cloud models are marked `Cloud, anonymised first`.
- The chat feature says names, IDs and secrets are masked before a model sees
  them.
- FAQ: nothing reaches a model without passing the guardrail engine first, in
  the web app and the API equally. A request that breaks policy is blocked
  before any model sees it. Prompts are not used to train models.
- Key restore logic stays inside the customer environment (`llms-full.txt`
  compliance section: the model gets placeholders; the key that restores them
  does not leave the environment).

### 2.8 What the public pages do not say (unknowns)

- The full list of 240+ model IDs, versions and context limits.
- How Auto mode chooses a model: rules, classifier, thresholds, cost or latency
  targets. How it chooses search, think longer and make a file.
- How the user sees or overrides the Auto mode decision.
- Which models are enabled by default, and which are recommended for UAE-built
  or data-residency needs.
- How "think longer" changes the request (reasoning budget? another model?).
- How "make a file" selects a file type.
- Compare limits (how many models at once), and whether compare runs in one
  conversation or separate threads.
- How BYO subscriptions (Claude, ChatGPT/Codex) are connected and whether that
  is allowed by the provider's terms; how tokens are stored.
- How provider API keys and BYO keys are stored, rotated and scoped (vault name
  is not stated on the public pages read for this prompt).
- Rate limits, retries, timeouts, provider failover and error format.
- Streaming details (SSE format, usage in the last chunk, cancellation).
- Usage/cost metering fields; how model prices are set for BYO and local
  models (admin pages are prompt P4).
- Whether a disabled model disappears from the list, is refused, or both.

## 3. OUR spec (OpenNodeShift) — all `[Rebuild]`

### 3.1 Goals and non-goals

Goals:

- Put every model call behind one gateway with one request and response shape.
- Keep the catalogue as versioned config, not hard-coded code.
- Let admins control which models each workspace may use and which model is the
  default.
- Let customers add their own OpenAI-compatible or Ollama endpoints safely.
- Keep provider keys out of logs, audit, errors and the database in plain text.
- Stream answers to the client with safe placeholder restore.
- Meter tokens and cost for every request, including blocked and cancelled
  requests.

Non-goals for Phase 2 MVP: 240+ models, provider subscription login (Claude,
ChatGPT/Codex) — we support API keys and local endpoints first — and automatic
failover across providers.

### 3.2 Components and interfaces

The gateway is a service (`gateway`) beside the detection and policy services.
It is the **only** process that makes outbound calls to model providers. All
provider traffic goes through one egress path (one HTTP client, one DNS/SSRF
guard, one timeout policy, one kill switch).

Request pipeline for every chat or API call:

```
auth → workspace + model allowlist → model resolve (explicit or Auto)
  → anonymize (masked prompt) → screen (guardrails) → approvals (if tools)
  → adapter call (stream)
  → optional outbound screen → restore → usage metering + audit
```

Internal interfaces:

- `POST /internal/anonymize`, `POST /internal/restore` (see
  `anonymization.md`).
- `POST /internal/screen` (see `guardrails-probes.md`).
- `POST /internal/auto/plan` (Auto mode, see `chat-knowledge.md`).
- Public API: `POST /v1/chat/completions`, `POST /v1/responses`,
  `GET /v1/models` (details in `api.md`, prompt P9).

### 3.3 Provider adapter interface

Adapters turn the OpenAI-compatible internal request into each provider's
format and back. The rest of the platform speaks only the internal shape.

**Canonical request** (same fields as OpenAI chat completions, a subset):

```json
{
  "workspace_id": "ws_...",
  "request_id": "req_...",
  "model": "provider/model-id",
  "messages": [{"role": "user", "content": "Dear <PERSON_1>, ..."}],
  "tools": [],
  "stream": true,
  "max_output_tokens": null,
  "temperature": null,
  "metadata": {"conversation_id": "conv_...", "channel": "chat"}
}
```

**Canonical response** (non-streaming):

```json
{
  "id": "resp_...",
  "model": "provider/model-id",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "Dear <PERSON_1>, ...", "tool_calls": []},
    "finish_reason": "stop"
  }],
  "usage": {"input_tokens": 120, "output_tokens": 45, "total_tokens": 165}
}
```

**Streaming:** the adapter calls `on_delta(text)` for each text piece and
`on_tool_call_delta(...)` for tool calls, then returns the final usage block
(or `null` when the provider sends none). The gateway wraps deltas into OpenAI
SSE events (`data: {...}\n\n`, then `data: [DONE]\n\n`).

**Adapter contract** (language-neutral; our gateway is TypeScript):

| Member | Contract |
|---|---|
| `id` | Provider id, e.g. `openai`, `anthropic`, `google`, `ollama`, `openai_compatible:acme`. |
| `kind` | `openai_compatible \| anthropic \| google \| ollama`. |
| `chat(req, handlers, signal)` | Sends the canonical request upstream. Returns final usage and finish reason. Must stop on `AbortSignal`. |
| `mapError(err)` | Maps any upstream failure to our error codes (see 3.6). Never returns or logs key material or raw provider bodies that may contain it. |
| `health()` | Light check for the admin page: `ok \| degraded \| down`. |

Rules:

- Only the adapter sees a provider key. It gets the key from a key reference
  at call time (3.5), not from the request object.
- Every adapter takes a timeout: connect 10 s, first token 60 s, total 120 s
  (workspace-configurable, hard max 10 min for Deep Research jobs).
- System messages: if a provider needs a separate system field, the adapter
  moves `role: "system"` there. No other role changes.
- Tool calls: canonical OpenAI `tool_calls` shape in both directions. If a
  provider lacks a feature (tools, images, streaming), the adapter returns
  `400 unsupported_feature` instead of silently dropping it.
- Adapter modules are registered in one map by `kind`. Adding a provider means
  adding one adapter module, one registry entry per model, and its test.

### 3.4 Model registry as config

The model catalogue is a versioned config file in the repo
(`config/models.yaml`). The running copy is loaded at start and hot-reloaded on
admin change. Every request stores `registry_sha` (first 12 hex of the file
hash) in its metering record. No model ID, price or capability is hard-coded in
code.

```yaml
registry_version: 1
providers:
  - id: openai
    kind: openai_compatible
    base_url: https://api.openai.com/v1
    api_key_ref: vault://providers/openai
  - id: anthropic
    kind: anthropic
    base_url: https://api.anthropic.com
    api_key_ref: vault://providers/anthropic
  - id: ollama-local
    kind: ollama
    base_url: http://ollama:11434
    api_key_ref: null
    private_network: true

models:
  - id: openai/gpt-example
    group: public            # public | open | uae | byo
    family: OpenAI
    context_window: 128000
    max_output_tokens: 16384
    capabilities: [stream, tools, vision, structured_output]
    pricing_usd_per_mtok: {input: 2.50, output: 10.00}
    status: stable           # stable | preview | deprecated
    enabled_by_default: true
  - id: ollama-local/qwen-example
    group: open
    family: Qwen
    context_window: 32768
    capabilities: [stream, tools]
    pricing_usd_per_mtok: {input: 0, output: 0}
    status: stable
    enabled_by_default: false
```

Rules:

- `id` = `<provider_id>/<model_name>` and is unique. The API rejects unknown
  IDs with `404 model_not_found`.
- `group` echoes the four public groups (`public`, `open`, `uae`, `byo`) so
  the UI can label them.
- `pricing_usd_per_mtok` is optional. If missing or `null`, cost is recorded
  as `null` with `cost_status: "unpriced"` — never as 0. Zero is for local
  models.
- Bootstrap: the repo ships a small seed registry with our own test entries and
  one example per provider kind. It contains no vendor claim about catalogue
  size. Real providers are enabled by the admin with a key.
- A broken registry file blocks gateway start. It never starts with an empty
  or partial registry.
- **BYO endpoints** are stored in the database (not the repo file) and merged
  into the registry at load. Entry fields: `id`, `kind`
  (`openai_compatible | ollama`), `base_url`, `api_key_ref`, `models[]`,
  `private_network` (bool), `created_by`, `created_at`. Only a workspace admin
  can add one; creation is audited (`model.byo_added`).
- **SSRF guard on BYO endpoints:** only `https://` (or `http://` for
  `private_network: true`), no URL credentials, no redirects to other hosts,
  deny cloud metadata addresses (`169.254.169.254`, `fd00:ec2::254`) always,
  resolve DNS and re-check the IP on every connect, block link-local and
  loopback unless `private_network: true` (for a local Ollama/vLLM). Timeout
  5 s on connect. Same guard as the egress path required by the guardrails SPEC.

**Per-workspace allowlist and defaults:**

- Organisation allowlist = all enabled models with `enabled_by_default: true`
  plus any model an org admin explicitly enabled.
- Workspace allowlist = subset of the organisation allowlist. Empty means "use
  organisation allowlist". A workspace cannot contain a model the organisation
  disabled.
- Effective allowed set = organisation ∩ workspace. A request for a model
  outside it gets `403 model_not_allowed`, no upstream call.
- `workspace.default_model` must be in the effective set. If the default is
  later disabled, the workspace default is cleared and the UI asks the user to
  pick a model; requests that omit a model get `409 default_model_unavailable`.
- **Kill switch:** an admin disables a model or a provider. New requests get
  `403 model_disabled` (or `403 provider_disabled`). In-flight streams are
  cancelled at the next chunk and metered as `cancelled` with reason
  `model_disabled`. Audit event `model.disabled` / `provider.disabled`.
- `auto_mode.allowed_actions` (search, think_longer, make_file) and
  `auto_mode.candidates` (subset of the effective set) live in workspace
  settings and bind Auto mode (see `chat-knowledge.md`).

### 3.5 Key storage rules

- **Never logged:** provider keys, BYO keys and user subscription tokens never
  appear in application logs, audit events, metering records, error messages,
  stack traces, traces or analytics. A log redaction filter masks known key
  patterns (`sk-...`, `Bearer ...`, `x-api-key`, `Authorization`) and known
  stored key values before any log write. Tests assert this (T07).
- **Vault, not plain text:** at rest, keys are stored in the secrets store
  (v1: a dedicated secrets file or env-injected master key with
  AES-256-GCM-encrypted values in Postgres; later: OpenBao). The database
  stores only `api_key_ref`, a label and metadata. Nothing in the registry
  file holds a secret, only a `vault://` reference.
- **Write-only API:** when an admin saves a key, the API returns the reference
  and label only. `GET` never returns the secret, not even masked except a
  fixed label the admin typed. Replacing a key rotates it at once; the old key
  is deleted. Rotation is audited (`key.rotated`, no value).
- **Scope:** keys belong to an org, a workspace (BYO) or a user (personal BYO).
  A user's own key is used only for that user's requests. Revoking a key or
  banning a user (guardrails SPEC) makes it unusable on the next request.
- **Least exposure:** the gateway fetches the key from the secrets client just
  before the adapter call and passes it in memory. Keys are never sent to the
  browser, never put in URLs, and never included in prompts.
- **Anonymisation first:** keys are not part of the model call path for
  restore. The placeholder map and restore stay in the detection service; no
  key or map crosses to a provider.
- **Outbound TLS:** verify certificates on; minimum TLS 1.2; no option to turn
  off verification.

### 3.6 Errors and error shape

Errors use the OpenAI-compatible shape:

```json
{"error": {"message": "...", "type": "invalid_request_error", "code": "model_not_allowed", "param": "model"}}
```

| HTTP | `code` | When |
|---|---|---|
| 400 | `context_length_exceeded` | Prompt + max tokens exceed the model's window. |
| 400 | `unsupported_feature` | Model lacks tools, images, streaming or structured output. |
| 401 | `invalid_api_key` | Caller's OpenNodeShift key is missing, wrong or revoked. |
| 403 | `model_not_allowed` | Model is outside org ∩ workspace allowlist. |
| 403 | `model_disabled` / `provider_disabled` | Admin kill switch. |
| 404 | `model_not_found` | Unknown model id. |
| 409 | `default_model_unavailable` | No model in request and workspace default is off. |
| 429 | `rate_limited` | Our per-key limit, or upstream 429. Include `Retry-After`. |
| 451 | `policy_blocked` | Guardrail block (decision from policy service). |
| 502 | `provider_auth_failed` | Upstream rejected our stored key. Never show the provider body. |
| 502 | `upstream_error` | Other upstream 4xx/5xx. |
| 503 | `provider_unavailable` | Connect error or provider down. |
| 504 | `timeout` | Gateway timeout (first token or total). |

Upstream `401/403` becomes `502 provider_auth_failed` so the caller never sees
provider details. Upstream `429` is passed through as `429 rate_limited` with
the provider's `Retry-After` capped at 60 s. Errors are audited with the code
and provider id only — no body, no key.

### 3.7 Streaming

- Streaming is the default for chat and `/v1/chat/completions` with
  `"stream": true`. Events follow the OpenAI SSE format. A final chunk carries
  `usage` when the provider gives it; the gateway sends `[DONE]` last.
- Deltas pass through the restore streamer described in `anonymization.md`
  §3.7: hold back a trailing partial placeholder (max 64 chars) until the
  placeholder is complete or proven not to be one, then restore and emit.
  Never send a half-restored placeholder.
- If outbound guardrail screening is enabled for a workspace, the answer is
  buffered, screened, then released (no token-by-token streaming). The UI shows
  "checking answer". This is a visible tradeoff.
- If the client disconnects: abort the upstream request at once, meter the
  usage received so far or the estimated output tokens, write audit
  `gateway.request_cancelled`. No orphan provider call.
- Heartbeat: send an SSE comment `: ping` every 15 s while waiting for the
  first token, so proxies keep the connection open.
- A mid-stream upstream error ends the stream with one SSE `error` event in
  our error shape and no `[DONE]`; the partial answer is kept in the message
  with a visible "answer stopped early" banner and metered as `error`.
- Retries: no automatic retry after any token has been sent. Before the first
  token, the gateway may retry once on connect error, 502, 503 or 504 (not on
  400, 401, 403, 429, and not after a guardrail decision). Each attempt writes
  an `attempt` row; tokens are summed once per `request_id`.

### 3.8 Usage metering per request

One metering row per `request_id`, written on success, error, block and cancel:

```json
{
  "request_id": "req_...",
  "ts": "2026-12-16T10:00:00.000Z",
  "workspace_id": "ws_...",
  "user_id": "usr_...",
  "api_key_id": "key_...",
  "conversation_id": "conv_...",
  "channel": "chat | api | agent | bot",
  "requested_model": "openai/gpt-example",
  "auto_mode": false,
  "model_id": "openai/gpt-example",
  "provider_id": "openai",
  "input_tokens": 120,
  "output_tokens": 45,
  "tokens_source": "provider",
  "cost_usd": {"input": 0.0003, "output": 0.00045, "total": 0.00075, "status": "priced"},
  "latency_ms": 1830,
  "ttft_ms": 410,
  "outcome": "ok",
  "error_code": null,
  "registry_sha": "a1b2c3d4e5f6"
}
```

Rules:

- `tokens_source` = `provider` when the provider reports usage, else `estimate`
  (our tokenizer per model family). Estimates never pretend to be exact.
- Prices come from the registry entry at request time. `cost.status` is
  `priced`, `free` (local model with zero price) or `unpriced` (`cost_usd.total`
  is `null`).
- Blocked and policy-routed requests still write a row with 0 tokens and the
  decision in `outcome` (`blocked`, `routed`). Errors write 0 or partial
  tokens.
- Metering rows contain no prompt text and no answer text. They are the source
  for usage/cost reports and budgets (admin SPEC, P4).
- If the metering write fails, the gateway logs an error with the request id
  and queues the row for retry (local queue). A lost metering row is an alert.
- Idempotency: a client retry with the same `Idempotency-Key` (API SPEC, P9)
  returns the stored response and does not add a second metering row.

### 3.9 Failure modes

| Case | Behaviour |
|---|---|
| Registry file invalid or missing at start | Gateway refuses to start; clear log message; no fallback to empty registry. |
| Model unknown | `404 model_not_found`; no upstream call; metering `outcome=error`. |
| Model not in allowlist or disabled | `403 model_not_allowed` / `model_disabled`; no upstream call. |
| Default model disabled | Workspace default cleared; requests without `model` get `409 default_model_unavailable`; UI asks to pick. |
| Provider key missing or rejected | `502 provider_auth_failed`; admin alert; audit `gateway.provider_auth_failed`; key value never logged. |
| Provider timeout (first token 60 s, total 120 s) | Abort upstream; `504 timeout`; partial stream ends with `error` event; metering `outcome=error`. |
| Provider 429 | Pass `429 rate_limited` with capped `Retry-After`; no automatic retry loop; audit `gateway.rate_limited`. |
| Provider omits usage | Meter estimated tokens, `tokens_source=estimate`. |
| Model has no price in registry | Meter tokens; `cost_usd.total=null`, `status=unpriced`; admin sees an "unpriced models" list. |
| BYO endpoint unreachable or fails SSRF check | `503 provider_unavailable` or `400 invalid_endpoint`; nothing sent; audit `model.byo_error` (no key). |
| Model disabled mid-stream | Cancel upstream at next chunk; keep partial answer with banner; metering `outcome=cancelled`. |
| Metering store down | Request still completes; row queued to local spool; alert if spool > 1000 rows. |
| Restore service down after model call | Answer shown with placeholders and error banner (per anonymization SPEC); metering still written. |
| Secrets store down before call | `503 provider_unavailable` with code `secrets_unavailable`; no upstream call. |

## 4. Edge cases (design decisions)

| Case | Decision |
|---|---|
| Request names an alias (case or spacing differs) | IDs are exact-match, lower-case; aliases live in registry as `aliases[]`, resolved to one `id`. |
| Organisation disables a model that a workspace allowlist includes | Effective set drops it at once; workspace allowlist keeps the stale id but it is ignored and flagged in the admin UI. |
| Workspace allowlist contains a model the org never enabled | Rejected at save with `403 model_not_in_org_allowlist`. |
| Admin deletes a BYO endpoint used by an active conversation | Next turn gets `404 model_not_found`; the conversation keeps history and asks the user to pick another model. |
| BYO endpoint returns a model list different from the registry | Registry wins; the admin page shows the live list and offers to sync. |
| Two adapters for one provider id | Registry validation fails at start. |
| Streaming ends without a finish reason | Treat as upstream error: end with `error` event, mark message "stopped early", meter partial. |
| Usage block arrives with tool calls | Tool call output tokens are included in `output_tokens`. |
| Prompt fits input tokens but input + `max_output_tokens` exceed window | Reject with `400 context_length_exceeded` before calling upstream. |
| Model list request `GET /v1/models` | Returns only models in the caller's effective allowed set, in our own schema. |
| Key value pasted into a chat message | Masked as a secret by the anonymisation SPEC before reaching any model. |
| Same model returns `pricing` currency mismatch | Prices are stored in USD only; registry validates numbers, no currency field. |
| Kill switch for whole gateway | Admin "stop all outbound AI": every request gets `403 gateway_stopped`, including streams in flight (cancelled); audited. |
| Auto mode picks a model that was just disabled | Auto plan is re-validated at gateway; invalid plan falls back to workspace default or `409`. |

## 5. Test cases (≥10)

Tags: `O` = uses an observed public example, `D` = derived from an observed
sample or our design.

| # | Tag | Setup / Input | Expected |
|---|---|---|---|
| T01 | O | Registry loaded with seed entries; `GET /v1/models` as a member of workspace W. | Returns only models in W's effective allowlist; response includes id, group, family, context window, capabilities; no disabled models; no secret fields. |
| T02 | D | Workspace W allowed `[fake/a]`; request `POST /v1/chat/completions` with `model: fake/b`. | `403 model_not_allowed`; 0 upstream calls; metering row `outcome=error`, `error_code=model_not_allowed`. |
| T03 | O | Workspace default `fake/a`; chat UI sends a message with no model field; API call with no `model`. | Chat UI uses `fake/a`; API call returns `400 invalid_request_error` (API requires `model`). Then disable `fake/a`: chat UI shows picker; API call still `400`; no stale default used. |
| T04 | D | Admin disables `fake/a` while a stream from it is open. | New request → `403 model_disabled`; open stream cancelled at next chunk, `outcome=cancelled`; `gateway.request_cancelled` audit; audit `model.disabled` exists without any key. |
| T05 | O | Admin adds BYO OpenAI-compatible endpoint `https://api.example.test/v1` with key `K1`; chat request to `byo1/fake-model`. | Request reaches the fake endpoint with masked prompt; response returned; audit `model.byo_added`; metering `model_id=byo1/fake-model`. |
| T06 | D | Admin adds BYO endpoint pointing to `http://169.254.169.254/latest` (or a hostname that resolves to it). | Save rejected `400 invalid_endpoint` (private_network off), or connect blocked by SSRF guard; 0 requests sent; audit `model.byo_error`; no key in message. |
| T07 | D | Configure fake provider key `sk-test-SECRET-12345`; trigger provider 401, timeout and a normal call; capture all logs, audit rows, metering rows and client error bodies. | String `sk-test-SECRET-12345` appears nowhere; client sees `provider_auth_failed`; metering rows present. |
| T08 | O | Fake provider streams `Dear <PER`, then `SON_1>, hello` in two chunks; map has `<PERSON_1>` → `Sarah Malik`. | Client sees `Dear Sarah Malik, hello`; no partial placeholder ever emitted; final SSE chunk has usage; `[DONE]` last. |
| T09 | D | Fake provider returns usage 120 in / 45 out for `openai/fake` priced $2.50 / $10.00 per Mtok. | One metering row: in 120, out 45, `tokens_source=provider`, cost `input=0.0003`, `output=0.00045`, `total=0.00075`, `status=priced`; no prompt or answer text in row. |
| T10 | D | Fake provider streams an answer but sends no usage block. | Metering row has estimated tokens, `tokens_source=estimate`; completion still delivered. |
| T11 | D | Client aborts a stream after 3 chunks; fake provider stops on abort. | Upstream connection aborted; metering row `outcome=cancelled` with partial or estimated tokens; audit `gateway.request_cancelled`; no further provider chunks read. |
| T12 | D | Fake provider returns 429 with `Retry-After: 120`; another call returns 500; another times out at first token. | 429 call → `429 rate_limited`, `Retry-After` capped at 60; 500 → `502 upstream_error`; timeout → `504 timeout`; no upstream text leaked; metering outcomes `error`. |
| T13 | O | Fake adapter test: one provider kind returns a canonical response; unsupported feature (tools on a model without `tools` capability). | Canonical response matches the OpenAI-compatible shape; tool request to a non-tool model → `400 unsupported_feature`; 0 upstream calls. |
| T14 | O | Same conversation: turn 1 model `fake/a`, turn 2 model `fake/b`. | Each request goes to the stated model; metering rows show the two model ids; conversation history shared; no cross-contamination of placeholder maps. |
| T15 | O | Chat request for model `fake/a` with prompt containing `Sarah Malik` and request goes to a public cloud adapter. | Adapter receives `<PERSON_1>`, never `Sarah Malik`; metering row has no text; response restored to `Sarah Malik`. |
| T16 | D | Registry file has an invalid entry (duplicate provider id or non-numeric price); start gateway. | Gateway exits with a clear error naming the bad field; does not serve traffic; test with unknown price instead: starts, cost `null`, `status=unpriced`. |
| T17 | D | User A has personal BYO key `KA`, user B has none. User A calls, then user B calls with the same BYO model, then admin revokes `KA`. | User A's call uses `KA`; user B's call is refused (`403 model_not_allowed` or personal model not visible) and never uses `KA`; after revoke, user A's next call fails `502 provider_auth_failed` or `403`. |
| T18 | O | Model switch through the API: two `POST /v1/chat/completions` with the same key and base URL, `model` changed from `fake/a` to `fake/b`. | Both return OpenAI-compatible responses from the stated model; audit records `model_id` per request. |

Each test must also assert: no provider key or secret in logs, audit, metering,
error bodies or exports; every request writes exactly one metering row per
`request_id`; and the registry hash in the metering row matches the loaded
registry.

## 6. Open questions for Phase 2

- Which providers ship as first adapters? Proposal: one `openai_compatible`
  adapter (covers many clouds and hosts), one `ollama` adapter, and one native
  adapter (Anthropic or Google) to prove the interface. Add more after tests.
- Token counting: use a local tokenizer per family, or an approximate rule
  with a published error range? Proposal: local tokenizer for the families we
  ship; approximate estimate flagged `estimate` otherwise.
- Provider subscription login (Claude, ChatGPT/Codex) is documented by
  NodeShift. We leave it out of MVP because it depends on provider terms and
  brittle auth flows. Revisit with legal review.
- Do we show model prices and spend per message in the chat UI? Proposal:
  show tokens; show cost only when `cost_status=priced` and the user has the
  permission to see spend.
- How many BYO endpoints per workspace? Proposal: 10 in MVP, configurable.
- Should reasoning / "think longer" use the provider's reasoning flag, a
  different model, or a constrained prompt? Proposal: per-model capability
  flag `reasoning_effort` mapped per adapter; no model switch unless Auto mode
  chooses one (see `chat-knowledge.md`).
- Do we support automatic failover between providers? Proposal: no in MVP; the
  user or Auto mode picks another allowed model on error.

## 7. Evidence log

| Claim | Source | Tag |
|---|---|---|
| `+240` / `240+` models on UAE pages, chat page, platform page, global page, `llms-full.txt` (2026-12-16) | uae, uae/chat, uae/platform, llms-full.txt, global homepage | AI-RE / REA |
| Earlier `140+` global and `169` listed in `llms-full.txt` (2026-12-15) | `research/01-nodeshift-uae.md` | AI-RE |
| Four model groups and sampled model names | uae/chat page; REA accessibility evidence `ev_299e7bba…` | AI-RE / REA |
| `Some of the 240+ models`; `ModelRouter` demo component | uae/chat HTML fetch | AI-RE |
| Pick a model, compare side by side, set defaults; one-click or one-parameter switch | uae/chat, uae/platform, llms-full FAQ | AI-RE / REA |
| Auto mode picks model + search / think longer / make file; demo chips `Claude`, `Thinks longer`, `Reads 1 file` | uae/chat page; chips in HTML fetch; platform page "what Auto mode may do" | AI-RE / REA |
| Four demo messages incl. Arabic | uae/chat page; REA accessibility evidence | AI-RE / REA |
| Own models: OpenAI-compatible or Ollama endpoint; fine-tuned/internal models; subscriptions; provider API keys | uae/chat, uae/platform, llms-full FAQ | AI-RE / REA |
| OpenAI-compatible API `/v1/chat/completions` and `/v1/responses`, scoped keys, SDK base URL, one parameter switch | uae/platform, llms-full FAQ | AI-RE |
| Model governance: choose models, defaults, what Auto mode may do; admin switch off any model; gateway kill switch | uae/platform, llms-full compliance text | AI-RE |
| Public cloud models "anonymised first"; guardrail blocks before model; prompts not used for training; restore key stays in environment | uae/chat, llms-full FAQ/compliance text | AI-RE / REA |
| Public bundle: Vite + Astro, 21 scripts, 0 parse failures, 1 endpoint `/api/analytics`, no `/v1/` or model endpoints or gateway logic | REA `analyze-web-bundle` evidence `ev_c771538b…` | REA |
| Page capture: 1,969 DOM nodes, 1,056 accessibility nodes, 21 scripts, 51 resources, 0 console, 0 network | REA `inspect-web-page` evidence `ev_299e7bba…` | REA |
| Adapter interface, registry schema, allowlist rules, key storage rules, errors, streaming, metering, failure modes, tests T01–T18 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
