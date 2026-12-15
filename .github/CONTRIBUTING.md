# Contributing to OpenNodeShift

Thank you for helping. Small, clear changes win. Read this first — it takes two minutes.

## Before you start

- Open an issue first for anything larger than a typo fix. Say what and why.
- One issue / one pull request. Small PRs merge fast; big PRs wait.
- This project is built **clean-room**: we implement from our own SPECs in `research/specs/`
  (to be created in Phase 1). Never paste code, copy, assets, or branding from NodeShift
  or any other closed product. Public behaviour facts with a source link are welcome.

## Ways to help right now (planning phase)

- Review the SPECs and prompts in `research/` and `prompts/` — accuracy matters most.
- Add a researched fact with its URL and date (public sources only).
- Improve Arabic translations (EN/AR parity is a project rule).
- Report a dead link or a wrong claim by opening an issue with the source.

## Code contributions (from the MVP phase)

1. Fork, branch from `main`: `feat/<short-name>` or `fix/<short-name>`.
2. Write or update tests first (SPEC-derived cases live in `tests/` per feature).
3. Placeholders never reach a provider; real values never reach logs. Test both.
4. Run the checks listed in your PR template. All must pass, no exceptions.
5. Update docs in the same PR: README status table, SPEC, and `docs/THIRD_PARTY.md`
   if you add a dependency (licence must fit AGPL-3.0 — check before you add).

## Rules that never bend

- **Fail-closed:** if PII detection cannot run, the request stops. Never send raw data.
- **No fake claims:** no demo, number, or certification we cannot prove.
- **No secrets in git:** keys live in env/secret stores, never in files or logs.
- Be kind. [`CODE_OF_CONDUCT`](CODE_OF_CONDUCT.md) applies everywhere.

## Getting unstuck

Open a `question` issue. A maintainer replies within 48 hours.
