# SPEC — Chat, Auto mode, search, memory, projects and knowledge base

Status: **Draft v0.1** (Phase 1, prompt P3). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's chat app, Auto mode, model compare,
   web search and Deep Research, memory and instructions, global search,
   folders, knowledge base and projects, and file generation, taken from public
   pages and from REA website analysis. Written in our words. No NodeShift
   code, page copy, or assets are copied.
2. **Our spec** (OpenNodeShift): our chat data model, Auto mode plan contract,
   search and citations, memory and instructions, global and semantic search,
   knowledge base and projects, file generation, failure modes and test cases.
   Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE` + `REA`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries. The public
client code of the chat page has no chat, search, memory or knowledge logic
(`REA`), so functional behaviour comes from public pages (`AI-RE`). Everything
we will build is our own design (`Rebuild`).

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/chat> | Public page text (`AI-RE`) + REA browser evidence (`REA`) | 2026-12-16 | Main behaviour facts: chat features, demo, model list, FAQ |
| <https://nodeshift.com/uae/platform> | Public page text (`AI-RE`) | 2026-12-16 | Chat & models area; Admin: model governance |
| <https://nodeshift.com/uae> | Public page text (`AI-RE`) | 2026-12-16 | Homepage: answers from your docs, files/decks/charts, chat sample |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | FAQ answers: documents, files, memory rules, sampling, citations |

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
- The public bundle has **no** chat, search, memory, knowledge or model
  endpoint and no matching logic. Static analysis does not execute JavaScript.
  The backend is not observed.
- Page capture: 1,969 DOM nodes, 1,056 accessibility nodes, 21 scripts,
  51 resources, 0 console events, 0 network requests during the window.
- Key page text confirmed in the captured accessibility text: the four sample
  messages, model family names (for example `Claude Fable 5.2`,
  `Falcon-Emirati`, `Jais 3`), `240+ models`, and the chat feature lines:
  `Pick a model, compare answers side by side and set your defaults`;
  `Custom instructions and memory, private to you`;
  `Find chats, files, projects, settings and teammates from anywhere`;
  `Sort chats into folders and find them by meaning, not keywords`;
  `Answers from your own documents, with citations, and reusable project setups`;
  `Reports, branded decks, dashboards and diagrams from a single prompt`;
  `Multi-step research reports with citations`.
- Some demo labels (`Thinks longer`, `Reads 1 file`, `Side by side`) appear in
  the page HTML fetch, not in the accessibility capture.
- The demo component names seen in page HTML: `ModelRouter` (model/Auto demo)
  and three `Features` blocks. These are marketing demo blocks; they do not show
  the real product logic.

Not in scope: NodeShift binaries, private APIs, logged-in areas, and any
non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 Chat surface `[AI-RE]` `[REA]`

The chat page has ten feature lines in its Chat & models area:

| # | Feature (observed label) | What the page says |
|---|---|---|
| 1 | Anonymised prompts and files | Names, IDs and secrets are masked before the model sees them. |
| 2 | 240+ models | Pick a model, compare answers side by side, set defaults. |
| 3 | Auto mode | Picks the model for each message, and whether to search, think longer or make a file. |
| 4 | Bring your own models | Add custom models, connect a Claude or ChatGPT/Codex subscription, or use provider API keys. |
| 5 | Web search and Deep Research | Multi-step research reports with citations. |
| 6 | Memory and instructions | Custom instructions and memory, private to the user. |
| 7 | Global search | `⌘K`: find chats, files, projects, settings and teammates from anywhere. |
| 8 | Folders and smart search | Sort chats into folders; find them by meaning, not keywords. |
| 9 | Knowledge base and projects | Answers from your own documents, with citations; reusable project setups. |
| 10 | Files, decks and diagrams | Reports, branded decks, dashboards and diagrams from a single prompt. |

The platform page lists the same features, plus Admin → **Model governance**
(choose models, defaults, what Auto mode may do).

The homepage shows a chat mock with a sidebar (New chat, Projects, AI call
assistant, Knowledge, Connectors, Anonymization Lab, Security analytics, Chats
list including one Arabic title) and the label `Every answer shows its source`
next to PDF, XLSX and DOCX file chips.

### 2.2 Chat demo on the chat page `[AI-RE]` `[REA]`

- Heading text: pick a message, or let it play.
- Four sample messages, one in Arabic:
  - `Summarise this 60-page supplier contract`
  - `What changed in UAE data rules this month?`
  - `Turn these sales figures into a chart`
  - `اكتب ردًا مهذبًا على هذا البريد` (write a polite reply to this email)
- Status line: `Auto mode picks for each message`.
- Result area: a model chip (`Claude`) and `And it` with two action chips
  (`Thinks longer`, `Reads 1 file`).
- A model chip row below: Claude, ChatGPT, Gemini, DeepSeek, Qwen, Llama,
  Mistral, Falcon, K2 Think, `240+ models`.
- The model list ends with `240+ models in total` and a note that cloud
  models are anonymised first, open-source models can run on your own servers,
  UAE-built models are Arabic-first, and own models are any OpenAI-compatible
  or Ollama endpoint.

### 2.3 Compare, defaults and model governance `[AI-RE]` `[REA]`

- Compare answers side by side is listed as a core chat feature.
- Defaults are set per workspace. Admin model governance controls enabled
  models, defaults, and what Auto mode may do (platform page).
- Model switching in the API is one parameter (llms-full FAQ).
- See `model-gateway.md` for catalogue details.

### 2.4 Web search and Deep Research `[AI-RE]` `[REA]`

- Web search is a tool the chat or Auto mode can use (`whether to search`).
- Deep Research: multi-step research reports **with citations**.
- The homepage and platform page mention research across trusted sources and
  answers with sources.

### 2.5 Memory and custom instructions `[AI-RE]` `[REA]`

- Custom instructions and memory are **private to the user**.
- `llms-full.txt` (UAE Central Bank matrix row) gives one example of a memory
  rule: a rule like "never remember account numbers" stops that data from
  being stored. The public pages do not say where an admin sets such rules.
- No public detail on how memories are created, shown, edited or deleted.

### 2.6 Global search, folders and smart search `[AI-RE]` `[REA]`

- **⌘K global search:** finds chats, files, projects, settings and teammates
  from anywhere.
- **Folders:** chats can be sorted into folders.
- **Smart search:** find chats by meaning, not only by keywords (semantic
  search).

### 2.7 Knowledge base and projects `[AI-RE]` `[REA]`

- Upload documents (FAQ in `llms-full.txt`: PDF, Word, PowerPoint, Excel and
  more) to a knowledge base. Answers come with citations the user can check.
- Homepage: "Every answer shows its source."
- Projects hold reusable project setups. `llms-full.txt` compliance sections
  mention role-based access to models and knowledge bases, and teams bringing
  documents into projects and knowledge bases.
- Guardrails SPEC records that retrieved knowledge base chunks are screened
  before the model sees them (security page).

### 2.8 File, deck and diagram generation `[AI-RE]` `[REA]`

- From a single prompt: reports, spreadsheets, branded decks, dashboards and
  diagrams (chat page; `llms-full.txt` FAQ says reports, spreadsheets, branded
  decks, dashboards and diagrams).
- White-label admin can brand presentations (platform page).
- The homepage says "Files, decks and charts made from a single prompt".

### 2.9 Anonymisation around chat and files `[AI-RE]` `[REA]`

- Chat feature 1 says prompts and files are anonymised before the model sees
  them.
- Masking covers chat, files, agents and the API (llms-full compliance text).
- Guardrails screen files, knowledge base and tool results (security page; see
  `guardrails-probes.md`).

### 2.10 What the public pages do not say (unknowns)

- How Auto mode decides: which rules or model, thresholds, cost/latency
  targets, and how the user sees or overrides the choice.
- What "think longer" does to a request, and how "make a file" picks a format.
- Compare limits: how many models at once, layout, shared vs separate context.
- Which search engine or index web search uses; how often results refresh;
  how Deep Research steps, time and cost are bounded.
- The citation format and how citation clicks are tracked or audited.
- How memory is created (automatic or user-asked), stored, scoped (workspace
  or account), expired, or deleted with the account.
- How admin memory rules (such as "never remember account numbers") are
  configured.
- How custom instructions combine with project instructions and admin rules.
- What ⌘K covers per role, and whether teammates' data is filtered by access.
- Which embedding model powers semantic search, and whether it runs locally.
- Knowledge base file limits, supported formats in full, chunking, re-index
  behaviour, and how source permissions are trimmed.
- How projects are shared and what a project contains besides instructions and
  documents.
- Output file formats for decks, dashboards and diagrams; whether generated
  files are screened for PII and how placeholders are restored inside a file.
- Retention, export and deletion of chats, files, memory and knowledge bases.

## 3. OUR spec (OpenNodeShift) — all `[Rebuild]`

### 3.1 Goals and non-goals

Goals:

- Give users one chat app with history, folders and projects, in English and
  Arabic (RTL).
- Make Auto mode a transparent, rule-based plan that admins can limit.
- Give every model answer the option of web search and a multi-step Deep
  Research report, with checkable citations.
- Keep memory and custom instructions private to one user, and never store
  secrets or PII in memory.
- Make global search and smart search fast and permission-safe.
- Make knowledge bases and projects answer from documents with citations, and
  screen and mask retrieved text before any model call.
- Create files (report, spreadsheet, deck, chart, diagram) from a prompt in a
  sandbox, with placeholders restored.

Non-goals for Phase 2: parity with NodeShift's chat polish (their exact demo,
meetings sidebar, connectors sidebar), a web search index of our own, and
automatic background memory without user control.

### 3.2 Data model

All tables carry `workspace_id`; every API checks workspace and role.

```
conversations(id, workspace_id, user_id, title, project_id?, folder_id?,
              model_id, auto_mode, routed_model_id?, placeholder_map_version,
              shared_with[], created_at, updated_at, deleted_at?)
messages(id, conversation_id, role [user|assistant|tool|system], content,
         content_format [markdown|json], model_id?, citations[],
         attachments[], decision?, tokens_in, tokens_out, created_at)
folders(id, workspace_id, user_id, name, position)
projects(id, workspace_id, name, description, instructions, default_model?,
         kb_ids[], member_ids[], created_by, created_at, updated_at)
memory_items(id, workspace_id, user_id, text, source_conversation_id?,
             created_at, expires_at?)
custom_instructions(workspace_id, user_id, text, updated_at)
search_index: Postgres full-text (tsvector) + pgvector embedding column on
              messages (user role messages only) and files
```

Rules:

- `messages.content` stores the **restored** text the user saw, encrypted at
  rest with a workspace data key. It is never written to logs, audit or
  metering. The placeholder map stays in the detection service
  (`anonymization.md` §3.3) and is not merged into message rows.
- Shared conversations expose content only to users listed in `shared_with`
  (or project members); everything else stays owner-only. Admin access follows
  the guardrails SPEC: metadata only unless policy allows more, and every view
  is audited.
- Deleting a conversation deletes its messages, its embeddings and its
  placeholder map (per anonymization SPEC TTL rules).
- Arabic titles and content are stored as UTF-8; search index uses the Arabic
  text-search config when available, else a normalized fallback.

### 3.3 Auto mode plan contract

`POST /internal/auto/plan` (called by the chat turn before the gateway call):

```json
{
  "workspace_id": "ws_...",
  "conversation_id": "conv_...",
  "user_id": "usr_...",
  "text_masked": "Turn these sales figures into a chart",
  "has_attachments": true,
  "attachment_types": ["xlsx"],
  "history_turns": 2,
  "allowed_candidates": ["provider/model-a", "provider/model-b"],
  "allowed_actions": {"search": true, "think_longer": true, "make_file": true}
}
```

Response:

```json
{
  "model_id": "provider/model-b",
  "actions": {"search": false, "think_longer": false, "make_file": "chart"},
  "reason_code": "intent_chart",
  "fallback_model_id": "provider/model-a",
  "rules_version": 1
}
```

Decision rules (deterministic first; no extra provider call is required):

1. Start from `workspace.default_model`, then `auto_mode.candidates`. Never
   return a model outside `allowed_candidates`.
2. Intent rules on the masked text (EN and AR keywords + attachment types):
   - spreadsheets/sales numbers + chart words → `make_file: "chart"` or
     `"spreadsheet"`.
   - "slides", "deck", "presentation" → `make_file: "deck"`.
   - "diagram", "flowchart" → `make_file: "diagram"`.
   - "compare", "summarise this contract", long document attached → prefer a
     model with a larger `context_window` from the candidates.
   - time-sensitive words ("this month", "latest", "news", "قواعد", "هذا
     الشهر") and search is allowed → `search: true`.
   - explicit reasoning words ("step by step", "think", "analyse deeply") and
     `think_longer` is allowed and the chosen model has the reasoning
     capability → `think_longer: true`.
   - code words → prefer a candidate flagged `coding: true` in the registry.
3. If a local classifier model is configured (`auto_mode.classifier`), it may
   refine `model_id` among the candidates. If the classifier fails or times
   out (150 ms), use the deterministic result. Never fail the turn for Auto
   mode.
4. `allowed_actions` false forces that action off, whatever the text says.
5. Every plan is stored on the message (`auto_plan`) and shown in a small
   "Auto chose: model · action(s)" chip. The user can override model or action
   before sending; the override is recorded.
6. A routed model from guardrails (`routed_model_id`) takes priority over Auto
   mode for the rest of that chat (per guardrails SPEC).
7. If the user disabled Auto mode for the conversation, use the chosen model
   and no automatic actions. Auto mode is on by default for a new chat when the
   workspace enables it; admin can set the default off.

### 3.4 Web search, citations and Deep Research

**Search tool** `search_web(query, count<=5)`:

- Runs only if workspace setting `web_search.enabled` and (for autonomous use)
  the user allowed it. It calls the configured search provider adapter
  (`searxng` self-hosted default; optional external provider with its own key
  in the vault). No provider is hard-coded.
- Returns `[{title, url, snippet, retrieved_at}]`. Fetching a result page is
  optional and goes through the egress guard (SSRF, size cap 2 MB, timeout
  10 s, text only).
- Inbound text from web pages is untrusted. It is screened at stage
  `tool_result` by the policy service (prompt-injection rules apply) before the
  model reads it. Masking is not applied to public web text unless it matches a
  detected entity type in the user's prompt map.
- Tool result text is wrapped as untrusted content, never as instructions.

**Citations:**

- Every answer sentence or bullet that uses a source carries a marker `[n]`.
- Citation object: `{n, title, url, accessed_at, snippet_hash}`. For internal
  knowledge, `{n, document_id, filename, page|slide|sheet, chunk_id}`.
- The UI shows citations as clickable chips; the final answer ends with a
  "Sources" list. If a cited URL was not in the search/retrieval results of
  this turn, the citation is dropped and a warning is logged (no invented
  sources).
- `llms-full` style "every answer shows its source" applies only when search or
  knowledge was used; a plain chat answer has no sources list.

**Deep Research** (job-based, async):

```
POST /api/research/jobs  {query, workspace_id, project_id?, max_steps?}
  → 202 {job_id, status: "queued"}
GET  /api/research/jobs/{id} → {status, progress_step, report, citations[]}
```

- Steps: clarify scope (1 pass) → search plan (3–5 queries) → search → read
  top pages → outline → draft → citation check → final report (markdown).
- Limits (workspace-configurable): max 8 steps, max 20 pages, max 5 minutes,
  token budget 150k input / 25k output, max 3 concurrent jobs per workspace.
- Each fetched page passes the guardrails `tool_result` screen and the
  outbound screen applies to the final report if enabled.
- The report lists all sources with URLs and access dates; unsupported claims
  do not get citations. On budget or time limit, the job returns what it has
  with status `partial` and a visible notice.
- Progress is visible step by step. Cancelling stops further calls and meters
  usage so far.

### 3.5 Memory and custom instructions

**Custom instructions** (per user, per workspace):

- One text field, max 4,000 characters, edited by the user, stored with the
  user's account. Injected into the system prompt section after the platform
  system prompt and before the user message.
- Order of system prompt parts: platform rules → workspace AI policy notice →
  project instructions → user custom instructions → memory items → retrieved
  knowledge chunks (untrusted wrapper) → chat history → current user message.
- Admin can disable custom instructions per workspace; the user's text is then
  not sent.

**Memory items** (per user, private):

- Created only by an explicit user action: "remember that ..." in chat, or the
  "Save to memory" button on a message. Our default: no silent automatic
  memory extraction. A workspace can enable "suggest memory" mode, which
  proposes an item for user approval after the turn.
- Before an item is stored: run the anonymisation detector and the policy
  probes on the candidate text. If PII or a secret is found, the item is
  refused with a message ("not stored: contains personal data"). The admin
  memory rule list (pattern list per workspace, e.g. account numbers, card
  numbers, passwords, or plain-language rules mapped to patterns) applies at
  write time and at read time.
- Memory text is plain user-facing content, scoped to one user in one
  workspace. It is never shared with other users or agents.
- On every request, memory items and custom instructions are part of the text
  that goes through anonymisation and guardrails like any other prompt part.
- User controls: list, edit, delete, clear all; each memory shows its source
  conversation. Deleting a conversation does not delete memory (the user
  confirmed it), but the source link is cleared. Account deletion removes all
  memory and instructions.
- Memory is not included in audit or metering. Admin reports show only a count
  of memory items (never text).

### 3.6 Global search, folders and smart search

**Global search** `GET /api/search?q=...&types=chats,files,projects,settings,people`:

- Runs across the caller's allowed scope only:
  - chats and files: the user's own, plus shared items, plus project items
    where the user is a member.
  - projects: the user's projects and project directory items they can see.
  - settings: only settings pages their role can open (UI routes filtered by
    the same permission check as the API).
  - people: workspace member names and handles only if the workspace directory
    is enabled for that role; emails shown only if the viewer can see them.
- Returns grouped results with title, snippet (masked if it contains detected
  PII), type, updated_at and a deep link. No result links to data the caller
  cannot open.
- `⌘K` (Ctrl+K on Windows/Linux) opens the same search box in the UI.

**Folders:**

- `folders` are per user. A conversation has at most one `folder_id`.
- Folder operations: create, rename, reorder, delete (moves chats to
  "Unfiled", never deletes chats).

**Smart (semantic) search:**

- Messages and file text are embedded with the workspace embedding model
  (local default, e.g. bge-m3 multilingual; registered as a model of kind
  `embedding` in the registry). Embeddings are computed on the **masked**
  text so raw PII is not sent to any external embedding endpoint.
- Query: embed the search text (after masking the query locally if it contains
  entities), then hybrid ranking = reciprocal rank fusion of Postgres
  full-text results and pgvector nearest neighbours (top 30 each → top 20
  combined).
- If no embedding model is configured or the index is not ready, smart search
  falls back to keyword search only and the UI says so.
- Embeddings are deleted with the message, file, or account. Re-indexing runs
  as a background job; index lag is shown for large imports.

### 3.7 Knowledge base and projects

**Knowledge base** (workspace-level, optionally attached to projects):

- `knowledge_bases(id, workspace_id, name, embedding_model_id, chunk_size=700,
  chunk_overlap=80, created_by)`.
- Accepted file types v1: PDF, DOCX, PPTX, XLSX, TXT, MD, CSV, HTML. Max
  50 MB per file, 20 files per import batch. Extraction runs locally.
- Document states: `pending → extracting → chunking → embedding → ready`, or
  `failed` with a reason code (`unsupported_type`, `encrypted_pdf`,
  `no_text`, `too_large`, `parse_error`). A failed file can be removed.
- Before storage and before embedding, each extracted chunk runs through the
  anonymisation detector. Stored chunks keep the original text encrypted at
  rest (so the user can read the source); the embedding is computed on the
  masked text.
- Retrieval for a turn: hybrid keyword + vector, top 8 chunks, minimum score
  threshold (default 0.35, workspace-configurable). **Permission trim:** only
  chunks from documents the calling user can access (workspace role, project
  membership, document-level allow list) are candidates.
- Retrieved chunks go through the policy screen at stage `knowledge_base`.
  Flagged chunks are withheld; if all are withheld, the answer says no allowed
  source was found.
- Allowed chunks are masked with the conversation's placeholder map (new
  entities get new placeholders that stay consistent for the whole chat),
  wrapped as untrusted content with their source label, and added to the
  prompt.
- Citations: each used chunk gets a number and shows document name and
  page/slide/sheet. Placeholders in the answer are restored by the normal
  restore path; citations show the original document name only to users who
  can open that document.

**Projects:**

- A project is a reusable setup: `name`, `description`, `instructions`
  (max 8,000 chars), optional `default_model`, attached `kb_ids[]`,
  `member_ids[]`.
- Starting a chat in a project applies its instructions (after platform
  rules), restricts the default model to the project default if set (still
  inside the workspace allowlist), and scopes automatic knowledge retrieval to
  the project's knowledge bases (the user may still attach another KB for one
  turn if they have access).
- Project membership grants access to the project's conversations and
  knowledge bases per role (owner, editor, viewer). Removing a member removes
  their access at once.
- Project templates can be duplicated inside a workspace (our "reusable
  setups"). Nothing is shared across workspaces unless an admin copies it
  explicitly (audited).

### 3.8 File, deck and diagram generation

Tool `create_artifact(kind, title, spec)` available to chat when the user asks
or Auto mode chooses `make_file`:

| Kind | Input `spec` | Output |
|---|---|---|
| `report` | title, markdown sections | DOCX and PDF |
| `spreadsheet` | columns[], rows[] or CSV text | XLSX (and CSV) |
| `deck` | outline: slides[{title, bullets[], notes?}] | PPTX (max 30 slides) |
| `chart` | chart type, data series | PNG or SVG |
| `diagram` | nodes/edges or Mermaid text | SVG (max 100 nodes) |

Rules:

- Generation runs in a sandboxed worker with no network access, 60 s timeout
  and memory cap. Templates are ours (no third-party brand assets).
- White-label branding (org name, logo, colours) from admin settings is applied
  to deck/report templates only for the workspace's own logo. If no logo is
  set, the neutral OpenNodeShift template is used.
- PII flow: the model sees masked data; the spec it returns is restored with
  the conversation map before the file is rendered. The generated file is then
  screened at stage `outbound_answer` (metadata/text) if outbound screening is
  on. The file is stored as an attachment the user can download; access follows
  the conversation's access rules.
- If generation fails, no partial file is offered; the user gets a clear error
  and the spec is kept in the message for a retry.
- Limits (workspace-configurable): max 20 MB per output, 5 artifacts per turn.
- The chat may also show a chart inline from the same spec.

### 3.9 Chat turn flow (summary)

1. Resolve conversation, workspace, role, project, model (Auto plan if on),
   fact of attachments.
2. Anonymise the new user text and any attachment text with the conversation
   map (fail-closed).
3. If Auto plan asks for search or knowledge, run search/retrieval, screen at
   `tool_result` / `knowledge_base`, mask new entities with the same map.
4. Assemble the prompt (order in 3.5) and run `/internal/screen` on the prompt.
5. Call the gateway (stream). Optional outbound screen. Restore stream.
6. Save the message, citations, Auto plan and usage (from metering); update
   the search index and embeddings (masked) in the background.
7. If the user asked to remember something, run the memory write checks
   (3.5).

### 3.10 Failure modes

| Case | Behaviour |
|---|---|
| Auto plan service down or slow (>300 ms) | Use workspace default model and no automatic actions; record `auto_plan_unavailable`; turn continues. |
| Auto mode returns a model outside candidates | Gateway re-validates; falls back to workspace default; audit `auto_plan_rejected`. |
| Web search provider down | Answer continues without search, with a visible "search unavailable" note; citations list empty. |
| Deep Research job hits time/step/token limit | Job ends `partial` with sources found so far and a notice; no invented citations. |
| Citation not found in this turn's sources | Marker removed, warning logged; answer still shown. |
| Embedding model down or missing | Smart search falls back to keyword search, or keyword-only mode; shown in UI. |
| Knowledge file fails extraction | Document state `failed` with reason code; other files continue; user can remove or re-upload. |
| Retrieved chunk is flagged by guardrails | Chunk withheld; if none remain, answer says no allowed source found; audit `guardrail.blocked` stage `knowledge_base`. |
| Memory contains PII or matches admin rule | Not stored; user sees the reason; no partial memory saved. |
| Custom instructions exceed 4,000 chars | Save rejected with field error. |
| Artifact generator fails or times out | No file; error shown; spec kept in message for retry. |
| Search result page fetch fails | Result stays as snippet only; no retry loop beyond one attempt. |
| User loses project access mid-chat | Next turn refuses project knowledge and project instructions; user can continue in a personal chat. |

## 4. Edge cases (design decisions)

| Case | Decision |
|---|---|
| User overrides the Auto-chosen model | User's model is used; Auto plan kept in message metadata with `overridden: true`; next message auto-plans again. |
| Workspace turns Auto mode off | Existing chats use the user-selected model; no automatic search or file actions. |
| User asks for a file kind we do not support | Model answers in text and offers the nearest supported kind (report, spreadsheet, deck, chart, diagram). |
| Arabic query in smart search | Query and index both normalized (diacritics, tatweel, Arabic-Indic digits) before keyword and vector matching. |
| Search query contains an email or phone | Query is masked locally before embedding and before the web search call; search still uses the masked text. |
| Knowledge base attached to two projects | Same chunks, permissions are the union of the user's access to the KB; document allow lists still apply. |
| Upload the same file twice to one KB | Second upload matches by sha256; returns the existing document with a notice, no duplicate chunks. |
| Delete a message that a memory item links to | Memory stays; source link cleared. |
| User edits custom instructions with PII | PII is masked at request time; the stored text stays as the user wrote it, encrypted at rest; UI warns not to put secrets there. |
| Shared conversation is opened by a viewer | Viewer sees restored text, not placeholders; viewer cannot change model or memory; audit `conversation.shared_viewed`. |
| Deep Research job cancelled | Partial report discarded unless already finished; tokens metered; status `cancelled`. |
| Search result from a blocked domain | Workspace domain allow/deny list applies before fetch; blocked domains are not fetched nor cited. |
| Two citations to the same URL | One source number reused. |
| Placeholder appears inside a generated deck or chart title | Restored before rendering; the restored text is checked for path characters in filenames (sanitized). |
| Embedding index is behind by many messages | Smart search marks recent messages as "not yet searchable"; keyword search still covers them from the DB. |
| Member removed from project while a Deep Research job runs | Job continues for its starter; subsequent queries only use sources the starter can still access; if access is gone, job ends `partial`. |

## 5. Test cases (≥10)

Tags: `O` = uses an observed public example, `D` = derived from an observed
sample or our design.

| # | Tag | Setup / Input | Expected |
|---|---|---|---|
| T01 | O | Workspace with Auto mode on, candidates `[fake/fast, fake/long]`; send `Turn these sales figures into a chart` with an XLSX attachment (demo message). | Auto plan: `make_file: "chart"`, model in candidates, `reason_code: "intent_chart"`; message metadata stores the plan; chart artifact generated; no model outside the candidate list. |
| T02 | O | Auto mode on; send `Summarise this 60-page supplier contract` with a PDF. | Auto plan prefers the candidate with the larger context window; a long-context model is required to accept the prompt; summary cites the document from the knowledge/attachment flow if used. |
| T03 | O | Auto mode on; send `What changed in UAE data rules this month?` (time-sensitive) with `search` not allowed in `allowed_actions`. | Plan has `search: false` regardless of the text; answer given with a note that search is off. With `search: true` allowed → plan has `search: true`. |
| T04 | O | Auto mode on; send the Arabic message `اكتب ردًا مهذبًا على هذا البريد`. | Intent rules recognise Arabic input; plan returns a model inside candidates and no unsupported action; answer in Arabic; RTL text stored correctly. |
| T05 | D | Auto mode off for the conversation; user selects `fake/a`; message contains "make a chart". | No Auto actions; request uses `fake/a`; no chart made unless the user asks the model to use the tool. |
| T06 | D | Auto plan returns `fake/not-allowed` (simulated bug); gateway receives the turn. | Request is refused by gateway model allowlist or falls back to workspace default with `auto_plan_rejected` audit; never calls the disallowed model. |
| T07 | D | User override: Auto plan says `fake/a`, user picks `fake/b` before sending. | Request uses `fake/b`; message stores `auto_plan.overridden=true`; next turn auto-plans again. |
| T08 | O | Web search on; prompt needs a current fact; fake search adapter returns 2 results and 1 fetched page with a prompt-injection sentence. | Injected page is flagged at `tool_result` and withheld; the other result remains; answer cites only real sources; citation objects have title, URL, accessed_at. |
| T09 | D | Model output contains `[3]` but only 2 sources exist in this turn. | Citation `[3]` removed; warning logged; answer shown without a dead citation; no "Sources" entry invented. |
| T10 | D | Deep Research job with fake search + fake model, step limit 2. | Job ends `partial`; report includes sources list with accessed_at; no claim cites a URL not in sources; usage metered; progress steps recorded. |
| T11 | O | User says "remember that my IBAN is AE070331234567890123456" (public IBAN sample). | Memory item refused: PII found; nothing stored; message tells the user it contains personal data; no IBAN in memory table, logs or audit. |
| T12 | O | Admin memory rule blocks account numbers (pattern set); user sends "remember that account number 331234567890123456" (or wording matching the rule). | Memory refused by admin rule; memory table unchanged; audit counts only, no text. |
| T13 | D | User asks "remember that I prefer short answers"; then a new chat starts. | Memory item stored (no PII); in a new chat by the same user in the same workspace, the item is injected; another user's chat does not see it; deleting the item removes it from the next prompt. |
| T14 | O | Custom instructions set by user: "Always answer in English bullet points"; admin turns custom instructions off for the workspace. | When on, system prompt order is platform → project → custom instructions → memory → knowledge → history; when admin turns it off, the user's text is absent from the upstream prompt. |
| T15 | O | Search for `contract` across chats/files/projects/settings/people as user A; user B has a private chat with `contract` in the title. | Results for A include only A's own, shared and project items plus settings/people A can see; B's private chat never appears; snippets containing PII are masked; settings results only for routes A's role can open. |
| T16 | O | Folder create, move chat to folder, delete folder. | Chat appears in folder; after folder delete the chat is `Unfiled` and not deleted; folder order kept per user. |
| T17 | D | Smart search: index 10 messages, including an Arabic message with an email; query contains a phone number; then disable the embedding model and repeat. | Keyword + vector results ranked by fusion, Arabic message found; phone in query is masked before embedding/search; with embedding model down the endpoint returns keyword results and marks `mode="keyword"`. |
| T18 | O | Upload a DOCX with 3 pages and a scanned (image-only) PDF to a knowledge base. | DOCX becomes `ready` with chunks and page metadata; scanned PDF becomes `failed` with `no_text`; other files continue. |
| T19 | O | Project P with instructions "Reply in formal tone" and KB with one document; ask a question answerable by the document. | Answer uses project instructions and cites the KB document with filename and page/sheet; the stored message shows citation; chunks sent upstream were masked and wrapped as untrusted. |
| T20 | D | Retrieved KB chunk matches a banned probe; another chunk is clean. | Flagged chunk withheld (audit `guardrail.blocked`, stage `knowledge_base`); clean chunk used and cited; if no clean chunk, answer says no allowed source was found. |
| T21 | D | User A requests the same KB chunk as user B, but A lacks document access (document allow list). | Retrieval for A excludes the chunk before scoring; A's answer cannot cite it; direct citation link returns 403. |
| T22 | O | Generate a deck (max 10 slides outline), then a chart from sales rows, then a diagram from Mermaid text. | PPTX file downloads and opens with 10 slides; chart PNG/SVG downloads; diagram SVG downloads; placeholders in titles restored; files stored as attachments with conversation access rules; sandbox made no network calls. |
| T23 | D | Deck generation with 40 slides requested and workspace limit 30. | Rejected or truncated to 30 with a visible notice; no file over limit; failure path returns clear error and keeps spec in the message. |
| T24 | D | Shared conversation viewed by a second user who is a viewer. | Viewer sees restored text; viewer cannot change model or memory; audit `conversation.shared_viewed`; no placeholder map data exposed. |

Each test must also assert: no raw PII or secrets in logs, audit, metering,
search index embeddings (computed on masked text) or generated file metadata;
fail-closed when anonymisation cannot run; and all audit events contain ids
only, never message text.

## 6. Open questions for Phase 2

- Embedding model default for English + Arabic: candidate bge-m3 or a
  multilingual e5 model, run locally. Benchmark recall on an EN/AR test set
  before claiming "smart search".
- Web search default: ship a SearxNG compose service as the local engine, or
  make web search off until an admin configures a provider? Proposal: ship
  SearxNG as an optional compose service; web search off by default until set.
- Memory behaviour: keep "explicit save only" as the default and add
  "suggest memory" as a workspace opt-in. Confirm with user testing.
- Auto mode classifier: start rules-only in MVP; add optional small local
  classifier later. Publish the rule table in docs so users can see why a model
  was chosen.
- Artifact formats: DOCX/PPTX/XLSX generation needs libraries in the sandbox;
  choose libraries with licences compatible with AGPL-3.0 and list them in
  `docs/THIRD_PARTY.md`.
- Conversation sharing: does v1 need link sharing outside the workspace?
  Proposal: no; internal sharing only in MVP.
- Search snippets that contain PII: mask at query time with a per-request
  ephemeral map; confirm in the Lab that no mapping is stored.
- How long do Deep Research job records and reports live? Proposal: report is
  a chat message; job rows deleted after 30 days.

## 7. Evidence log

| Claim | Source | Tag |
|---|---|---|
| Ten chat features (anonymised prompts/files, 240+ models, Auto mode, BYO, web search + Deep Research, memory + instructions, ⌘K, folders + smart search, knowledge base + projects, files/decks/diagrams) | uae/chat page; uae/platform; llms-full.txt | AI-RE / REA |
| Demo: `Auto mode picks for each message`, model `Claude`, actions `Thinks longer`, `Reads 1 file` | uae/chat page text + HTML fetch | AI-RE / REA |
| Four sample messages incl. Arabic `اكتب ردًا مهذبًا على هذا البريد` | uae/chat page; REA accessibility evidence `ev_299e7bba…` | AI-RE / REA |
| Pick model, compare answers side by side, set defaults | uae/chat page; REA accessibility evidence | AI-RE / REA |
| Admin model governance: choose models, defaults, what Auto mode may do | uae/platform | AI-RE |
| Web search + Deep Research: multi-step reports with citations | uae/chat, uae/platform, llms-full.txt | AI-RE / REA |
| Memory + custom instructions private to the user; example memory rule "never remember account numbers" | uae/chat, uae/platform, llms-full.txt CBUAE section | AI-RE / REA |
| ⌘K global search finds chats, files, projects, settings, teammates | uae/chat; REA accessibility evidence | AI-RE / REA |
| Folders and smart search by meaning, not keywords | uae/chat; REA accessibility evidence | AI-RE / REA |
| Knowledge base: upload PDF/Word/PowerPoint/Excel and more; answers with citations; reusable project setups | uae/chat, uae/platform, homepage, llms-full FAQ | AI-RE / REA |
| Files/decks/diagrams: reports, spreadsheets, branded decks, dashboards, diagrams from one prompt | uae/chat, uae/platform, homepage, llms-full FAQ | AI-RE / REA |
| Role-based access to models and knowledge bases; masking covers chat, files, agents and API | llms-full compliance text | AI-RE |
| Public bundle: Vite + Astro, 21 scripts, 0 parse failures, 1 endpoint `/api/analytics`, no chat/search/memory/knowledge logic | REA `analyze-web-bundle` evidence `ev_c771538b…` | REA |
| Page capture: 1,969 DOM nodes, 1,056 accessibility nodes, 21 scripts, 51 resources, 0 console, 0 network | REA `inspect-web-page` evidence `ev_299e7bba…` | REA |
| Data model, Auto plan contract, search/citations/Deep Research, memory rules, search index, knowledge pipeline, projects, artifact tool, failure modes, tests T01–T24 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
