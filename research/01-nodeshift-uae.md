# 01 — NodeShift (UAE): research notes from public sources

Read on 2026-12-15. Sources: nodeshift.com (UAE pages), feature pages,
`https://nodeshift.com/llms-full.txt`, pricing/about/deploy pages.
This is a summary of **publicly stated facts**, written for our clean-room plan.
It is not affiliated with NodeShift.

## 1. What the company is

- **NodeShift** — "Your Private AI Platform for Regulated Teams" / "Sovereign AI for
  regulated organisations".
- Founded in Silicon Valley by former Cisco colleagues **Andrey Surkov (CEO)** and
  **Mihai Mărcuță (COO)** (Oxford alumnus; ex-Microsoft, X/Twitter, Epic Games, Cisco).
  Team experience also includes Microsoft and X. 30+ team members, 2 office locations.
- US + UAE technology company; headquartered in **Abu Dhabi** per the UAE site footer;
  operational offices across the GCC (UAE, Qatar, Saudi Arabia, Bahrain).
- Raised **over USD 5M** from G42, Intel, Notion Capital, 10X Founders, Arca, Inovo,
  Oxford University (per llms-full.txt). Official G42 partner; selected by the UAE
  Ministry of Economy "Future 100" programme; featured by Forbes/TechCrunch/Intel.
- Deployed across GCC institutions: central banks, G42/Presight, data centres,
  ministries (UAE, KSA, Oman, Qatar, Bahrain, Kuwait, Jordan).

## 2. Core promise (their words, paraphrased)

Use Claude, ChatGPT, Gemini, Copilot and 240+ other AI models **compliantly**.
NodeShift is an **"AI firewall"**: it anonymises sensitive data in every prompt
**before** it reaches any AI model, enforces the organisation's AI policy on every
prompt/document/tool call, and audits everything. One login, one platform, one API —
instead of many separate AI subscriptions.

## 3. The platform — 67 features in 10 areas (platform page, UAE)

### Anonymisation (7)
- Detection engine scans each message, attachment and tool result (entity model +
  checksums + context rules).
- Mask & restore: values become placeholders like `<PERSON_1>`, restored in the reply.
- **200+ data types**: names, emails, phones, Emirates ID, IBAN, cards, AE TRN,
  health data, API keys/secrets, IPs, confidential markers, amounts, national IDs…
- All major languages (English, Arabic, French, Spanish, German, Russian, Chinese,
  Hindi, …40+); Arabic-Indic digits handled.
- Custom entities: admin keyword lists + regex patterns, per-type placeholders.
- **Anonymization Lab**: paste text/document, see exactly what would leave; nothing stored.
- **Fails closed**: if detection cannot run, request is stopped, not sent unmasked.
- Consistency: same person = same placeholder for the whole chat; short names and
  inflected forms (e.g. Russian cases) map to one entity; model reply placeholders
  are re-substituted naturally. ~100 ms for a short prompt (their figure).
- Covers: chat, files, agents/automations, API (incl. tool definitions/results),
  chat bots, images (described/withheld/rejected, never sent raw).

### Security guardrails (8)
- **Probes**: AI policy written as plain sentences (or uploaded PDF/DOCX/TXT policy);
  matched by meaning in any language. No keyword lists, no code.
- On flag: **block** (with policy notice) or **reroute** to a safer/fallback model.
- Prompt-injection/jailbreak guard, system-prompt leak detection, encoding tricks.
- Screens inbound (prompts, files, knowledge base, tool results, webhooks) and
  optionally outbound answers. Fail-open/closed is a setting (default fail-closed).
- Approval levels per connector (allow / ask / block per action); org-wide minimum;
  blocked actions are removed from the AI's toolset.
- Identity: SAML 2.0 SSO (Entra ID, Okta, AD FS, Keycloak), DNS-verified domains,
  SSO-group→role mapping, custom roles, Access Matrix, ban-user-everywhere.
- **Security Analytics**: flagged/safe counts, categories (jailbreak, policy
  violation, content leakage), who→model→tools traffic map; exports exclude message
  text and are themselves audited.
- Hardening: SSRF protection, isolated sandboxes, SBOM + AI-BOM per release.

### Admin & analytics (8)
- Workspaces per team/client + private workspace per person; members.
- Custom roles across 40+ permission families.
- Model governance per workspace: enable/disable, defaults, what "Auto mode" may do,
  bring your own models/keys/subscriptions.
- Usage & cost by model/user/workspace; spike detection.
- Budgets: token/USD caps, alerts at 80/90/95/100%.
- Audit: 590 audit actions, streamed to SIEM (QRadar, Splunk, Wazuh, ArcSight) via syslog/TLS.
- White-label: name, colours, logos, branded presentations.
- Mobile admin: members, models, SSO, usage, limits.

### Deployment (7)
- **Cloud (SaaS)** on Azure/AWS/GCP, managed updates.
- **On-premises**: whole platform on one server in the customer's data centre.
  Sizes: Small 4 vCPU/16 GB, Standard 8/32, Large 16/64. Single-tenant.
  Stack shown: Postgres, Redis, object storage, vector DB, OpenBao secrets vault,
  doc parsing, monitoring; single AI gateway egress with kill switch.
- **Air-gapped**: no outbound connections, self-hosted models only, offline signed licence.
- **Hybrid**: platform + PII detection on-prem; cloud models via secure gateway (anonymised first).
- **Kubernetes**: Helm chart (EKS/AKS/multi-node).
- Security by design: own TLS cert / Let's Encrypt / internal CA; hardened containers
  (no-new-privileges, dropped caps, seccomp, read-only FS); images pinned by digest;
  SBOM/SLSA/AI-BOM; controlled egress + SSRF protection + sandboxed code.
- Any model: OpenAI-compatible or Ollama endpoints, own embeddings, cloud models anonymised-first.

### Connectors (4 areas listed; 3,380 connectors claimed on UAE site)
- 3,000+ (site search says 3,380 in 21 categories): Microsoft 365, Google Workspace,
  Slack, Teams, Jira, Confluence (incl. Data Center), GitHub/GitLab, Salesforce,
  HubSpot, Notion, Zoom, databases, etc.
- MCP servers: plug in any MCP server.
- Custom APIs: any HTTP API, or import an OpenAPI spec.
- Approval controls: AI asks before write/delete/send (see guardrails).

### Agents & automation (6)
- Agents: own instructions, model, tools; shareable; run stats (tokens, success %).
- 4 triggers: manual, schedule (cron, any timezone), webhook (HTTP POST), event.
- Workflows: multi-step with human approval steps; agents can start agents.
- Output checks: describe a good result; system checks and retries until met.
- Safe unattended: approvals, screening, anonymisation on every run; every run audited;
  auto-pause after repeated failures; run limits (e.g. 50/day example).
- Import automations from Manus.

### Compliant vibe coding (5)
- Coding agent edits/tests/opens PRs from an isolated sandbox.
- Routines: scheduled coding prompts, each with its own PR.
- Team instructions at 3 levels + slash commands.
- BYO engine: org models, or own Claude Code/Codex subscription/API key.
- Mobile: start/follow sessions and routines from phone.

### Use it anywhere (5)
- Web, iOS, Android, Windows, macOS — one account; mobile connects to your on-prem server (QR/link, "On-premise" badge).
- Browser extension: record meetings from any tab, no bot.
- Chat bots: Teams, Slack, Telegram, WhatsApp, Matrix (E2E encrypted bot in own stack).
- **OpenAI-compatible API**: `/v1/chat/completions` and `/v1/responses`, scoped API keys.
- Arabic (full RTL) + 40+ languages.

### Chat & models (10)
- Anonymised prompts/files; 240+ models (UAE page; global/llms-full says 140+ / 169 listed —
  counts vary by page/date; treat as "140–240+").
- Model families: Claude, ChatGPT/GPT, Gemini, Grok, Mistral (public);
  DeepSeek, Qwen, Llama, Kimi, GLM, Gemma, gpt-oss (open);
  Falcon (TII), K2 Think + Jais (MBZUAI/G42), your own models (UAE-built highlight).
- Auto mode: picks model per message + whether to web-search, think longer, make a file.
- BYO models/keys/subscriptions (Claude, ChatGPT/Codex).
- Web search + Deep Research: multi-step reports with citations.
- Memory + custom instructions (private per user).
- Global search (⌘K), folders, semantic ("smart") chat search.
- Knowledge base & projects: answers from own docs with citations; reusable project setups.
- Files/decks/diagrams: reports, branded decks, dashboards, diagrams from one prompt.
- Side-by-side model comparison; per-workspace defaults.

### Meetings (7)
- AI call assistant joins Zoom, Google Meet, Teams to record.
- Transcripts (speaker names) + summaries + action items per call.
- Searchable transcripts: click a line to jump in the recording.
- Upload audio/video to transcribe.
- Browser-extension recording; calendar sync (Google/Outlook) auto-join.
- Fully on-prem recording/transcription/summarisation option.
- (llms-full adds: on-prem Arabic/English speech-to-text, compliance/risk signal
  detection, trend dashboards; ingestion via upload, Teams Graph, Zoom API/webhooks, drop-zone.)

## 4. Enterprise OpenClaw (llms-full.txt)

NodeShift also ships an enterprise-hardened build of the open-source **OpenClaw**
autonomous agent (WhatsApp/Telegram/Slack/etc. interface, tool execution), re-architected
inside its guardrails/RBAC/audit/on-prem runtime: governed tool calls, injection defence,
on-prem memory under access control, RBAC per skill, full audit, Arabic/English.
→ For us: our agent layer should likewise be governed; we can evaluate OpenClaw and
other OSS agent runtimes in Phase 0 instead of building agents from zero.

## 5. On-prem platform tech (llms-full.txt, their description)

KVM/QEMU hyper-converged stack, Kubernetes (MKS), NVIDIA GPU (MIG on Ampere/Hopper),
DRBD storage, WireGuard/TLS 1.3, eBPF, GitOps, OPA/Gatekeeper; PaaS DBaaS/cache/Kafka-compatible.
→ Only relevant to us as capability context: our OSS version targets Docker-first and
plain Kubernetes; we do not need to rebuild a hypervisor.

## 6. Pricing (public)

- Annual licence per seats, same price wherever deployed (cloud/on-prem/hybrid/air-gapped).
- Starter ≤50 seats; Enterprise ≥50 seats; Government & Defence (24/7 + onsite).
- All tiers: full model catalogue, all deployment modes, 24/7 support/SLA. Custom price, talk to sales.
- (llms-full also says per-user/month licensing with setup/upgrades included, custom
  integrations billed separately — pages differ; we do not need their pricing model.)

## 7. Compliance alignment (claimed)

UAE PDPL (Federal Decree-Law 45/2021) and other GCC PDPLs (KSA, Qatar PDPPL, Bahrain,
Oman, Kuwait), GDPR, ISO 27001, SOC 2 Type II, UAE Central Bank AI/tech guidelines,
CBB, QFC, NIST AI RMF; llms-full also mentions NIS2/DORA relevance for EU finance.
→ For us: implement controls + evidence (audit log, data-residency, access control);
never claim certifications we do not hold.

## 8. What this means for our build

| NodeShift service | Our v1 answer |
|---|---|
| Anonymisation (200+ types, mask/restore, fail-closed) | **Core.** Python detection service (rules + checksums + NER model), placeholder map per chat, restore on output. Lab page. |
| Guardrail probes (plain-language policy, block/reroute) | **Core.** Probe store + classifier path (guard model via any endpoint, or embedding/keyword fallback); per-workspace routing. |
| Multi-model gateway (240+, BYO, OpenAI-compat API) | **Core.** Provider adapters behind one OpenAI-compatible API; registry is config. |
| Admin/RBAC/SSO/audit/budgets | **Core.** Keycloak (OIDC/SAML), roles model, Postgres audit log, SIEM webhook/syslog export, usage metering. |
| Knowledge base/RAG | **Phase 2.** Ingest (PDF/DOCX/…) → chunk → pgvector/Qdrant; citations; permission-trimmed retrieval. |
| 3,380 connectors | **Phase 2 generic.** MCP client + OpenAPI/HTTP connector framework + ~10 native connectors; approvals per action. |
| Agents/workflows | **Phase 2.** Scheduler + webhook/event triggers, approval steps, run history/audit. |
| Meetings | **Phase 3.** faster-whisper (local) + diarisation option; upload-first, then bot/extension. |
| Vibe coding | **Phase 3.** Sandboxed coding agent opening PRs, using the same guardrails. |
| Desktop/mobile/bots | **Phase 3+.** Web/PWA first; bots via same API; native apps later. |
| Air-gapped/on-prem/K8s | **Core deployment goal.** Docker Compose one-server; Helm chart; offline images; no telemetry. |

## 9. Sources

- <https://nodeshift.com/uae> — hero, 240+ models, 3,000+ connections
- <https://nodeshift.com/uae/platform> — all 67 features, 10 areas
- <https://nodeshift.com/uae/anonymization> — detect/mask/restore, 200+ types, lab, fail-closed
- <https://nodeshift.com/uae/security> — probes, block/reroute, approvals, SSO, analytics
- <https://nodeshift.com/uae/chat> — models, auto mode, BYO, knowledge, files/decks
- <https://nodeshift.com/uae/admin> — model governance, budgets, usage
- <https://nodeshift.com/uae/deploy> — cloud/on-prem/air-gapped/hybrid, K8s/Helm, stack, server sizes
- <https://nodeshift.com/uae/connectors> — 3,380 connectors, 21 categories, MCP/OpenAPI
- <https://nodeshift.com/uae/agents> — triggers, workflows, output checks, approvals
- <https://nodeshift.com/uae/meetings> — recording, transcripts, summaries, on-prem
- <https://nodeshift.com/uae/pricing>, <https://nodeshift.com/uae/about> — tiers, founders, offices
- <https://nodeshift.com/llms-full.txt> — modules, OpenClaw, on-prem stack, compliance, model list (169)
- <https://nodeshift.com/> — global positioning, governance layer, compliance list

*Note: model counts differ between pages (140+ global, 169 in llms-full, 240+ UAE).
Record this variance; do not copy a number into our marketing without checking.*
