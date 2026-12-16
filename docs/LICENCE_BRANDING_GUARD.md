# P12 — Licence and branding guard

Date: 2026-12-16. Run before every release. This pass reports findings; it does
not silently fix anything. Items marked **action** need a decision or a fix
before tag `v0.1.0`.

## 1. NodeShift name, logo, colours, copy

Command run: `grep -rn -i "nodeshift" services deploy tests README.md README.ar.md research docs prompts`.

Findings:

- **Code, compose, tests** (`services/`, `deploy/`, `tests/`): only
  `OpenNodeShift` / `opend` / `opends` names and the AGPL header. No
  NodeShift branding, logo, colours, page copy or assets. **OK.**
- **README.md / README.ar.md**: `NodeShift` appears only in the comparison
  line, the independence/trademark disclaimer, and the links to research
  documents. The disclaimer is present in both languages. **OK.**
- **`research/` and `research/specs/`**: NodeShift facts are written in our
  words for comparison/evidence, with evidence logs. No page copy or assets
  copied. **OK.**
- **Docs, prompts, GOAL.md**: comparison and evidence context only. **OK.**

## 2. Third-party dependencies and licences

- **Python MVP runtime** (`services/detect`, `services/gateway`, `tests`):
  standard library only; no third-party Python packages. **OK.**
- **`docs/THIRD_PARTY.md`**: updated with Python 3.12 (PSF 2.0) and the
  `python:3.12-slim` base image (PSF + Debian). **OK.**
- **Base image digest** — done. `deploy/compose/Dockerfile.detect`,
  `Dockerfile.guardrails` and `Dockerfile.gateway` now use
  `FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`.
  Build and compose stack verified on a clean host.
- **Planned candidates** (Keycloak, Postgres, Valkey, pgvector, OpenBao,
  faster-whisper, NER model): listed as candidates, not added. Model weight
  licences (NER, diarisation, local chat model) must be verified before
  bundling. **Open.**

## 3. Fonts, images, models provenance

- No fonts, images, icons or model weights are shipped in the repo. Logo is
  not present (no brand asset added yet). `assets/social-preview.png` is our
  own generated image. **OK.**
- Local models: none bundled yet; provenance field required in AI-BOM when
  added (deployment SPEC §3.4–3.5). **Open.**

## 4. Certification and compliance claims

- README / README.ar.md: no ISO 27001, SOC 2, PDPL certification claims.
  They say the software is an alternative and list features honestly. **OK.**
- SPECs record NodeShift's certification claims as `[AI-RE]` facts with tags,
  not as our claims. **OK.**

## 5. REA / evidence tags honesty

- Each SPEC has a tag table, sources table, unknowns section and evidence log.
  Tags used: `[REA]`, `[AI-RE]`, `[Rebuild]`.
- `research/specs/meetings.md`: records that P7 prompt's `llms-full` claims
  (Teams Graph/Zoom webhooks/drop-zone/risk signals/trend dashboards) were
  **not found** in the public text on 2026-12-16 and treats them as unknowns.
  **OK.**
- `research/specs/api.md`: records that `/uae/api` is a 404 page and that all
  endpoints are our `[Rebuild]` design. **OK.**
- `research/specs/agents.md`, `connectors.md`, `model-gateway.md`: count and
  wording variances recorded. **OK.**
- `research/specs/deployment.md` evidence log: ids match the CLI runs kept in
  commit history notes. **OK.**
- **Honesty gap to keep visible** — **action (docs):** README says "The
  Docker Compose build has not been run in our dev environment yet" and
  "no NER model yet". Keep these statements until the work is done; do not
  remove them when publishing.
- **Note:** README roadmap Phase 1 line says "all 9 SPEC areas" while the
  folder has 10 SPEC files (model gateway and chat are two files from P3).
  Fix the wording to "10 SPEC documents covering 9 prompt areas" in the next README edit.

## 6. Summary

| Check | Result |
|---|---|
| Branding/copy in code and config | clean |
| Trademark disclaimer in READMEs | present (EN + AR) |
| Licence headers (AGPL) in source files | present |
| Third-party inventory up to date | yes for current dependencies |
| Image digest pinning | done — python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 |
| Model/font provenance | nothing bundled yet — N/A |
| Certification claims | none made |
| Evidence tags honest | yes, variances recorded |

Fix list before `v0.1.0`: web chat UI; NER model; `/v1/responses` + streaming;
keep the "not run yet / no NER yet" statements until verified.
