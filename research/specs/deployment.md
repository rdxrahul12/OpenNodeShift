# SPEC — Deployment, packaging, hardening and operations

Status: **Draft v0.1** (Phase 1, prompt P8). Written 2026-12-16.
Owner: OpenNodeShift. Licence: AGPL-3.0.

This document has two parts:

1. **Behaviour facts** about NodeShift's deployment options, shown stack,
   hardening and client points, taken from public pages and from REA
   website analysis. Written in our words. No NodeShift code, page copy,
   or assets are copied.
2. **Our spec** (OpenNodeShift): Docker Compose one-server install (v1),
   Helm chart (v2), air-gapped bundle, no-telemetry rule, secret
   management, upgrades, backup and restore, hardening and test cases.
   Built clean-room.

## 0. Tags used in this SPEC

| Tag | Meaning |
|---|---|
| `[REA]` | Observed directly with the REA tool on a public page (browser evidence). |
| `[AI-RE]` | Taken from NodeShift's public pages and docs by analysis. We did not run their product. |
| `[Rebuild]` | Our own design choice for OpenNodeShift. Not a NodeShift fact. |

**Tag for this SPEC as a whole:** behaviour = `AI-RE` + `REA`; design = `Rebuild`.
Why: NodeShift is closed source and we do not analyse its binaries or
installers. The public client code of the deploy page has no installer,
compose, Helm or update logic (`REA`), so functional behaviour comes from
public pages (`AI-RE`). Everything we will build is our own design
(`Rebuild`).

## 1. Sources and evidence

| Source | How read | Date | Use |
|---|---|---|---|
| <https://nodeshift.com/uae/deploy> | Public page text (`AI-RE`) + REA browser evidence (`REA`) | 2026-12-16 | Main behaviour facts: 4 modes, stack, hardening, clients, server sizes, FAQ |
| <https://nodeshift.com/uae/platform> (Deployment area) | Public page text (`AI-RE`) via `llms-full.txt` | 2026-12-16 | Mode and hardening feature lines |
| <https://nodeshift.com/llms-full.txt> | Public text file (`AI-RE`) | 2026-12-16 | Deployment feature lines, FAQ answers, compliance statements (regions, Core42, air-gapped, kill switch) |
| `research/01-nodeshift-uae.md` §3 | our earlier notes | 2026-12-16 | Summary of deployment features |
| `research/specs/admin-rbac-audit.md` | our earlier SPEC | 2026-12-16 | SIEM export, retention, secrets refs |
| `research/specs/connectors.md` | our earlier SPEC | 2026-12-16 | Secret store, egress allowlist, SSRF rules |

REA evidence (local temp bundles, not committed; page text belongs to a third
party and is not copied here):

- `list-browser-targets` on loopback CDP `http://127.0.0.1:9333`, allowed
  origin `https://nodeshift.com`. Evidence id
  `ev_003c25e4005ae2b590da172138fe0395528303f1c3f8fccfbb8c464e8e4bd361`.
  One page target: title `Deployment · NodeShift`, URL
  `https://nodeshift.com/uae/deploy`, target id
  `332651F6C34C962781701B97B6EEBD9F`.
- `analyze-web-bundle` on that target, headless Chrome 158 over loopback CDP,
  allowed origin `https://nodeshift.com`, observation 1,500 ms, source maps
  requested. Parent evidence id
  `ev_f558420b5d0926a3e92f1e8719316aed2bf1e61b3846f681c7485cf8cdcbf109`;
  summary view evidence id
  `ev_6d02d694d633384f6f113ee2497aa40d67fab310f192b572b872cab03433855b`.
- `inspect-web-page` on the same target, with accessibility text.
  Parent evidence id
  `ev_bb1ba421a61dfc7797ff47768617ab0446e49675852986f34ed7a3014f805230`;
  summary view evidence id
  `ev_a00f2efcaaba20430c2f79380c7f8958cda11a022dc79833e63ec1d41cfec43a`.

REA findings `[REA]`:

- The deploy page runs **Vite + Astro islands**. 22 scripts observed,
  22 parsed, 0 parse failures, 168,248 AST nodes. Completeness status
  `partial`: the alias-selection budget (512 selector states) was reached.
  Inferences: `Vite` (medium confidence), `astro-island` (low, unverified
  network receiver), `$enabled_feature_flags` (low, PostHog key-value
  read). 1 endpoint found: `/api/analytics` (a fetch call). 0 application
  routes; 6 low-confidence `/blog` occurrences. 0 WebMCP declarations.
  Source maps: requested, 0 processed.
- The public bundle has **no** installer, compose file, Helm chart, update,
  licence-check or deployment endpoint or logic. Static analysis does not
  execute JavaScript. The product installers are not observed.
- Page capture: 1,908 DOM nodes, 977 accessibility nodes, 22 scripts,
  43 resources, 0 console events, 0 network requests during the 1,500 ms
  window (2026-12-16T10:21:49.580Z to 10:21:51.233Z).
- Page HTML island: `DeployPage` (`/_astro/DeployPage.D0Z67kDZ.js`) with
  props `{region: "uae", suffix: "", slug: "deploy"}`.
- Accessibility capture confirms: headline, sub-line, four mode cards,
  the model-picker tabs (`Cloud`, `On-premises`, `Air-gapped`, `Hybrid`),
  stack items, hardening items, client items, install sizes, the FAQ
  questions and answers, and the closing demo prompt.

Not in scope: NodeShift binaries, installers, private APIs, logged-in
areas, and any non-public data.

## 2. Observed behaviour (public pages only)

### 2.1 Headline and four modes `[AI-RE]` `[REA]`

- Title: `Deployment · NodeShift`. Headline: `Deploy NodeShift where your
  data lives.` Sub-line: managed cloud service, single server in your data
  centre, fully air-gapped, or hybrid; "the product and the security are
  the same everywhere".
- Four mode cards:
  - **Cloud** — fully managed; start in minutes; `Azure`, `AWS`, `Google
    Cloud`.
  - **On-premises** — whole platform on one server in your own
    infrastructure; `Single tenant`, `Your data center`.
  - **Air-gapped** — no outbound connections; self-hosted models only;
    `Closed network`, `Offline licence`.
  - **Hybrid** — platform and PII detection on your premises; cloud models
    through a secure gateway; anonymised before it leaves.
- Interactive section: `Choose your model. Pick a model to see where each
  part runs.` Tabs: `Cloud`, `On-premises`, `Air-gapped`, `Hybrid` (the
  word "model" here means deployment model, not an AI model).
- **Cloud panel:** managed by NodeShift; PII detection by NodeShift;
  managed updates; cloud models only see anonymised text. A note says a
  Helm chart exists for larger, multi-node and cloud-tenancy deployments
  (EKS, AKS).
- **On-premises panel:**
  - Everything runs inside your environment: application, data, secrets,
    PII detection and every supporting service.
  - Core stack labels: `Postgres`, `Redis`, `Object storage`, `Vector
    database`, `Secrets vault OpenBao` (per-service access).
  - `PII detection`: runs locally, so raw data never leaves to be
    anonymised.
  - `Supporting services`: `Document parsing`, `File analysis`, `CAD
    processing`, `Presentations and PDFs`, `Meeting recorder`.
  - `Monitoring`: `Metrics`, `Logs`, `Dashboards`, `Alerts`.
  - `AI gateway`: a single exit for all model traffic, `Kill switch`,
    `SSRF protection`, `Sandboxed code`. Optional cloud models only see
    anonymised text.
  - `Bring any model`: any OpenAI-compatible or Ollama endpoint; your own
    embedding models; cloud models anonymised first; you choose which
    models are visible. Sub-lists: self-hosted (OpenAI-compatible
    endpoint, Ollama, vLLM); embeddings (OpenAI-compatible, vLLM, Ollama,
    BGE / e5); cloud with anonymisation in front (OpenAI, Anthropic,
    Google, Mistral).
- The page lists the same on-prem stack for the other non-cloud panels;
  the key difference shown is air-gapped = no outbound connections and
  hybrid = cloud models allowed through the gateway.

### 2.2 Security by design `[AI-RE]` `[REA]`

Six items:
- **TLS your way:** your own certificate, automatic Let's Encrypt, or
  your internal CA.
- **Hardened containers:** no added privileges, every capability dropped,
  seccomp, read-only filesystems where possible.
- **Pinned images:** images pinned by digest and delivered through a
  controlled registry.
- **SBOM, SLSA and AI-BOM:** an SBOM, SLSA provenance and an AI-BOM with
  every release.
- **Controlled egress:** one gateway for all AI model traffic with a kill
  switch; sandboxed code execution and SSRF protection.
- **On-prem SIEM:** stream audit events to QRadar, ArcSight or Wazuh over
  syslog/TLS.
- **Offline licensing:** cryptographically signed licences tied to your
  hardware, with no call home.

### 2.3 Clients pointed at your server `[AI-RE]` `[REA]`

Section: `Every client, pointed at your server.` Example server name:
`ai.yourcompany.ae`.
- **Web app:** served from your own domain.
- **Mobile apps:** the same store app connects to your server with a link
  or QR code, and shows an `On-premise` badge; custom builds can be locked
  to your server.
- **Desktop app:** Windows and macOS; connects to your own server, with
  signed auto-updates you can control by policy.
- **Browser extension:** built for your server.
- **Chat bots:** a Matrix bot with end-to-end encryption runs in your
  stack; Slack, Teams and Telegram are also available.

### 2.4 Install sizes and operations `[AI-RE]` `[REA]`

- Section: `Simple to run.` / `One-server install sizes.`
  - `Small`: 4 vCPU, 16 GB memory.
  - `Standard`: 8 vCPU, 32 GB memory.
  - `Large`: 16 vCPU, 64 GB memory.
- `Versioned upgrades with automatic database migrations and health
  checks.`
- `Single-tenant by default for on-prem installs.`
- `Data residency`: real data never leaves; example panel: data centre in
  Abu Dhabi, teams in Dubai, external models receive only anonymised text.
- FAQ:
  - No internet access? Yes: closed-network mode runs with self-hosted
    models only and validates its licence offline.
  - GPUs? Not for the platform itself; self-hosted models need whatever
    their runtime requires.
  - Own models? Yes: any OpenAI-compatible or Ollama endpoint.
  - Updates? Versioned releases through a controlled registry, with
    automatic migrations.
- `llms-full.txt` adds: sovereign deployment in UAE, Saudi Arabia, Qatar,
  Oman, Bahrain, Kuwait, US or EU; runs on a single server or Kubernetes
  with Helm (EKS, AKS; sovereign cloud including Core42); AI gateway kill
  switch; hardened containers, versioned updates, air-gapped mode. The
  platform page lists 7 deployment features: cloud SaaS, on-premises
  (whole platform on one server; Small/Standard/Large sizes; stack shown:
  Postgres, Redis, object storage, vector DB, OpenBao, doc parsing,
  monitoring; single gateway egress with kill switch), air-gapped
  (self-hosted models only, offline signed licence), hybrid, Kubernetes
  Helm chart, security by design, any model (OpenAI-compatible/Ollama
  endpoints, own embeddings).

### 2.5 What the public pages do not say (unknowns) `[AI-RE]`

- Exact container images, base OS, orchestrator (Compose vs K3s vs systemd)
  for the one-server install.
- Whether the licence check is a hard gate at startup, periodic, or both;
  what happens on expiry or hardware change.
- Backup/restore tooling, RPO/RTO, and migration rollback behaviour.
- Upgrade downtime and version support window.
- What "no telemetry" means in practice; whether the product sends any
  usage data in cloud mode.
- Multi-node / HA behaviour of Postgres, Redis, object storage in Helm.
- Minimum disk size, IOPS, GPU support matrix for specific local models.
- Arabic/English UI of the installer and admin console.
- Whether air-gapped updates use an offline bundle or a local registry
  mirror.
- Exact licence terms (commercial); we do not copy them.

## 3. Our spec (OpenNodeShift) — all `[Rebuild]`

### 3.1 Goals and non-goals

Goals:
- One-server install with Docker Compose that works offline, with a single
  environment file and a single egress path.
- Air-gapped install with a signed offline bundle and local model only.
- Clear backup and restore that a non-expert admin can run.
- No telemetry by default; none at all in air-gapped mode.
- Helm chart later (v2) for multi-node deployments.
- Versioned upgrades with automatic database migrations and health
  checks, and a rollback path.

Non-goals (v1):
- Not copying NodeShift's commercial licence or hardware-bound licence
  check. Our software is AGPL-3.0 and runs without a licence file or
  call home in every mode, including air-gapped.
- High availability / multi-node in the one-server mode (that is Helm,
  v2).
- Cloud SaaS hosting by the project.
- Native mobile/desktop apps (later phases).
- A custom hypervisor or GPU cluster manager.

### 3.2 Stack and service list `[Rebuild]`

| Service | Image (pinned by digest in release) | Role | Notes |
|---|---|---|---|
| `web` | our build | Web UI (EN/AR RTL) | Served behind `proxy` |
| `proxy` | `caddy` or `nginx` (one choice) | TLS termination, single entry | TLS cert from own file, ACME, or internal CA |
| `gateway` | our build | OpenAI-compatible API, model routing, masking in front, restore behind | Only service in the `egress` network |
| `detect` | our build | PII detection + anonymization lab API | No external network |
| `policy` | our build | Guardrail probes, approvals | No external network |
| `admin` | our build | Workspaces, roles, audit, usage, SIEM export | No external network |
| `knowledge` | our build | Ingest + retrieval | No external network |
| `agents` | our build | Triggers, runs, approvals | No external network |
| `connectors` | our build | MCP/OpenAPI/native tools, egress allowlist | Joins `egress` only for allowlisted hosts |
| `meetings` | our build | Upload, ASR, summaries | No external network in v1 |
| `postgres` | `postgres` + `pgvector` | Main DB and vectors | Data volume |
| `redis` | `redis` | Cache and queue wake-ups | Not the source of truth |
| `minio` (or S3-compatible) | pinned image | Object storage (recordings, files) | Data volume |
| `openbao` | `openbao` pinned image (optional in v1, env secrets fallback) | Secrets vault (per-service access) | Unseal key stored offline by admin |

- Security groups: `internal` (all app services + data, no egress),
  `edge` (proxy only + web), `egress` (gateway and connectors only, via
  the egress policy proxy). Only `proxy` publishes ports (80/443).
- All services run as non-root, read-only root filesystem where
  possible, `no-new-privileges`, all capabilities dropped, `seccomp`
  default profile, no host mounts except data volumes, resource limits
  set in compose.
- Models: no GPU required for the platform. Local models (Ollama or any
  OpenAI-compatible/vLLM endpoint) run on the host or as a separate
  profile (`--profile local-models`) and are optional. Cloud models work
  only through the gateway with anonymisation in front and are off by
  default until an admin adds a key.
- Embeddings: OpenAI-compatible endpoint, local model (for example BGE/e5
  via Ollama or vLLM). No cloud embedding call unless enabled.

### 3.3 One-server install (v1) `[Rebuild]`

- `docker compose up -d` from the repo with `deploy/compose/docker-compose.yml`
  and `deploy/compose/.env.example`.
- Install script `deploy/compose/install.sh` (POSIX) and
  `install.ps1` for Windows Server/Docker Desktop:
  1. Check Docker and Compose plugin versions.
  2. Copy `.env.example` to `.env`; generate random secrets (Postgres
     password, session key, internal service tokens, OpenBao root token
     if enabled) if empty; `chmod 600 .env`.
  3. Set one admin email and temporary password (printed once, forced
     change at first login).
  4. Pull pinned images (or load them from `images.tar` in air-gapped
     mode), run migrations with a one-shot `migrate` container, start
     services, wait for health checks, print the URL.
- Sizes (recommended minimum, checked by the installer with a warning,
  not a hard block):
  - **Small:** 4 vCPU, 16 GB RAM, 100 GB SSD — chat + anonymisation +
    gateway + admin; no local models; meetings limited.
  - **Standard:** 8 vCPU, 32 GB RAM, 250 GB SSD — adds local ASR and
    small local model (7–8B class) optional.
  - **Large:** 16 vCPU, 64 GB RAM, 500 GB SSD — adds larger local models
    (GPU optional for quality, not required).
- Disk fill alert at 80% and 90%. Storage quotas per workspace.
- Single-tenant by default: one installation serves one organisation
  (workspaces inside). No public sign-up.

### 3.4 Air-gapped mode (v1) `[Rebuild]`

- Release bundle `opennodeshift-airgap-<version>.tar.zst` contains:
  - all container images as an OCI layout or `images.tar` with sha256
    manifest;
  - compose files and installer;
  - database migration files;
  - model files for a default local chat model and embedding model
    (optional separate bundle to keep the main bundle small);
  - `bundle.sha256` and a detached signature file produced by our release
    key (public key shipped in the repo);
  - SBOM, SLSA provenance and AI-BOM files.
- Install on the closed network:
  1. Verify signature and checksums with the project public key (fail
     closed on mismatch).
  2. Load images (`docker load`), set `MODE=airgap` in `.env`.
  3. Installer blocks cloud model keys and sets
     `EGRESS_POLICY=deny_all`; the gateway refuses every outbound
     connection at the network layer and at the application layer.
  4. Only local models and local transcription are offered in the UI.
  5. No licence file, no hardware binding, no phone home. The project
     licence is AGPL-3.0 and verification is not required to run.
- **No telemetry rule:** the code contains no analytics, no crash
  reporting, no update check, no usage phone-home. Outbound DNS and HTTP
  are blocked in the compose network by default; only an admin-added
  model provider or connector host, listed in the egress allowlist,
  becomes reachable. A test asserts zero outbound calls on startup and
  during normal chat with a local model.
- Updates in air-gapped mode use the same bundle format (`bundle` import
  in the admin console or CLI), with offline signature check and the
  same migration + rollback rules as §3.6.

### 3.5 Egress gateway, TLS and hardening `[Rebuild]`

- **Single egress path:** the `gateway` (and `connectors` for allowlisted
  hosts) are the only containers attached to the egress network. A
  forward HTTP proxy in the egress network allows only hosts in the
  egress allowlist (HTTPS only, DNS pinned, max 3 redirects, loopback and
  metadata IPs blocked).
- **Kill switch:** an admin button (org owner or `settings.manage`) stops
  all outbound model and connector traffic immediately; requests fail
  with `egress_stopped` and the event is audited. Local models and the
  rest of the platform keep working.
- **SSRF protection:** all user-supplied URLs (connectors, webhooks,
  avatar fetch, document fetch) are checked against the same blocklist
  (private ranges, link-local, metadata, Unix sockets); DNS is resolved
  and pinned; no file:// or gopher://.
- **Sandboxed code:** any code execution (future coding agent, file
  conversion helpers) runs in an isolated container with no network,
  read-only root filesystem, dropped capabilities, non-root user, CPU and
  memory limits, and a timeout.
- **TLS:** three options in `.env`/admin: (a) bring your own certificate
  chain files, (b) automatic Let's Encrypt with a domain and email
  (disabled in air-gapped mode), (c) internal CA certificate. TLS 1.2
  minimum (1.3 preferred). HTTP redirects to HTTPS by default. HSTS
  header on.
- **Containers:** no-new-privileges, `cap_drop: ALL`, seccomp default,
  read-only filesystem with tmpfs for temp dirs where possible, pinned
  image digests (never `:latest` in compose), signed release manifests.
- **SBOM and provenance:** every release publishes a CycloneDX or SPDX
  SBOM for the app images and a combined SBOM; SLSA build provenance
  (level 2 at first, level 3 when CI supports it); AI-BOM listing model
  names, versions, licences and hashes used in local downloads. Files are
  attached to the GitHub Release and included in the air-gapped bundle.
- **SIEM:** same as P4 (syslog/TLS and webhook formats). On-prem syslog
  destination must be in the admin allowlist; egress for syslog only to
  configured hosts.

### 3.6 Upgrades, migrations and rollback `[Rebuild]`

- Versioning: semantic versions (`vMAJOR.MINOR.PATCH`), database
  migrations are forward-only numbered files with a checksum table.
- Upgrade flow (`deploy/compose/upgrade.sh <version>` or admin UI):
  1. Check the target bundle/images exist and verify checksums/signature.
  2. Take an automatic pre-upgrade backup (§3.7) unless disabled; refuse
     to upgrade if the backup fails.
  3. Set the deployment to maintenance mode (UI reads "upgrading"; API
     returns `503 upgrading` for writes, reads allowed if safe).
  4. Run migrations in a one-shot container. If a migration fails, stop:
     containers stay on the old version; database is restored from the
     pre-upgrade backup only on explicit admin action.
  5. Start new containers, wait for health checks (`GET /healthz` on each
     service; readiness checks DB, Redis, object store, detect).
  6. If health checks fail within 5 minutes: automatic rollback to the
     previous image tags and restore the pre-upgrade backup (with admin
     confirmation in the UI; CLI flag `--auto-rollback` for unattended).
  7. Release maintenance mode; record version history.
- **Rollback limit:** migrations that drop columns or data are not
  auto-reversible; the release notes mark them. In that case the upgrade
  requires a confirmation that includes the backup path.
- Downtime: seconds to a few minutes in one-server mode; measured per
  release and noted in release notes.
- Supported upgrade path: from any version to the latest minor of the
  same major; major upgrades documented step by step.

### 3.7 Backup and restore `[Rebuild]`

- `deploy/compose/backup.sh <target-dir>` creates one timestamped
  directory containing:
  - `db.dump` — `pg_dump` custom format (consistent snapshot);
  - `objects/` — object storage sync (recordings, uploaded files,
    knowledge sources);
  - `openbao.snapshot` — if vault is enabled (encrypted with a key from
    admin);
  - `config/` — non-secret settings export (no `.env`, no keys; keys and
    passwords stay in admin custody);
  - `manifest.json` — version, timestamp, sha256 of every file, whether
    the backup is encrypted.
- Optional encryption: backup is encrypted with a passphrase supplied by
  the admin (age or OpenSSL AES-256-GCM). Without a passphrase the
  backup is plain files with a warning.
- Restore (`deploy/compose/restore.sh <dir>`): verifies manifest
  hashes, refuses a version mismatch unless `--force-version`, stops
  services, restores DB and objects, runs migrations to the target
  version, starts services, checks health. It never deletes backups.
- Schedule: admin can enable daily backups to a local path or S3-compatible
  target (target must be in egress allowlist). Default: off, with a
  reminder shown in the admin console until configured.
- Tested restore is part of the release check: a test restores a backup
  into a clean stack and checks a chat, an audit row and a meeting exist.
- RPO = backup interval (daily default); RTO target ≤ 30 minutes for the
  Small size with documented disk sizes. Stated honestly in docs, not
  promised as a warranty.

### 3.8 Helm chart (v2) `[Rebuild]`

- `deploy/helm/opennodeshift/` chart:
  - Deployments for each service, StatefulSets or external managed
    services for Postgres/Redis/object storage (Bitnami-style subcharts
    optional; external endpoints supported).
  - Secrets via Kubernetes Secrets or external secret manager; OpenBao
    optional as subchart.
  - Ingress with cert-manager annotations; NetworkPolicies enforcing the
    same three networks (internal, edge, egress); egress NetworkPolicy
    default deny.
  - `values.yaml` with sizes preset (`small`/`standard`/`large`) matching
    compose limits; HPA optional for stateless services.
  - Jobs for migration (pre-upgrade Helm hook) and backup (CronJob).
  - Pod security: non-root, read-only root filesystem, dropped caps,
    seccomp RuntimeDefault, resource requests/limits.
- Single-tenant per namespace/installation; multi-tenant SaaS is not our
  target.
- Chart lint and template rendering tests run in CI; a kind/k3s smoke
  test is planned when CI allows.

### 3.9 Clients pointed at the server `[Rebuild]`

- **Web app:** served by `proxy` on the admin's domain. All API calls same
  origin. Reverse proxy trust settings documented (X-Forwarded-* only
  from `proxy`).
- **API:** OpenAI-compatible base URL `https://<domain>/v1` (P9).
- **Mobile apps (later):** connect with a server link or QR code that
  encodes only the base URL; show a clear "On-premise" connection label;
  certificate pinning optional via policy.
- **Desktop apps (later):** connect to the server URL; updater signed and
  can be disabled by policy.
- **Browser extension (later):** configured with the server URL and
  short-lived tokens; never stores the user's long-lived password.
- **Chat bots (later):** Matrix bot runnable inside the compose stack;
  Slack/Teams/Telegram via API credentials.

### 3.10 API surface for deployment admin `[Rebuild]`

Extends P9 (`api.md`):

| Method and path | Purpose |
|---|---|
| `GET /healthz`, `GET /readyz` | Liveness / readiness for every service |
| `GET /api/system/version` | Running version, update history |
| `GET /api/system/status` | Services health, storage use, egress mode |
| `POST /api/system/egress/kill-switch` | Enable/disable outbound traffic |
| `POST /api/system/backups` | Run backup now; list backups |
| `POST /api/system/upgrade` | Check bundle/version and start upgrade |
| `GET /api/system/airgap/bundles` | List/import offline bundles (signature checked) |
| `GET /api/system/sbom` | Download SBOM/AI-BOM files for the running version |

All require `settings.manage` or `system.manage` (owner only for
kill-switch and upgrade) and write audit events (`system` category):
`backup_completed`, `backup_failed`, `restore_completed`,
`upgrade_started`, `upgrade_completed`, `upgrade_failed`,
`rollback_completed`, `kill_switch_on`, `kill_switch_off`,
`bundle_imported`, `bundle_rejected`, `egress_denied`.

### 3.11 Failure modes `[Rebuild]`

| Failure | Behaviour |
|---|---|
| Air-gapped bundle signature bad or missing | Import refused, `bundle_rejected`, nothing loaded |
| Image digest mismatch against release manifest | Pull/load refused; installer stops before migration |
| Disk below 10% free | Writes to uploads blocked (`507`), UI banner; chat continues if DB volume has room |
| Postgres unavailable | Services fail `/readyz`; API returns `503`; no partial writes |
| Redis unavailable | Chat and API continue; background queue degrades (schedules delayed), alert shown; DB leases still safe |
| Object storage unavailable | Uploads and recording playback fail cleanly; chat works |
| Role `gateway` outbound calls failing | Requests to cloud model fail with `provider_unavailable`; local models work |
| Kill switch on | All cloud model and connector calls return `egress_stopped`; local models and admin work; switch state visible and audited |
| Migration fails during upgrade | Upgrade stops; old containers stay; admin restores pre-upgrade backup on explicit action |
| Health check fails after upgrade | Automatic rollback to previous tags; backup restore requires admin confirmation unless `--auto-rollback` |
| Backup script fails (space, permissions) | Upgrade refuses to start; backup failure audited; last good backup kept |
| Restore from a different version | Refused unless `--force-version`; migrations then run to target version |
| Secret missing (for example session key) | Installer generates it; if deleted later, sessions invalid and service logs a clear `missing_secret` error; no insecure default |
| TLS certificate expired | Proxy serves renewal or shows cert error; admin banner warns 14 days before expiry |
| Exposed database port | Compose binds DB/Redis/OpenBao to the internal network only; a test checks published ports are only 80/443 |
| Telemetry check | Test intercepts DNS/HTTP in the internal network and asserts zero outbound requests from all services except allowlisted egress |

## 4. Edge cases (design decisions) `[Rebuild]`

| Case | Decision |
|---|---|
| Server has no internet at install time | Air-gapped bundle path; installer verifies signature locally and never tries a network call |
| Admin uses Windows Server with Docker Desktop | `install.ps1` supported; Linux is the primary target; docs state this |
| Domain changes after install | Admin updates `DOMAIN` and certificate; app links are relative or rebuilt from a base-URL setting; sessions invalidated |
| Let's Encrypt rate limit or no public DNS | Use own certificate or internal CA; ACME failure does not break an existing certificate |
| Two upgrades started at once | Lock row in DB; second returns `409 upgrade_in_progress` |
| Backup runs during upgrade | Upgrade takes its own pre-upgrade backup; the scheduled backup is skipped with a notice |
| Restore into a newer version | Allowed only if the backup version ≤ target version; migrations run after restore |
| Air-gapped deployment with a cloud connector configured earlier | Connector entries kept but disabled; calls return `egress_denied`; admin can remove them |
| Admin forgets vault unseal key | Vault starts sealed; services needing secrets fail with a clear error; docs explain recovery (unseal key or root token restore) |
| GPU present but not used | Platform ignores it; local model profile can use it if the admin configures |
| Single sign-on (Keycloak): bundled or external? | v1 ships Keycloak as an optional compose profile; external OIDC/SAML providers also supported; local admin login always works for break-glass |
| Time zone of the server is UTC, users in Gulf | All user-visible times use user/workspace time zone; logs stored UTC; backups include UTC timestamps |
| Licence question | No licence file in any mode; AGPL-3.0 only. We never copy NodeShift's offline licence check |

## 5. Test cases (≥8) `[Rebuild]`

Tags: `O` = uses an observed public example, `D` = derived from an observed
sample or our design.

| # | Tag | Setup / Input | Expected |
|---|---|---|---|
| T01 | O | Fresh 4 vCPU / 16 GB Linux host; clone repo; run `deploy/compose/install.sh`; `docker compose up -d`. | Installer generates secrets, runs migrations, starts all services; only ports 80/443 are published (test checks `docker compose ps` and a port scan); `/healthz` returns ok on every service; admin login works; forced password change on first login. |
| T02 | D | After T01, capture all outbound network attempts for 5 minutes while running a chat with a local model, while using the admin console, and after the first start. | Zero outbound requests to the internet from all internal services; no analytics or update check; only the `gateway` and `connectors` containers are on the `egress` network; result recorded in the no-telemetry test. |
| T03 | O | Configure cloud model key and a guardrail probe; send a chat with an Emirates ID; then press the kill switch and send another request; then test a local model request. | First request: provider stub receives placeholders only; restored answer shows the ID to the user. After kill switch: cloud request returns `egress_stopped`, audit `kill_switch_on` and `egress_denied`; local model chat still works. |
| T04 | O | Build the air-gapped bundle; verify signature; install on a host with no internet (`MODE=airgap`); try to add a cloud model key; check the running UI and network. | Signature verified; images load from bundle; installer sets deny-all egress; cloud model option is absent or refused; local model chat works; no licence file requested or checked; zero outbound connections. Tampered bundle (one byte changed) is refused with `bundle_rejected` and nothing loaded. |
| T05 | D | Take a backup with `backup.sh` including DB, objects (one uploaded file, one meeting) and config; destroy the stack volumes; run `restore.sh`; log in. | Restore verifies manifest hashes, starts healthy; the chat history, audit row, uploaded file and meeting are present; version recorded; a missing/corrupt file in backup makes restore refuse before touching live data. |
| T06 | O | Install version N, then upgrade to N+1 with a migration that adds a column; then test a failing migration in a second run. | Successful upgrade: maintenance mode shown, pre-upgrade backup created, migration applied, health checks pass, service back; version history shows both versions. Failing migration: upgrade stops, old containers still serve with old schema, audit `upgrade_failed`; admin can restore pre-upgrade backup. |
| T07 | O | On a test stack, break readiness (stop Postgres) after upgrade starts, so health checks fail within 5 minutes; run upgrade with auto-rollback off and on. | Auto-rollback off: admin sees failure and can click rollback. Auto-rollback on: previous image tags restored and pre-upgrade backup restored; audit `rollback_completed`; old version serves requests. |
| T08 | D | Check container security: inspect the running containers for user, capabilities, read-only root, no-new-privileges, seccomp, image digests; scan published ports; try to reach Postgres and OpenBao from the host. | All app containers run non-root, `CapDrop=ALL`, `no-new-privileges`, seccomp default, read-only root where possible, images pinned by digest; only proxy ports published; DB/Redis/OpenBao not reachable from host; no host paths mounted into app containers except data volumes. |
| T09 | O | Supply three TLS setups: own cert files, internal CA, and a domain for Let's Encrypt in a test network; also test an expired cert. | Own cert and internal CA serve TLS 1.2+ with correct chain; HTTP redirects to HTTPS; HSTS present; ACME path obtains a cert via test CA (pebble) or fails without breaking an existing cert; expiry warns 14 days ahead in admin console. |
| T10 | D | Configure a connector allowlist with one host; attempt a connector call to that host and to a host outside the list, to `127.0.0.1`, to `169.254.169.254`, and a redirect to a private IP. | Allowlisted host works through the egress proxy; others fail `egress_denied` and are audited; metadata and loopback never reachable; redirect to private IP blocked after re-check. |
| T11 | O | Check server size presets: run the installer on a 4 vCPU/16 GB host and on an 8 vCPU/32 GB host; read compose resource limits; start a local model profile on the small host. | Small preset starts core services with limits that fit 16 GB (warns or blocks local model profile with clear message); Standard allows local 7–8B model profile; installer reports disk size check and warns if below 100 GB. |
| T12 | D | Render the Helm chart with default values, with external Postgres/Redis/S3 endpoints, and with `small` preset; run `helm lint`; render NetworkPolicies and securityContext. | Lint passes; pods use non-root, read-only root, dropped caps, seccomp RuntimeDefault; NetworkPolicies allow only internal, edge and egress paths and default-deny egress; migration Job is a pre-upgrade hook; values for external services render without bundled subcharts. |

Each test must also assert: no secret appears in logs, compose rendered
config output, audit rows or support bundles; every admin action in §3.10
writes an audit event; and air-gapped mode never opens an outbound
connection.

## 6. Open questions for Phase 2 / Phase 3 `[Rebuild]`

- Compose vs a single-packaged mode: is Docker Compose acceptable for the
  "Small" 4 vCPU target, or do we need a rootless Podman option too?
  Proposal: Docker Compose v1 first; evaluate Podman compatibility after
  MVP.
- OpenBao in v1 compose: required or optional? Proposal: optional
  profile in MVP; env-file secrets with `chmod 600` until OpenBao is
  required by connectors. This is weaker than the target state; state it
  in the docs.
- Ports: publish only 80/443 through the proxy, with optional 8080 for a
  testing stack. Let's Encrypt needs 80/443 publicly reachable; document
  a DNS-01 alternative for closed networks.
- Backup target: local path first; S3-compatible in Phase 3. Do we add
  an encryption passphrase prompt or let the admin supply a file?
  Proposal: passphrase env/file; refuse to run scheduled backups without
  encryption unless explicitly confirmed.
- Helm v2: should we support external managed Postgres/Redis/S3 only for
  production, or also bundle subcharts for a dev install? Proposal:
  both, with bundled subcharts marked development-only.
- SLSA level: reach level 2 in CI first, document the gap to level 3;
  never claim a level we do not produce.
- Windows install: support Docker Desktop only (not Windows Server
  containers). State clearly in docs.
- Translation of installer and admin console to Arabic: strings extraction
  in MVP, full translation before v0.1.0 tag.
- Air-gapped default model: which model and size to bundle (licence +
  disk size)? Proposal: choose one permissive 7–8B model + one embedding
  model; publish hashes and licence in AI-BOM.

## 7. Evidence log

| Claim | Source | Tag |
|---|---|---|
| Headline "Deploy NodeShift where your data lives."; sub-line listing cloud, single server, air-gapped, hybrid; "the product and the security are the same everywhere"; 4 mode cards with labels Cloud (Azure, AWS, Google Cloud), On-premises (Single tenant, Your data center), Air-gapped (Closed network, Offline licence), Hybrid (Anonymized before it leaves) | uae/deploy page; REA accessibility capture + HTML | AI-RE / REA |
| On-prem stack labels: Postgres, Redis, Object storage, Vector database, Secrets vault OpenBao, PII detection local, supporting services (Document parsing, File analysis, CAD processing, Presentations and PDFs, Meeting recorder), Monitoring (Metrics, Logs, Dashboards, Alerts), AI gateway single exit with Kill switch, SSRF protection, Sandboxed code | uae/deploy page; REA accessibility capture | AI-RE / REA |
| Bring any model: OpenAI-compatible or Ollama endpoint; self-hosted OpenAI-compatible/Ollama/vLLM; embeddings OpenAI-compatible/vLLM/Ollama/BGE e5; cloud OpenAI/Anthropic/Google/Mistral anonymised first | uae/deploy page | AI-RE / REA |
| Security by design: TLS own cert / Let's Encrypt / internal CA; hardened containers (no added privileges, capabilities dropped, seccomp, read-only filesystems where possible); pinned images by digest via controlled registry; SBOM, SLSA provenance, AI-BOM; controlled egress with kill switch, sandboxed code, SSRF; on-prem SIEM QRadar, ArcSight, Wazuh over syslog/TLS; offline licensing tied to hardware, no call home | uae/deploy page; REA accessibility capture | AI-RE / REA |
| Clients: web on own domain; mobile link/QR + "On-premise" badge, custom builds lockable; desktop Windows/macOS signed auto-updates controlled by policy; browser extension; Matrix bot E2EE in own stack plus Slack/Teams/Telegram | uae/deploy page | AI-RE / REA |
| Sizes Small 4 vCPU/16 GB, Standard 8/32, Large 16/64; versioned upgrades with automatic migrations and health checks; single-tenant default; data residency | uae/deploy page; REA accessibility capture | AI-RE / REA |
| FAQ: closed-network mode with self-hosted models and offline licence validation; no GPU needed for platform; own models via OpenAI-compatible/Ollama; updates via controlled registry | uae/deploy page; llms-full.txt | AI-RE / REA |
| llms-full/platform: Kubernetes Helm chart (EKS, AKS), sovereign regions UAE/KSA/Qatar/Oman/Bahrain/Kuwait/US/EU, Core42, air-gapped no outbound connections, kill switch, SBOM/SLSA/AI-BOM | llms-full.txt; platform page | AI-RE |
| Public bundle: Vite + Astro, 22 scripts observed/parsed, 0 parse failures, 168,248 AST nodes, completeness `partial` (alias budget 512), inferences Vite (medium), astro-island and `$enabled_feature_flags` (low), 1 endpoint `/api/analytics`, 0 routes, 6 low-confidence `/blog` occurrences, no installer/Helm/update/licence logic; island `DeployPage` props `{region, suffix, slug}` | REA `analyze-web-bundle` evidence `ev_f558420b…`, view `ev_6d02d694…`; `inspect-web-page` evidence `ev_bb1ba421…`, view `ev_a00f2efc…`; targets `ev_003c25e4…` | REA |
| Page capture: 1,908 DOM nodes, 977 accessibility nodes, 22 scripts, 43 resources, 0 console, 0 network requests in 1,500 ms (2026-12-16T10:21:49.580Z–51.233Z) | REA on 2026-12-16 | REA |
| Compose one-server install, service list and networks, air-gapped bundle and no-telemetry rule, egress/kill-switch/TLS/hardening, upgrades/migrations/rollback, backup/restore, Helm v2, client rules, system API, audit events, failure modes, edge cases, tests T01–T12 | this document | Rebuild |

*NodeShift is a trademark of its owner. This project is independent and is not
affiliated with or endorsed by NodeShift.*
