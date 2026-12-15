# GOAL — Open-Source Alternative to NodeShift

> Status: Planning only. No product code yet. No new GitHub repo yet.
> Name: **TO BE DECIDED LATER** (working name in this folder: `PROJECT-TBD`)
> Date started: 2026-12-15

---

## 1. One-sentence goal

Build a **free, open-source, self-hostable alternative to NodeShift (UAE)** — a private
AI platform for regulated organisations — by studying NodeShift's **publicly visible
behaviour** with the Reverse Engineer Anything (REA) method, then rebuilding the same
services **clean-room** (our own code, our own name, our own brand) so that **anyone
can run it, use it, and integrate it** into their own systems.

## 2. Why

- Regulated teams (banks, finance, government, defence, health, legal) must not send
  personal or confidential data to public AI models (ChatGPT, Claude, Gemini, …).
- NodeShift solves this, but it is a closed commercial product: custom annual licence,
  talk-to-sales pricing, no public source code to self-host or audit.
- Many organisations — and individuals — cannot buy it, cannot audit it, or must keep
  data sovereign (in-country / on-premises / air-gapped).
- An open-source alternative gives everyone the same protection: run it on your own
  server, see exactly what code touches your data, and integrate it through open APIs.

## 3. What we will build (the services NodeShift provides)

NodeShift's core promise: **"Use Claude, ChatGPT, Gemini and 240+ AI models.
Compliantly."** — by anonymising sensitive data *before* it reaches any model, and by
enforcing the organisation's AI policy on every prompt, file and tool call.

Our alternative must provide the same services, in this priority order:

1. **Anonymisation (PII firewall)** — detect personal/confidential data, replace it
   with placeholders (`<PERSON_1>`, `<IBAN_1>` …) before any model sees it, restore the
   real values in the reply. Fail-closed. 200+ data types, Arabic + English first.
2. **Multi-model chat gateway** — one chat/API for many models (public cloud models
   and self-hosted open models), bring-your-own-keys or bring-your-own-model
   (OpenAI-compatible / Ollama endpoints), per-workspace model rules.
3. **Security guardrails (policy probes)** — the organisation writes its AI policy in
   plain sentences; every prompt/file/tool result is checked; block or reroute to a
   safer model; prompt-injection defence.
4. **Admin, identity and audit** — workspaces, members, custom roles/permissions,
   SSO (SAML/OIDC), usage & cost analytics, budgets/limits, full audit log export
   to SIEM.
5. **Knowledge base (RAG)** — answers from the organisation's own documents, with
   citations, permissions respected, files handled safely.
6. **Connectors & agents** — connect third-party tools (Microsoft 365, Google
   Workspace, Slack, Jira, GitHub, …) and any MCP server / HTTP API; agents on
   schedule/webhook/event triggers; human approval before any write/delete/send.
7. **Meeting assistant** — record/transcribe/summarise calls (Zoom, Teams, Meet,
   uploads), searchable transcripts, action items, fully on-premises option.
8. **Deployment anywhere** — cloud, single-server on-premises, hybrid, or fully
   air-gapped (no internet, self-hosted models only); Docker/Helm/Kubernetes.
9. **Clients & API** — web app first; OpenAI-compatible API
   (`/v1/chat/completions`, `/v1/responses`); desktop/mobile/chat-bots later.

Full feature-by-feature map: [`research/01-nodeshift-uae.md`](research/01-nodeshift-uae.md)

## 4. How we will build it — Reverse Engineer Anything (REA), clean-room

Source repos (topic page:
<https://github.com/topics/reverse-engineer-anything>):

- **Main tool — cloned in this repo:** `morluto/rea`
  (<https://github.com/morluto/rea>) → local copy in `references/rea/`
  MIT-licensed MCP server + CLI (`rea-agents`) that lets an AI coding agent inspect
  binaries, JS/Electron apps, .NET, APKs, firmware and **websites** without their
  source code, explain behaviour **with evidence**, and rebuild a version.
- Case-study lists that show the method in practice:
  `AIshihzong/awesome-reverse-engineer-anything`, `git-sanbu/awesome-rea`,
  `maluramichael/awesome-reverse-engineer-anything`.

**Our workflow per feature (the REA loop):**

1. **Ask one question** — e.g. "How does the anonymisation placeholder restore work
   across a multi-turn chat?"
2. **Observe public behaviour** — public website, docs, llms.txt, demo/lab pages,
   trial behaviour we are authorised to use. Record evidence (URL, date, screenshot,
   exact observed input→output). Never guess; mark unknowns as unknowns.
3. **Explain with evidence** — write a `SPEC` per feature: inputs, outputs, rules,
   edge cases, failure behaviour (e.g. fail-closed), limits.
4. **Clean-room rebuild** — a *different* implementer writes fresh code from the SPEC
   only. No NodeShift code, no copied assets/text/UI, no NodeShift name/logo/colours
   as branding. Same behaviour, our own implementation.
5. **Verify** — tests written from the SPEC (including the observed examples, e.g.
   masking an Emirates ID, an IBAN, an Arabic name) must pass before we call a
   feature done.

See [`research/02-reverse-engineer-anything.md`](research/02-reverse-engineer-anything.md)
and the reusable prompts in [`prompts/MASTER_PROMPTS.md`](prompts/MASTER_PROMPTS.md).

## 5. Principles — how anyone can integrate it

- **Open source from day one** (licence to be chosen before the public repo is
  created; candidates: AGPL-3.0 or Apache-2.0 — decision recorded in `docs/PLAN.md`).
- **Self-hostable anywhere:** one-server Docker install for small teams; Kubernetes
  Helm chart for larger installs; air-gapped mode with no phone-home, ever.
- **Bring your own model / key:** any OpenAI-compatible endpoint, Ollama, vLLM, or
  your own provider keys. No forced vendor, no lock-in.
- **Open APIs first:** OpenAI-compatible chat API, MCP server support, webhooks,
  REST admin API, audit export (syslog/CEF/JSON to SIEM).
- **Standards, not inventions:** SSO via SAML/OIDC (Keycloak/Entra/Okta), Postgres,
  S3-compatible storage, standard embedding/vector stores.
- **Arabic + English first-class** (full RTL), because the first users are in the UAE
  and the GCC. Other languages must work through the same pipeline, not as an afterthought.
- **Data never leaves silently:** detection before egress, fail-closed, every block/
  mask/route audited. If a component cannot run, the request stops — it is not sent raw.

## 6. Legal / ethical boundary (non-negotiable)

- We study **public behaviour and documentation only**. We do not obtain, copy, or
  decompile NodeShift's private source code, keys, or non-public systems, and we do
  not use unlawfully obtained binaries or leaked material.
- We use REA the way its own disclaimer directs: lawful research, education,
  interoperability, and analysis of software we are authorised to examine.
- Our product is an **independent alternative**: new name, new logo, new code, new
  text. Feature *ideas* (facts about how a workflow behaves) are documented; their
  expression (code, copy, design assets) is never copied.
- Trademarks belong to their owners. We will not call our product "NodeShift" or
  imply endorsement. Comparison pages, if any, will be factual and nominative only.
- Every third-party component we reuse keeps its own licence; we keep a licence
  inventory from the first commit.

## 7. Out of scope for v1 (explicit non-goals)

- Copying NodeShift's exact UI pixel-for-pixel or its marketing copy.
- 3,380 connectors on day one — v1 ships a small connector set + generic
  MCP/OpenAPI/HTTP connector so anyone can add their own.
- 240-model catalogue on day one — v1 ships the *gateway* (any OpenAI-compatible
  model works); catalogue entries are config, not code.
- Native iOS/Android/desktop apps in v1 — web app + browser extension later,
  API-compatible from the start.
- Certification claims (ISO 27001, SOC 2) — we provide the controls and audit
  evidence; we never claim certifications we do not hold.
- A hosted commercial service competing head-on with NodeShift — v1 is software
  people run themselves. (A hosted option may be considered later, by decision.)

## 8. Deliverables & order

| # | Deliverable | File / place |
|---|---|---|
| 0 | This goal + research + plan + prompts (done in this folder) | `GOAL.md`, `research/`, `docs/PLAN.md`, `prompts/` |
| 1 | REA tool cloned locally | `references/rea/` (see `references/README.md`) |
| 2 | Feature SPECs from observed behaviour (one per NodeShift feature area) | `research/specs/` (to create) |
| 3 | MVP: anonymisation + multi-model gateway + guardrails + admin/audit, Docker one-server install | new GitHub repo — **name decided later** |
| 4 | Knowledge base (RAG) + first connectors (MCP/OpenAPI generic) + agents with approvals | same repo |
| 5 | Meetings, vibe-coding agent, mobile/desktop clients, Helm/Kubernetes, air-gapped mode hardening | same repo |

## 9. Success looks like

- A team in the UAE (or anywhere) can `docker compose up` our platform on one server,
  connect Claude/Gemini/a local model, and chat — with personal data masked before it
  leaves and every action audited — **without paying a licence or reading our code first**.
- A developer can integrate it in an afternoon: OpenAI-compatible API, MCP support,
  webhooks, documented admin API.
- An auditor can verify the fail-closed property and the "no data leaves unmasked"
  property from our tests and logs, not from our promises.
- Contributors can add a connector, a PII type, or a model provider without touching
  the core.

## 10. Immediate next steps

1. Confirm the REA clone in `references/rea/` is complete (`references/clone-rea.log`).
2. Run REA setup for your agent (`npx rea-agents setup`, from a trusted folder —
   see `research/02-reverse-engineer-anything.md`).
3. Work through `prompts/MASTER_PROMPTS.md` in order: P0 research audit → P1
   anonymisation SPEC → P2 gateway SPEC → … one feature at a time.
4. Decide: project name, licence, and GitHub org/repo — only then create the repo.
5. Build MVP per `docs/PLAN.md`.

---

*Sources are listed in `research/01-nodeshift-uae.md` §9. All NodeShift facts in this
folder come from its public website (`nodeshift.com/uae`, feature pages, `llms-full.txt`)
read on 2026-12-15. NodeShift® is a trademark of its owner; this document is an
independent plan and is not affiliated with or endorsed by NodeShift.*
