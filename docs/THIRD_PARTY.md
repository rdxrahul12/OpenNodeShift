# Third-party licence inventory

Every dependency, tool, model, font, and dataset we ship or embed must appear here
with its licence. Rule: check the licence **before** adding. It must be compatible
with our AGPL-3.0 licence. Update this file in the same PR that adds the component.

| Component | Used for | Licence | Our use |
|---|---|---|---|
| Python 3.12 standard library | Detection service + gateway runtime | PSF License 2.0 | Runtime dependency; no third-party Python packages in MVP |
| `python:3.12-slim` container image | Base for `deploy/compose/Dockerfile.detect` and `Dockerfile.gateway` | PSF + Debian licences | Dev/MVP compose image; must be pinned by digest in the release bundle (not yet done) |

Planned candidates (evaluate in Phase 0/1, do not assume approval):
Keycloak (Apache-2.0), Postgres (PostgreSQL Licence), Redis (RSAL/SSPL — prefer
Valkey BSD if needed), pgvector (PostgreSQL Licence), OpenBao (MPL-2.0),
Whisper/faster-whisper (MIT), NER model — must verify model licence separately
(weights licence ≠ code licence).
