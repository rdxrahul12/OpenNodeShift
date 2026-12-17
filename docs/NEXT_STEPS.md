# NEXT STEPS — ranked follow-up ideas

Saved 2026-12-16. Ranked by value. Check items off as they finish.
Companion to [`PLAN.md`](PLAN.md), [`GROWTH_PLAYBOOK.md`](GROWTH_PLAYBOOK.md) and
[`../prompts/MASTER_PROMPTS.md`](../prompts/MASTER_PROMPTS.md).

1. [x] **Finish the last three SPECs** — `meetings.md` (P7), `deployment.md` (P8), `api.md` (P9).
   Done 2026-12-16 (commit `952f478`).
2. [x] **Build the MVP core (P10)** — detection (rules + checksums, EN/AR), gateway with
   masking in front and restore behind, audit row per request, OpenAI-compatible endpoint.
   Done 2026-12-16: tests pass; NER model not built yet (heuristic names stand in).
   Postgres persistence for detection maps, audit rows and usage added.
   Detection maps are encrypted at rest (AES-256-GCM) with `ONDS_DETECTION_MAP_KEY`.
3. [x] **One-command install and quickstart** — Docker Compose file, install script and
   Python quickstart added; Python start path tested; Docker build and compose stack
   verified on a clean host; base image digest pinned (python:3.12-slim@sha256:5b5fe805...).
4. [ ] **GitHub UI steps** — description, topics, social preview image, pinned repo,
   private vulnerability reporting. Manual steps in the GitHub web UI.
5. [ ] **Close open SPEC gaps with public research** — variances are recorded in the SPECs;
   Manus import format and the "permission-respecting sync" wording still need re-checking.
6. [x] **English web chat UI + React studio** — chat page at `/` (English only);
   `apps/studio` node editor scaffold added. Arabic UI is not planned for now.
7. [ ] **Record a 20–40 s demo GIF from the real MVP** — growth rule. The UI is
   running; the recording and the clean Docker quickstart check are still open.
11. [x] **Phase 2 code completion (v0.1.0)** — local English NER, Anthropic/Google
    adapters, rate limits, usage summary, token budgets, admin API, streaming and
    `/v1/responses`. Live Docker/Postgres checks and the demo GIF remain open.
8. [x] **Add SPEC-derived tests to the repo** — 33 tests in `tests/` pass (SPEC examples).
9. [x] **Run P11 (feature audit sweep)** — report: `docs/AUDIT_SWEEP.md`.
10. [x] **Run P12 (licence and branding guard)** — report: `docs/LICENCE_BRANDING_GUARD.md`.

Rules: do not launch or ask for stars until items 2, 3, 7 and tag `v0.1.0` exist
(Growth Playbook Rule 5). Never fake a screenshot or demo.
