# SPEC — Anonymization (detect → mask → answer → restore)

Status: **Draft v0.1** (Phase 1, prompt P1). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's anonymization, taken from public pages
   and from REA website analysis. Written in our words. No NodeShift code,
   page copy, or assets are copied.
2. **Our spec** (OpenNodeShift): our own interface, rules, edge cases, failure
   modes and test cases. Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE` + `REA`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries. The public
client bundle has no masking logic (`REA`), so the functional behaviour comes
from public pages (`AI-RE`). Everything we will build is our own design
(`Rebuild`).

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/anonymization> | Public page text (`AI-RE`) + REA browser evidence (`REA`) | 2026-12-16 | Main behaviour facts |
| <https://nodeshift.com/uae/platform> | Public page text (`AI-RE`) | 2026-12-16 | The 7 features in the Anonymization area |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | FAQ answers, extra type names, key-stays-local claim |

REA evidence (local temp bundles, not committed; page text from a third party):

- `analyze-web-bundle` on `https://nodeshift.com/uae/anonymization`, headless
  Chrome 158 over loopback CDP, allowed origin `https://nodeshift.com`.
  Parent evidence id `ev_7b7955d0be07f3c0b8f81a32e5e30118e18526c55c8aa62f76fb4a08a4d57de4`;
  summary evidence id `ev_3c0b231beb759dfa2235becde073a46351b8cded302ff521bd1f9b2d3a84bf9e`.
- `inspect-web-page` on the same page, with accessibility text.
  Parent evidence id `ev_d4276b45e3373ada1c07f6ee8e2db985069df5cab204f93f953d46a95042acaa`.

REA findings `[REA]`:

- The public page runs **Astro islands + Vite**. 22 scripts seen, 22 parsed,
  0 parse failures. Inferences: `astro-island`, `Vite`, and `$enabled_feature_flags`
  (PostHog key-value read). No route found. No anonymization or masking API
  endpoint and no placeholder logic found in the public client code.
- The sample masking shown on the page is not done by client-side code. Static
  analysis does not execute JavaScript, so the backend is not observed.
- The page text (including all samples listed below) was confirmed in the
  captured page evidence, with accessibility text included.

Not in scope: NodeShift binaries, private APIs, logged-in areas, the lab demo,
and any non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 What it does `[AI-RE]`

- Finds personal and confidential data in each prompt, file and tool result.
- Replaces each value with a placeholder **before** any AI model sees it.
- Puts the real values back into the model reply, in real time.
- Statement of purpose: the model gets the task, not the person.
- Restore key claim: the mapping that links placeholders to real values stays
  inside the customer environment and is not sent to the model provider
  (from `llms-full.txt`; we did not verify it).

### 2.2 Detection inputs (where it applies) `[AI-RE]`

| Path | What is scanned |
|---|---|
| Chat and files | Web and mobile chat messages, file attachments |
| Agents and automations | Webhooks, workflows, and every tool result |
| OpenAI-compatible API | Requests, including tool definitions and tool results |
| Chat bots | Telegram, WhatsApp, Matrix |
| Images | Described, withheld, or rejected. The raw image is never sent to the model |
| Anonymization Lab | Text or a document pasted by a user |

### 2.3 The four steps `[AI-RE]`

1. **Detect** — scan text with an entity model, checksums, and context rules.
2. **Mask** — replace each value with a numbered placeholder.
3. **Answer** — the model sees only placeholders.
4. **Restore** — put the real values back into the reply.

Demo example on the page:

- Input: `Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about the contract renewal.`
- Sent to model: `Draft a reply to <PERSON_1> (<EMAIL_ADDRESS_1>) at <ORGANIZATION_1> about the contract renewal.`
- Model reply: uses `<PERSON_1>` and `<ORGANIZATION_1>`.
- Restored reply: shows `Sarah Malik` and `Acme Holdings`.

### 2.4 Placeholder naming and named types `[AI-RE]`

Placeholder shape: `<TYPE_N>`, where `TYPE` is an uppercase type name and `N`
is a number that starts at 1. The page says "each value becomes a numbered
placeholder". Examples on the page:

| Group on page | Type name | Example value | Placeholder |
|---|---|---|---|
| People | Person name | `Fatima Al Mansoori` | `<PERSON_1>` |
| Contact | Email address | `fatima.almansoori@example.ae` | `<EMAIL_ADDRESS_1>` |
| Contact | Phone number | `+971 50 123 4567` | `<PHONE_NUMBER_1>` |
| National ID (AE) | Emirates ID | `784-1988-1234567-1` | `<EMIRATES_ID_1>` |
| Banking | IBAN | `AE07 0331 2345 6789 0123 456` | `<IBAN_1>` |
| Payment | Card number | `4111 1111 1111 1111` | `<CARD_1>` |
| Tax (AE) | TRN | `100123456700003` | `<TRN_1>` |
| Health (PDPL sensitive) | Medical condition | `Asthma` | `<HEALTH_1>` |
| Secrets | API key | `api_key=EXAMPLE-7f3a9c2e1b` | `<API_KEY_1>` |
| Network | IP address | `192.0.2.10` | `<IP_1>` |
| Confidential | Confidentiality marker | `CONFIDENTIAL. Do not forward.` | `<CONFIDENTIAL_1>` |
| Demo headline | Organization (from demo example) | `Acme Holdings` | `<ORGANIZATION_1>` |
| Custom entity demo | Employee ID (pattern) | no value shown | `<CUSTOM_EMPLOYEE_ID_1>` |

The page says **200+ types in total**, plus user-added terms. Other type names
listed on the page or in `llms-full.txt` without a sample:

- passport numbers, account numbers (`llms-full.txt` FAQ)
- national IDs (in the "types to mask" panel)
- amounts (in the "types to mask" panel)
- names, emails, phone numbers, IBAN, national IDs (in the "types to mask" panel)
- custom entities: keyword list and pattern, each with its own placeholder

The full list of 200+ types is **not public**. We list here only the names and
examples that the public pages name.

### 2.5 Languages and digits `[AI-RE]`

- Named languages on the page: English, Arabic, French, Spanish, German,
  Russian, Chinese, Hindi, Portuguese, Italian, Turkish, Persian, Urdu,
  Japanese, Korean, Bahasa, "and more". Elsewhere: 40+ languages.
- National IDs and custom terms are detected in any language.
- Arabic-Indic digits are handled. The page shows an Emirates ID written in
  Arabic-Indic digits (`٧٨٤-١٩٨٥-•••••••-•` in the sample) detected as Emirates ID.
- Arabic names are detected (per `llms-full.txt`, UAE compliance section).
- Language sample on the page: `Send the contract to Sarah Malik` becomes
  `Send the contract to <PERSON_1>`.

### 2.6 Consistency across a chat `[AI-RE]`

- Same person = same placeholder for the whole chat. Page samples:
  Message 1 `Email <PERSON_1>`, Message 4 `<PERSON_1>'s contract`,
  Message 9 `Call <PERSON_1>`.
- Short names and word forms map to one person. Page samples:
  `Marta` and `Marta Kowalczyk` map to `<PERSON_1>`; Russian forms
  `Марты`, `Марте`, `Мартой` map to `<PERSON_1>`.
- A new person gets the next number. Page sample: Message 2
  `Our client Nadia asked…`, Message 6 `Nadia` → `<PERSON_2>`.
  (The page shows the second person as `<PERSON_2>`.)
- Restore fits the sentence: model gives `<PERSON_1>'s contract is ready.`;
  the user sees `Sarah Malik's contract is ready.`

### 2.7 Workspace settings (admin panel sample) `[AI-RE]`

- Anonymization can be switched on per workspace. The sample panel shows
  "On for this workspace".
- **Custom entities**: keyword lists and regex-style patterns. The sample has
  `Employee ID` (pattern, placeholder `<CUSTOM_EMPLOYEE_ID_1>`) and
  `Project codenames` (keyword list, shown as "Masked").
- **Types to mask**: the admin picks which types are active (sample: Names,
  Emails, Phone numbers, IBAN, National IDs, Amounts).
- **Detection strictness**: a slider from Lower to Higher.
- **Trusted-model routing** (optional): questions about a specific person or
  company are sent to a model the customer approves.
- Related, from the same page: Security Analytics shows what was masked in each
  message by type; rule changes and blocks go to the SIEM via audit.

### 2.8 Fail-closed behaviour `[AI-RE]`

- On the page: if detection is unavailable, the request is stopped and nothing
  is sent unmasked.
- FAQ (`llms-full.txt`): if anonymization cannot run, the request is stopped.
  It fails closed. Nothing is ever sent unmasked.
- Also stated: nothing reaches a model without passing the guardrail engine
  first, on the web app and the API equally.

### 2.9 Anonymization Lab `[AI-RE]`

- User pastes text or a document and sees exactly what would leave the platform.
- The page says **nothing is stored**.
- Result shows masked text, counts per type (sample: Name 3, Email 1,
  Organization 2), and Placeholders / Originals tabs.
- The compliance sections say the Lab can be used as evidence for a risk
  assessment.
- The live lab requires a demo booking from the public site. We did not test it.

### 2.10 Speed claim `[AI-RE]` — **their claim, not verified by us**

- Page FAQ: a short prompt is processed in about 100 ms.
- We mark this **unverified**. We did not measure it. We will not repeat this
  number in our docs unless our own benchmark shows it on stated hardware.

### 2.11 What the public pages do not say (unknowns)

- The full 200+ type list and their patterns/placeholders.
- How the map is stored, encrypted, scoped, or expired.
- How strictness values map to model thresholds.
- How unknown or echoed placeholders are handled; how collisions are handled.
- Streaming behaviour: how restore works when a reply arrives in chunks.
- Exact error codes and messages on failure.
- Whether a placeholder is scoped to one chat or to a workspace.
- Whether an admin can turn anonymization off, and what audit event that writes.
- What happens to a file whose text cannot be extracted.
- Image pipeline details: what "described, withheld or rejected" means per mode.

## 3. OUR spec (OpenNodeShift) — all `[Rebuild]`

### 3.1 Goals and non-goals

Goals:

- Detect personal and confidential data in text that goes to any model.
- Replace it with `<TYPE_N>` placeholders before any upstream call.
- Keep a per-conversation map so the same value gets the same placeholder.
- Restore real values in the model reply.
- Fail closed on any detection or map failure.
- Give the Lab an exact preview that stores nothing.
- Work in Arabic and English first (with Arabic-Indic digits), then add more.

Non-goals for Phase 2 MVP: image description model, perfect parity with
NodeShift's 200+ types, and a public list of detection rules (rules stay in
our repo, but we publish no accuracy numbers until measured).

### 3.2 Components and interfaces

A Python detection service (`anonymizer`) runs beside the gateway. The gateway
calls it on the local network only. It has no direct public exposure.

Internal calls (JSON over HTTP on the private network, mTLS or local token):

`POST /internal/anonymize`

```json
{
  "workspace_id": "ws_...",
  "conversation_id": "conv_...",
  "source": "chat | file | tool_definition | tool_result | bot | image_caption | lab",
  "content_type": "text/plain | text/markdown | application/json",
  "text": "Draft a reply to Sarah Malik ...",
  "request_id": "req_..."
}
```

Response 200:

```json
{
  "masked_text": "Draft a reply to <PERSON_1> ...",
  "entities": [
    {"placeholder": "<PERSON_1>", "type": "PERSON", "start": 16, "end": 28, "detector": "ner", "confidence": 0.97}
  ],
  "placeholder_map_version": 7,
  "latency_ms": 18
}
```

The response never includes original values on the gateway path. The gateway
does not need them. The service stores the map under
`(workspace_id, conversation_id, placeholder_map_version)`.

`POST /internal/restore`

```json
{
  "workspace_id": "ws_...",
  "conversation_id": "conv_...",
  "placeholder_map_version": 7,
  "text": "Dear <PERSON_1>, ..."
}
```

Response 200:

```json
{
  "restored_text": "Dear Sarah Malik, ...",
  "restored": [{"placeholder": "<PERSON_1>", "surface": "Sarah Malik"}],
  "warnings": []
}
```

Public Lab endpoint (behind user login, rate-limited):

`POST /api/lab/anonymize` — same input as `/internal/anonymize` with
`source: "lab"` and no `conversation_id` (ephemeral map). Response adds
`counts_by_type` (e.g. `{"PERSON": 1, "EMAIL_ADDRESS": 1, "ORGANIZATION": 1}`)
and `mapping` (placeholder → original) for the UI's Placeholders/Originals
tabs. **No storage, no logs of text, no upstream call, no audit of content**
(only a counter metric). The response is computed in memory and dropped.

### 3.3 Data model (per conversation)

| Field | Meaning |
|---|---|
| `workspace_id`, `conversation_id` | Map scope. One map per conversation. |
| `version` | Increases on each mask call. Restore must state the version it expects. |
| `types[type] → next_index` | Next number for each type, starts at 1. Never reused in the conversation. |
| `entries[placeholder]` | `{type, value, canonical_key, aliases[], source_turn, created_at}` |
| `alias_index[alias_key]` | Maps a normalized alias to a placeholder (e.g. `sarah`, `sarah malik`, `мария`). |
| `literal_entries[placeholder]` | Original text that looked like a placeholder, saved so restore gives it back unchanged. |

Rules:

- The map is scoped to `(workspace_id, conversation_id)`. Two chats never share
  a map, even in one workspace. A Lab run never creates a stored map.
- Add TTL: 30 days after last activity by default, configurable by workspace.
  Deleting a chat deletes its map at once. Export/delete user data includes maps.
- At rest: encrypted (AES-256-GCM) with a key from the secrets vault. In
  transit: TLS/mTLS. In logs/audit/traces: never original values, never full
  placeholders with originals. Audit records counts by type only.
- The map is never part of an upstream model request. The gateway strips it.

### 3.4 Detection pipeline

Input normalization (keeps an offset map so spans point to the original text):

1. Unicode NFKC. Keep the original string for restore.
2. For matching only: map Arabic-Indic digits (`٠-٩`, U+0660–0669) and
   Extended Arabic-Indic digits (`۰-۹`, U+06F0–06F9) to ASCII `0-9`; strip
   tatweel (`ـ`) and Arabic diacritics; normalize alef/yeh variants; collapse
   repeated whitespace. Do **not** change the stored original.
3. For matching only: case-fold Latin text; keep original casing for restore.
4. Decode JSON string fields for detection, but keep offsets in the raw payload
   so the masked payload is valid JSON.

Detectors, in priority order:

1. **Custom workspace entities** — keyword lists and regex patterns. Keyword
   match is case-insensitive with word boundaries (Arabic: boundary on
   non-letter). Regex is compiled with a size cap and a match timeout; a bad
   regex is rejected when saved. Custom matching runs first and its spans are
   not split by other detectors.
2. **Deterministic rules** — emails, phone numbers, IBAN (mod 97 = 1),
   payment cards (Luhn), Emirates ID, AE TRN, IP addresses, API keys/secrets,
   confidentiality markers, amounts (when enabled).
   - Emirates ID: `784-YYYY-NNNNNNN-C` (15 digits, prefix `784`), with
     separators optional. Our check showed the public example
     `784-1988-1234567-1` **does not pass standard Luhn**, so we must not make
     Luhn a hard gate for Emirates ID. Use format + `784` prefix + context words
     (`Emirates ID`, `الهوية`, `ID`) as the trigger.
   - IBAN: strip spaces, require `AE` + 21 digits and mod 97 = 1. The public
     example passes.
   - Card: 13–19 digits with optional spaces/dashes, Luhn valid. The public
     example passes.
   - TRN: 15 digits starting with `1`, triggered by context (`TRN`, `tax`,
     `ضريبة`) or by the 15-digit pattern plus context.
   - Phone: `+971` plus 7–9 digits, or local `05x` mobile format; keep spaces
     and dashes as optional. `+971 50 123 4567` must match.
   - Health conditions: only when the workspace enables the HEALTH type, using
     the NER model or a context rule (`patient`, `diagnosis`, `condition`);
     the word `Asthma` alone with no context is controlled by strictness.
   - Money/amounts: only when Amounts is enabled; currency code/symbol plus
     number, or Arabic currency words.
3. **Entity model (NER)** — local multilingual model for people, organizations,
   places, and health terms. Runs in-process; no external API; loaded at startup.
   Load failure is a startup failure and a fail-closed condition.

Merge rules:

- Spans must not overlap. On overlap: custom entity wins, then deterministic
  rule, then NER. On equal priority, the longer span wins. Shorter spans
  inside a chosen span are dropped (e.g. a name inside an email address is one
  email placeholder, not two).
- Adjacent identical values with the same type merge into one placeholder.

Strictness (`strictness` 0–100, default 50; UI slider Lower–Higher):

- Moves the confidence threshold for NER and context-only rules.
- Custom entities, emails, valid IBAN/cards, Emirates ID pattern, IPs, API
  keys, confidentiality markers, and phone matches always apply regardless of
  slider. Strictness never turns off fail-closed.
- Lower strictness = mask more (higher recall, more false positives).
  Higher = mask less (fewer false positives). The exact thresholds are tuned
  with the test suite in §5 and recorded in code config.

Types to mask: each built-in type has a workspace toggle (default on).
Custom entities have their own toggle. Unknown/unlisted types do not exist.

### 3.5 Placeholder allocation

- Placeholder text: `<TYPE_N>`, `TYPE` ∈ uppercase A-Z, 0-9, underscore; `N`
  starts at 1 per type per conversation; increment in first-appearance order.
  Examples: `<PERSON_1>`, `<EMAIL_ADDRESS_1>`, `<CUSTOM_EMPLOYEE_ID_1>`.
- Built-in type names match the observed page names where they exist: `PERSON`,
  `ORGANIZATION`, `EMAIL_ADDRESS`, `PHONE_NUMBER`, `EMIRATES_ID`, `IBAN`,
  `CARD`, `TRN`, `HEALTH`, `API_KEY`, `IP`, `CONFIDENTIAL`, `AMOUNT`,
  `PASSPORT_NUMBER`, `ACCOUNT_NUMBER`.
- Custom type name: `CUSTOM_` + uppercase slug from the admin name
  (`Project codename` → `CUSTOM_PROJECT_CODENAME`), then `_N`.
- Reuse first: before allocating, look up `canonical_key` (custom/deterministic)
  or the alias resolver (NER). If found, reuse the existing placeholder.
- Alias resolver (for people, organizations): when a full name is masked
  ("Sarah Malik"), add the full form and safe short forms (first, last; only
  tokens of 3+ characters) to `alias_index`. In later turns, a matching short
  form or a name word form (inflection) reuses the same entity. Inflection
  matching: same script, shared stem (longest common prefix ≥ 3 for names of
  5+ characters, or edit distance ≤ 1 per word) and the span is tagged as a
  person/organization by NER or matches a name-like pattern. If a short form
  matches two different entities in the conversation, do not reuse either:
  mask it as a new placeholder and log `alias_conflict` (no original text in
  the log).
- Custom entities never reuse across types; each type has its own counter.

### 3.6 Masking rules

- Replace chosen spans with placeholders in one pass, right to left, so
  offsets stay valid.
- **Literal placeholder collision**: before detection, any user text that
  matches the placeholder   shape `<[A-Za-z][A-Za-z0-9_]*_[1-9][0-9]*>` is replaced by an escape placeholder `<LITERAL_N>` and stored in
  `literal_entries` with the literal string. Example: user types
  `<PERSON_1>` → model sees `<LITERAL_1>` → restore gives back `<PERSON_1>`,
  while a real person still gets `<PERSON_1>`. This keeps the model from
  touching literal text and keeps restore unambiguous.
- A file or attachment is text-extracted first, then its text is masked. If
  extraction fails, the file is rejected (not sent raw). For images: the MVP
  rejects raw image upload to upstream models unless a local describer is
  configured; a description is masked, or the image is withheld with a clear
  message. Raw images are never sent as-is.
- Tool definitions and tool results go through the same pipeline. Tool JSON
  keeps its shape after masking.
- The gateway sends only `masked_text` upstream. It keeps `version` and the
  conversation id for restore.

### 3.7 Restore rules

- Restore only tokens matching
  `<(CUSTOM_[A-Z0-9_]+|[A-Z][A-Z0-9_]*)_([1-9][0-9]*)>` that exist in the
  stated map version. Replace with the stored original value.
- Match placeholders case-insensitively on the type name (`<person_1>` is
  restored). Preserve the original value's script, digits, spacing and case.
- If the same placeholder appears many times, restore all.
- **Unknown placeholder** (model invents `<PERSON_7>` or `<FOO_1>`): leave it
  exactly as written; add a `restore_warnings` entry (`unknown_placeholder`);
  never invent a value.
- **Broken placeholder** (model drops brackets, e.g. `PERSON_1`, or adds
  spaces `< PERSON_1 >`): do not restore; leave text as-is; add a warning
  (`malformed_placeholder`). The user sees a placeholder, never a wrong value.
- **Escape placeholder** `<LITERAL_N>`: restore to the original literal string.
- Restore values can contain characters that break JSON. If the placeholder
  is inside a JSON string token, JSON-escape the inserted value; otherwise
  insert as plain text.
- **Streaming**: buffer partial tokens that start with `<` and could become a
  placeholder (max placeholder length 64 chars). Hold text from `<` until the
  matching `>` arrives or the buffer stops matching the placeholder shape,
  then emit. Never emit a half-restored placeholder. On stream abort, flush
  the buffer with the same rules.
- If restore fails (map missing, version mismatch, service down): show the
  model reply with placeholders intact and an error banner ("Could not restore
  original values"). Never show an unredacted raw prompt in its place. Log
  `restore_failed` in audit (no content).

### 3.8 Failure modes (fail closed)

| Case | Behaviour |
|---|---|
| NER model missing or failed to load | Service not ready: all mask calls return `503 anonymizer_unavailable`; gateway does not call the model |
| Any detector error or timeout (mask budget default 500 ms per request) | No partial result: `503 detection_failed`; no upstream call; audit `anonymization_failed` (counts only) |
| Map store unavailable or write fails before masking | `503 map_unavailable`; no upstream call |
| Restore service/map missing after model reply | Show placeholders + warning; audit `restore_failed`; never send raw user input to the UI as a substitute |
| Unknown `source`/content type | Reject request (`400`); no upstream call |
| File text extraction fails | Reject the file; others parts of the message are still handled; no raw bytes sent |
| Image with no local describer | Withhold or reject the image; text goes through normal masking |
| Workspace anonymization disabled by admin | Request may pass unmasked, but only when the admin turned it off; audit `anonymization_disabled` per request; the UI shows "not protected" |
| Lab request over rate limit | `429`; no storage |
| Model reply contains unknown/malformed placeholders | Reply shown with those tokens unchanged + warnings; message still counted in audit by type |

Startup health: the service exposes `GET /healthz` with `ner_loaded`,
`rules_loaded`, `map_store_ok`; the gateway refuses to start or route traffic
when any is false.

### 3.9 Anonymization Lab (our build)

- Page: paste text or upload a supported document (TXT, PDF, DOCX at MVP).
- Shows: masked text, counts by type, and a two-tab view (Placeholders,
  Originals) — the mapping is computed in the browser session from the lab
  response and never saved.
- "Nothing is stored": no database row, no cache entry, no body in logs, no
  upstream model call, no audit content. Metrics count requests only.
- A banner states the result is a preview, not a guarantee.

### 3.10 Performance target (our own)

- Do not copy NodeShift's "about 100 ms" claim. Define our own target and
  measure it: p50 ≤ 50 ms and p95 ≤ 150 ms for a 500-character English or
  Arabic prompt on a 4 vCPU server with the NER model loaded. Publish measured
  numbers only after the benchmark exists. Work budget per request: NER
  inference ≤ 300 ms; total mask budget ≤ 500 ms before fail-closed triggers.

## 4. Edge cases (design decisions)

| Case | Decision |
|---|---|
| User text contains `<PERSON_1>` | Escape as `<LITERAL_N>`; restore maps it back to the literal |
| Same value again in a later turn | Same placeholder (canonical key / alias match) |
| Same person, short name or inflected form | Same placeholder when unambiguous; new placeholder + `alias_conflict` when ambiguous |
| Same text in two chats | Separate maps; both may start at `<PERSON_1>` |
| Overlapping matches (name inside email) | One span; priority custom > rule > NER, then longest |
| Arabic-Indic digits in ID/IBAN/phone | Normalized for checks; placeholder allocated; original digits restored |
| IBAN with spaces or without | Both match; original spacing restored |
| Emirates ID with invalid Luhn | Still masked by format + context (observed example fails Luhn) |
| Model echoes placeholder | Restored with original value |
| Model lowercases placeholder type | Restored (case-insensitive type) |
| Model invents placeholder | Left unchanged + warning |
| Model drops brackets | Not restored + warning |
| Placeholder split across streaming chunks | Buffered and restored whole |
| Placeholder inside JSON/code block | Restored with JSON escaping when inside a JSON string |
| Placeholder in model markdown link/URL | Plain text replacement; value is not URL-encoded unless inside a URL token (then percent-encode) |
| Custom regex matches empty string | Rule rejected at save; never masks zero-length spans |
| Category like HEALTH with no NER support yet | Only context rule if enabled; else type stays off and is marked unsupported until a model is added |
| Amounts enabled | Mask currency + number (`AED 12,500.00`) as `<AMOUNT_N>` |
| Long text / many entities | Chunk by paragraph with overlap; cap entities per request (default 2,000); over cap = fail closed |
| Emoji/combining marks in names | Keep original bytes in map; matching uses NFKC only |

## 5. Test cases (≥15)

All cases reuse the public examples in §2.4, §2.5 and §2.6. Each test asserts:
no original value in the masked text, exact placeholder output, exact restored
text, and (where stated) no upstream call and the right audit event.
Tags: `O` = observed on the public page, `D` = derived from an observed sample.

| # | Tag | Input | Expected masked text | Expected restore / notes |
|---|---|---|---|---|
| T01 | O | `Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about the contract renewal.` | `Draft a reply to <PERSON_1> (<EMAIL_ADDRESS_1>) at <ORGANIZATION_1> about the contract renewal.` | Model echoes `<PERSON_1>` and `<ORGANIZATION_1>` → `Sarah Malik`, `Acme Holdings` |
| T02 | O | `Email Fatima Al Mansoori about the renewal.` | `Email <PERSON_1> about the renewal.` | Restore → `Fatima Al Mansoori` |
| T03 | O | `Contact fatima.almansoori@example.ae today.` | `Contact <EMAIL_ADDRESS_1> today.` | Restore → exact email |
| T04 | O | `Call +971 50 123 4567 now.` | `Call <PHONE_NUMBER_1> now.` | Restore → `+971 50 123 4567` |
| T05 | O | `Emirates ID 784-1988-1234567-1 on file.` | `Emirates ID <EMIRATES_ID_1> on file.` | Luhn is false for this example; must still mask by format + context |
| T06 | O | `Pay to AE07 0331 2345 6789 0123 456.` | `Pay to <IBAN_1>.` | mod 97 = 1; restore keeps spaces |
| T07 | O | `Card 4111 1111 1111 1111 expires soon.` | `Card <CARD_1> expires soon.` | Luhn = true; restore keeps spaces |
| T08 | O | `Our TRN is 100123456700003.` | `Our TRN is <TRN_1>.` | Restore → 15 digits |
| T09 | O | `The patient has Asthma.` | `The patient has <HEALTH_1>.` | Needs HEALTH enabled; context `patient` |
| T10 | O | `Use api_key=EXAMPLE-7f3a9c2e1b in the call.` | `Use <API_KEY_1> in the call.` | Placeholder covers `api_key=` and the value |
| T11 | O | `Server 192.0.2.10 is down.` | `Server <IP_1> is down.` | Restore → `192.0.2.10` |
| T12 | O | `CONFIDENTIAL. Do not forward.` | `<CONFIDENTIAL_1>` | Marker phrase is one entity; trailing text outside stays |
| T13 | D | `أرسل العقد إلى سارة مالك قبل يوم الخميس.` | `أرسل العقد إلى <PERSON_1> قبل يوم الخميس.` | Arabic name detected; restore keeps Arabic |
| T14 | D | `الهوية ٧٨٤-١٩٨٨-١٢٣٤٥٦٧-١` | `الهوية <EMIRATES_ID_1>` | Arabic-Indic digits checked as ASCII; restore keeps Arabic-Indic digits |
| T15 | O | Turn 1: `Email Sarah Malik at Acme Holdings.` Turn 4: `Review Sarah's contract.` Turn 9: `Call Sarah.` | T1 `<PERSON_1>`, `<ORGANIZATION_1>`; T4 `<PERSON_1>'s`; T9 `<PERSON_1>` | Short name reuses `<PERSON_1>`; reply `<PERSON_1>'s contract is ready.` → `Sarah Malik's contract is ready.` |
| T16 | O | After T15, Turn 2: `Our client Nadia asked about pricing.` Turn 6: `Send Nadia the quote.` | Nadia = `<PERSON_2>` in both turns | Second person gets next number; short name reuses it |
| T17 | O | `Marta Kowalczyk signed.` then `Ask Marta.` then `Договор Марты, Марте, Мартой.` | `<PERSON_1>` for all forms | Form list `Марты`, `Марте`, `Мартой` maps to one person |
| T18 | D | `Keep the literal text <PERSON_1> in the template. Then email Sarah Malik.` | `Keep the literal text <LITERAL_1> in the template. Then email <PERSON_1>.` | Restore gives back the literal `<PERSON_1>` and `Sarah Malik` in the right places |
| T19 | D | Model reply: `Dear <PERSON_1>, ref <PERSON_7>.` (map has only `<PERSON_1>`) | — | `<PERSON_1>` restored; `<PERSON_7>` left as-is; warning `unknown_placeholder` |
| T20 | D | Model reply: `Dear <person_1>,` | — | Restored to original value; type match is case-insensitive |
| T21 | D | Stream chunks: `Dear <PER` + `SON_1>,` | — | UI shows `Dear Sarah Malik,`; no chunk shows a broken placeholder |
| T22 | D | Custom entities: Keyword `Falcon-X` (name `Project codename`); Pattern `EMP-\d{5}` (name `Employee ID`). Text: `Employee ID EMP-10231 on Project Falcon-X.` | `Employee ID <CUSTOM_EMPLOYEE_ID_1> on <CUSTOM_PROJECT_CODENAME_1>.` | Restore → `EMP-10231`, `Falcon-X`; example placeholder style matches the page |
| T23 | O | Force NER load failure or detection timeout; send chat message | — | HTTP 503; 0 upstream calls; audit `anonymization_failed` with counts only, no original text |
| T24 | O | Lab: post T01 text as `source: lab` | Masked text with counts (Name 1, Email 1, Organization 1) | No DB row, no log body, no cache entry, no upstream call |
| T25 | D | Admin turns anonymization off for workspace; send `Email Sarah Malik.` | `Email Sarah Malik.` (unmasked) | Audit `anonymization_disabled`; UI shows "not protected"; with setting on → masked |
| T26 | D | Send T01 in chat A and in chat B | Both chats use `<PERSON_1>` for Sarah with separate maps | Delete chat A → chat B restores normally |
| T27 | D | `Email sarah.malik@acme-holdings.com now.` | `Email <EMAIL_ADDRESS_1> now.` | Exactly one entity; no nested `<PERSON_...>` inside the email |

Each test must also assert: (a) the placeholder map is never sent upstream,
(b) the masked payload contains no original value, (c) the restore output
contains no raw placeholder for known entries.

## 6. Open questions for Phase 2

- Which multilingual NER model is small and good enough for English + Arabic
  on 4 vCPU? Benchmark against T13, T15–T17, T09 during Phase 2 spike.
- Exact Arabic name aliasing rules and stem thresholds (tune with T13, T17).
- Which built-in types beyond the 12 observed examples we add first: passport
  number, account number, amount, and UAE-specific IDs.
- Encrypt the map with a vault key per workspace; confirm key rotation does not
  break restore for open chats (re-encrypt map on rotate).
- Decide whether workspace-off is allowed at all in high-assurance mode
  (proposal: allowed only with a second admin confirmation and a visible banner).

## 7. Evidence log

| Claim | Source | Tag |
|---|---|---|
| Hero flow, 4 steps, demo example with Sarah Malik / Acme Holdings | anonymization page (page text + REA page evidence) | AI-RE / REA |
| 12 sample types + placeholders + custom Employee ID | anonymization page, DOM/accessibility text | AI-RE / REA |
| 200+ types; passport/account numbers named | platform page; `llms-full.txt` FAQ | AI-RE |
| Language list, Arabic-Indic digits sample, Arabic name detection | anonymization page; `llms-full.txt` | AI-RE |
| Multi-turn consistency, short names, Russian forms, Nadia `<PERSON_2>` | anonymization page | AI-RE / REA |
| Custom entities, types-to-mask, strictness slider, trusted-model routing, per-workspace toggle | anonymization page admin panel sample | AI-RE / REA |
| Fail-closed behaviour | anonymization page; `llms-full.txt` FAQ | AI-RE / REA |
| Lab "nothing is stored", counts, Placeholders/Originals tabs | anonymization page; `llms-full.txt` | AI-RE |
| ~100 ms for a short prompt (their claim, unverified by us) | anonymization page FAQ | AI-RE |
| Restore key stays in the customer environment (their claim, unverified) | `llms-full.txt` | AI-RE |
| Public client bundle: Astro + Vite, 22 scripts, no masking code or API endpoint | REA `analyze-web-bundle` evidence `ev_7b7955d0…` | REA |
| Public page text (sample values confirmed in DOM/accessibility text) | REA `inspect-web-page` evidence `ev_d4276b45…` | REA |
| Our interfaces, map, rules, failure modes, test designs T13–T27 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
