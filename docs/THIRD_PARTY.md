# Third-party licence inventory

Every dependency, tool, model, font, and dataset we ship or embed must appear here
with its licence. Rule: check the licence **before** adding. It must be compatible
with our AGPL-3.0 licence. Update this file in the same PR that adds the component.

| Component | Used for | Licence | Our use |
|---|---|---|---|
| Python 3.12 standard library | Detection service + gateway runtime (HTTP, JSON, SQLite, subprocess, `zoneinfo`, `hmac`) | PSF License 2.0 | Runtime dependency; no third-party Python packages in MVP |
| `python:3.12-slim` container image | Base for `deploy/compose/Dockerfile.detect`, `Dockerfile.gateway`, `Dockerfile.guardrails` | PSF + Debian licences | Pinned by digest `sha256:5b5fe805...` |
| `cryptography` 45.0.7 | AES-256-GCM detection-map encryption in Postgres; encrypted in-memory connector secret store when available | Apache-2.0 OR BSD-3-Clause | Optional Python package in detect and gateway images |
| `psycopg[binary]` 3.2.4 | Postgres persistence for maps, audit, usage | LGPL-3.0 | Optional Python package in detect and gateway images |
| `spacy` 3.8.21 | Local English NER runtime in detect | MIT | Optional Python package; falls back to heuristic when missing |
| `en_core_web_sm` 3.8.0 | English NER model weights | MIT | Installed in detect image; model licence verified as MIT |
| Vite, React, TypeScript, Tailwind CSS v4 | `apps/studio` UI workspace | MIT / Apache-2.0 | Dev dependency / frontend; see `apps/studio/package-lock.json` |
| `@xyflow/react`, `elkjs`, `lucide-react`, `@hugeicons/*`, `motion`, `@number-flow/react`, `sonner`, `@base-ui/react`, `cmdk` | `apps/studio` UI stack | MIT (each) | Frontend dependencies; check each package licence before release bundle |

Planned candidates (evaluate in Phase 0/1, do not assume approval):
Keycloak (Apache-2.0), Postgres (PostgreSQL Licence), Redis (RSAL/SSPL — prefer
Valkey BSD if needed), pgvector (PostgreSQL Licence), OpenBao (MPL-2.0),
Whisper/faster-whisper (MIT), NER model — must verify model licence separately
(weights licence ≠ code licence).
