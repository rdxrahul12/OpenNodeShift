<div align="center">

# OpenNodeShift

**A free, open-source, self-hosted alternative to NodeShift — a private AI platform for regulated teams.**

Mask personal data before any AI model sees it. Enforce your AI policy on every prompt.
Audit everything. Run it anywhere. Integrate it with an OpenAI-compatible API.

English · [العربية](README.ar.md) · [Docs](docs/PLAN.md) · [Goal](GOAL.md)

![License](https://img.shields.io/github/license/rdxrahul12/OpenNodeShift)
![Stars](https://img.shields.io/github/stars/rdxrahul12/OpenNodeShift?style=flat)
[![Build](https://img.shields.io/badge/build-coming%20with%20MVP-lightgrey)](#roadmap)

</div>

> **Status: v0.1.0 MVP core.** The detection service (rules + local English NER),
> the OpenAI-compatible gateway, guardrails probes, a minimal English web chat page,
> the admin API and the audit log are in this repo and tested locally (84 tests).
> Everything else marked **Planned** below is not built yet — we never show a demo or
> a command that does not work today. The Docker Compose stack and live Postgres tests
> (including encrypted map rows) were verified on 2026-12-17, and the Python start
> commands in Quickstart are tested.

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
| English first-class | Yes | **Yes (core, v1)**; Arabic planned |

## Features

Status is honest. **Planned** means designed in [`GOAL.md`](GOAL.md), not built yet.

| Feature | Status |
|---|---|
| PII anonymization — detect, mask to `<PERSON_1>`, restore in reply, fail-closed | **MVP core**: rules for IDs/IBAN/cards/phones/emails/TRN/keys/IP, local English NER (spaCy `en_core_web_sm`) plus heuristic names, per-chat map, Postgres map encryption |
| Security guardrails — plain-language policy probes, block or reroute | Shipped (MVP core) |
| Multi-model gateway — `/v1/chat/completions`, `/v1/responses` + `/v1/models`; echo, OpenAI-compatible, Anthropic and Google adapters | **MVP core, partial**: streaming (SSE), stored responses, per-key rate limits, token budgets; no Auto mode model choice or USD pricing yet |
| Admin — workspaces, roles, SSO, usage/cost, budgets, audit log to SIEM | **MVP core, partial**: roles, access matrix, audit query and JSON/CSV export, usage summary, token budgets with admin keys; no login/SSO, cost pricing, alert thresholds or SIEM export yet |
| OpenAI-compatible API (`/v1/chat/completions`, `/v1/responses`) | **MVP core**: chat completions, responses, streaming, stored responses, models list; platform `/api/v1` partial (audit, roles, access matrix, usage, budgets) |
| Knowledge base (RAG) with citations | Planned (phase 2) |
| Connectors (MCP servers, OpenAPI import, native tools) + approval before writes | Planned (phase 2) |
| Tests from SPEC examples | **MVP core**: 84 tests pass (`python -m unittest discover -s tests`); the 4 Postgres tests ran and passed against live Postgres |
| Agents on schedule / webhook / event, with human approvals | Planned (phase 2) |
| Meeting assistant — record, transcribe, summarise, action items | Planned (phase 3) |
| Deployment — Docker one-server, Kubernetes/Helm, air-gapped, hybrid | Planned (MVP → phase 3) |
| Web app | **MVP core, minimal**: English chat page at `http://127.0.0.1:8080/`. No admin screens yet |
| Desktop / mobile apps, chat bots, browser extension | Planned (later) |
| Audit log — one row per request, counts and hashes only, no raw PII | **MVP core** (JSON lines file) |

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

## Quickstart (MVP core)

What runs today: anonymisation (detect → mask → restore) in front of an
OpenAI-compatible `/v1/chat/completions` endpoint, plus one audit row per request.
No external AI key is needed to try it: the default provider is a local `echo`
provider that returns the masked text so you can see what a model would get.

### Option A — Docker Compose

```bash
cd deploy/compose
cp .env.example .env        # put your own random key in ONDS_API_KEYS
./install.sh                # or: docker compose up -d --build
curl -s http://127.0.0.1:8080/healthz
```

### Option B — plain Python (3.12, no third-party packages)

```bash
# terminal 1: detection service (internal only)
ONDS_DETECT_PORT=8010 python services/detect/app.py

# terminal 2: gateway
ONDS_API_KEYS=onds_sk_dev_change_me ONDS_DETECT_URL=http://127.0.0.1:8010 \
  ONDS_GATEWAY_PORT=8080 python services/gateway/app.py
```

Try it:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Draft a reply to Sarah Malik (sarah.malik@acme-holdings.com) at Acme Holdings about Emirates ID 784-1988-1234567-1."}]}'
```

- The provider receives placeholders: `<PERSON_1>`, `<EMAIL_ADDRESS_1>`,
  `<ORGANIZATION_1>`, `<EMIRATES_ID_1>`.
- You get the real values restored in the reply.
- `audit.jsonl` gets counts by type only — no raw values, no request text.
- If the detection service is down, the gateway returns `503 detection_unavailable`
  and never calls the provider (fail closed).

Open the chat page in a browser: <http://127.0.0.1:8080/>. Click **Settings**,
paste your API key (`ONDS_API_KEYS`), pick a model and send a message.

Streaming and the Responses API work the same way:

```bash
curl -sN http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","stream":true,"messages":[{"role":"user","content":"Email Sarah Malik"}]}'

curl -s http://127.0.0.1:8080/v1/responses \
  -H "Authorization: Bearer onds_sk_dev_change_me" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","input":"Email Sarah Malik at Acme Holdings."}'
```

Optional admin API: set `ONDS_ADMIN_KEYS` to a separate key, then:

```bash
curl -s http://127.0.0.1:8080/api/v1/roles -H "Authorization: Bearer onds_admin_dev_change_me"
curl -s "http://127.0.0.1:8080/api/v1/audit?limit=10" -H "Authorization: Bearer onds_admin_dev_change_me"
curl -s -X POST http://127.0.0.1:8080/api/v1/audit/exports \
  -H "Authorization: Bearer onds_admin_dev_change_me" -H "Content-Type: application/json" \
  -d '{"format":"csv"}'
```

Optional providers: set `ONDS_UPSTREAM_URL`, `ONDS_UPSTREAM_KEY` and
`ONDS_UPSTREAM_MODEL` to proxy masked messages to an OpenAI-compatible endpoint.
Set `ONDS_PROVIDER=anthropic` or `ONDS_PROVIDER=google` for those APIs (the same
`ONDS_UPSTREAM_KEY` or `ANTHROPIC_API_KEY` / `GOOGLE_API_KEY` is used). Leave all
empty to use the built-in `echo` provider.

Optional limits and admin: `ONDS_RATE_LIMIT_RPM` (requests per minute per key,
`0` = off) and `ONDS_ADMIN_KEYS` (comma-separated admin keys).

Run the tests:

```bash
python -m unittest discover -s tests -v
```

Read the full plan and research:

- [`GOAL.md`](GOAL.md) — the goal and the clean-room rules
- [`research/01-nodeshift-uae.md`](research/01-nodeshift-uae.md) — NodeShift research (public sources)
- [`research/02-reverse-engineer-anything.md`](research/02-reverse-engineer-anything.md) — the REA method
- [`docs/PLAN.md`](docs/PLAN.md) — architecture, phases, decisions
- [`prompts/MASTER_PROMPTS.md`](prompts/MASTER_PROMPTS.md) — P0–P12 build prompts, in order

## Roadmap

- [ ] **Phase 0** — REA tool setup, name/licence final check *(REA set up and verified; manual GitHub UI steps pending)*
- [ ] **Phase 1** — Feature SPECs from observed public behaviour *(anonymization, guardrails, model gateway + chat, admin/RBAC/audit, connectors + MCP, 10 SPEC documents covering 9 prompt areas done: anonymization, guardrails, models + chat, admin/RBAC/audit, connectors + MCP, agents, meetings, deployment, API; MVP core started)*
- [x] **Phase 2 (MVP core)** — v0.1.0: detection + local English NER, gateway (chat, responses, streaming, echo/OpenAI-compatible/Anthropic/Google), guardrails probes, English web chat page, admin API (roles, access matrix, audit query/export, usage, budgets, rate limits), Postgres maps encrypted at rest, audit log, tests. Docker Compose and live Postgres verified. Still planned: SSO, SIEM export, USD pricing, demo GIF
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
