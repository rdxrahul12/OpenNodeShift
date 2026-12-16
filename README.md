<div align="center">

# OpenNodeShift

**A free, open-source, self-hosted alternative to NodeShift — a private AI platform for regulated teams.**

Mask personal data before any AI model sees it. Enforce your AI policy on every prompt.
Audit everything. Run it anywhere. Integrate it with an OpenAI-compatible API.

English · [العربية (قريباً)](#roadmap) · [Docs](docs/GROWTH_PLAYBOOK.md) · [Goal](GOAL.md)

![License](https://img.shields.io/github/license/rdxrahul12/OpenNodeShift)
![Stars](https://img.shields.io/github/stars/rdxrahul12/OpenNodeShift?style=flat)
[![Build](https://img.shields.io/badge/build-coming%20with%20MVP-lightgrey)](#roadmap)

</div>

> **Status: planning phase.** The design, research, and build prompts are public in this repo.
> The first working MVP is next. Anything marked **Planned** below is not built yet —
> we never show a demo or a command that does not work today.

<!-- DEMO: replace this block with a real 20-40s GIF/video of the MVP the moment it runs.
     Rule: never fake a screenshot. See docs/GROWTH_PLAYBOOK.md Rule 1. -->

```
┌──────────────────────────────────────────────────────────────────┐
│  YOU TYPE      Email Sarah Malik at Acme Holdings about IBAN…    │
│  MODEL SEES    Email <PERSON_1> at <ORGANIZATION_1> about <IBAN_1>… │
│  YOU READ      Email Sarah Malik at Acme Holdings about IBAN…    │
│            Detect → Mask → Answer → Restore   (fail-closed)      │
└──────────────────────────────────────────────────────────────────┘
```

## Why OpenNodeShift?

Regulated teams (banks, finance, government, defence, health, legal) must not send
personal or confidential data to public AI models. NodeShift solves this as a closed
commercial product. OpenNodeShift gives the same protection as software **anyone can
run, audit, and integrate** — on their own server, in their own country, with no licence fee.

| | Closed AI platforms | OpenNodeShift (this repo) |
|---|---|---|
| Source code you can audit | No | **Yes** |
| Self-host on your server / air-gapped | Paid licence | **Yes, free** |
| Data masking before the model | Yes | **Yes (core, v1)** |
| Policy guardrails on every prompt | Yes | **Yes (core, v1)** |
| Bring your own model / API key | Yes | **Yes** |
| OpenAI-compatible API + MCP | Partial | **Yes (core, v1)** |
| Arabic + English first-class | Yes | **Yes (core, v1)** |

## Features

Status is honest. **Planned** means designed in [`GOAL.md`](GOAL.md), not built yet.

| Feature | Status |
|---|---|
| PII anonymization — detect, mask to `<PERSON_1>`, restore in reply, 200+ types, fail-closed | Planned (MVP core) |
| Security guardrails — plain-language policy probes, block or reroute | Planned (MVP core) |
| Multi-model gateway — Claude, ChatGPT, Gemini, open models, BYO keys/Ollama/vLLM | Planned (MVP core) |
| Admin — workspaces, roles, SSO, usage/cost, budgets, audit log to SIEM | Planned (MVP core) |
| OpenAI-compatible API (`/v1/chat/completions`, `/v1/responses`) | Planned (MVP core) |
| Knowledge base (RAG) with citations | Planned (phase 2) |
| Connectors (MCP servers, OpenAPI import, native tools) + approval before writes | Planned (phase 2) |
| Agents on schedule / webhook / event, with human approvals | Planned (phase 2) |
| Meeting assistant — record, transcribe, summarise, action items | Planned (phase 3) |
| Deployment — Docker one-server, Kubernetes/Helm, air-gapped, hybrid | Planned (MVP → phase 3) |
| Web app (EN/AR, full RTL) | Planned (MVP core) |
| Desktop / mobile apps, chat bots, browser extension | Planned (later) |

Full feature map of the reference product (67 features, public sources):
[`research/01-nodeshift-uae.md`](research/01-nodeshift-uae.md).

## Architecture

```
Clients ──► API Gateway ──► Detect PII ─► Mask ─► Probe-check ─► Model gateway ─► Providers
  web/API        │              │            │           │              ▲            (BYO keys /
                 │              └────────────┴───────────┘        anonymised      Ollama / vLLM)
                 ├── Workspaces / RBAC / SSO (Keycloak)
                 ├── Knowledge (RAG) · Agents · Connectors · Meetings
                 └── Audit log (every mask, block, route, approval) ──► SIEM export
```

One egress path to model providers. Detection before egress, restore after ingress.
If detection cannot run, the request **stops** — it is not sent raw. Details:
[`docs/PLAN.md`](docs/PLAN.md).

## Quickstart

> **Not runnable yet.** The MVP is the next milestone (see Roadmap). When it works,
> this section will hold one copy-paste command, tested on a clean machine:

```bash
# Coming with the MVP — tested first, published second. See docs/PLAN.md Phase 2.
# docker compose up  # (placeholder — do not run yet, there is no compose file)
```

Until then, you can read the full plan, research, and step-by-step build prompts:

- [`GOAL.md`](GOAL.md) — the goal and the clean-room rules
- [`research/01-nodeshift-uae.md`](research/01-nodeshift-uae.md) — NodeShift research (public sources)
- [`research/02-reverse-engineer-anything.md`](research/02-reverse-engineer-anything.md) — the REA method
- [`docs/PLAN.md`](docs/PLAN.md) — architecture, phases, decisions
- [`prompts/MASTER_PROMPTS.md`](prompts/MASTER_PROMPTS.md) — P0–P12 build prompts, in order

## Roadmap

- [ ] **Phase 0** — REA tool setup, name/licence final check *(REA set up and verified; manual GitHub UI steps pending)*
- [ ] **Phase 1** — Feature SPECs from observed public behaviour *(anonymization, guardrails, model gateway + chat, admin/RBAC/audit, connectors + MCP, all 9 SPEC areas done: anonymization, guardrails, models + chat, admin/RBAC/audit, connectors + MCP, agents, meetings, deployment, API; next: MVP build)*
- [ ] **Phase 2 (MVP)** — anonymization + gateway + guardrails + admin/audit, Docker install
- [ ] **Phase 3** — knowledge base, connectors, agents with approvals
- [ ] **Phase 4** — meetings, clients, Helm/Kubernetes, air-gapped hardening
- [ ] **Phase 5** — vibe-coding agent, native apps, more connectors

## Contributing

Read [`CONTRIBUTING.md`](.github/CONTRIBUTING.md). Good first issues carry the
`good first issue` label. Arabic + English contributions are equally welcome.

## Security

Read [`SECURITY.md`](.github/SECURITY.md). Please report vulnerabilities privately —
never in a public issue.

## License

[AGPL-3.0](LICENSE) — see the file for the full text. Every third-party component
keeps its own licence; [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md) is the inventory.

---

*OpenNodeShift is an independent open-source project. It is not affiliated with or
endorsed by NodeShift. NodeShift is a trademark of its owner. All product facts in
`research/` come from NodeShift's public website, read on 2026-12-15.*
