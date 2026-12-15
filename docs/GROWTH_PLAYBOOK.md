# GROWTH PLAYBOOK — Rules to make OpenNodeShift trend

Saved rules. Follow them for every release, README change, and launch.
Evidence: [`../research/03-trending-repos-growth.md`](../research/03-trending-repos-growth.md).
Goal: [`../GOAL.md`](../GOAL.md). Build plan: [`PLAN.md`](PLAN.md).

Repo: <https://github.com/rdxrahul12/OpenNodeShift>

---

## Rule 0 — Honesty rules (never break)

1. Never buy, trade, or ask for fake stars. It breaks GitHub rules.
2. Never show a demo, install command, or number that does not work today.
   If it is planned, write **Planned**.
3. Never claim ISO 27001 / SOC 2 unless we hold the certificate.
4. Link the **repo**, not a landing page, in launch posts. Stars on the repo spread to followers.
5. Every claim in the README must link to a doc, a test, or a release.

## Rule 1 — The README first screen (the landing page)

Order is fixed. Do not move items above this line:

1. Name + one-line banner image (`assets/banner` — real screenshot once MVP runs).
2. **One sentence**: what it does + who it is for.
   > OpenNodeShift is a free, open-source, self-hosted private AI platform for regulated
   > teams — mask personal data before any AI model sees it, enforce policy on every
   > prompt, and audit everything. Run it anywhere. Integrate via an OpenAI-compatible API.
3. 3–5 badges max: license, build status, release version, stars (auto).
4. **Proof**: demo GIF/video (20–40s) or screenshot. Until MVP: an architecture diagram
   plus the exact words "Live demo coming with the MVP" — never a fake screenshot.
5. **Try it**: one copy-paste command block. Rule: run it on a clean machine/container
   before every README change. If it needs a step you did not write, the README is wrong.
6. **Why us**: short comparison table vs closed/API-only alternatives (facts only).

Below the fold, in this order: Features (with status) → Architecture → Quickstart →
Configuration → API/integrations → Roadmap → Contributing → Security → License.

## Rule 2 — GitHub settings checklist (set once, check monthly)

Set in repo Settings / About (manual, cannot be done by git push):

- [ ] **Description** (paste-ready):
  `Open-source, self-hosted alternative to NodeShift: private AI gateway with PII anonymization, guardrails, multi-model chat, RAG, agents and audit. Arabic + English.`
- [ ] **Website**: docs site URL when live (else leave blank — never link a dead page).
- [ ] **Topics** (paste all 20):
  `open-source` `ai` `artificial-intelligence` `llm` `privacy` `pii` `anonymization`
  `guardrails` `data-protection` `sovereign-ai` `self-hosted` `docker` `kubernetes`
  `rag` `agents` `mcp` `openai-compatible` `arabic` `uae` `security`
- [ ] **Social preview** (Settings → General, 1280×640, <1 MB): name + one line
  "Private AI for regulated teams. Your data never leaves." on a solid background.
  File ready at `assets/social-preview.png` — upload it in Settings.
- [ ] Pin OpenNodeShift on the GitHub profile.
- [ ] Enable: Issues, Discussions (at MVP), Wiki off (docs live in repo), Dependabot alerts.
- [ ] Branch protection on `main`: require PR + CI pass before merge (from first code).

## Rule 3 — Community files (GitHub green checklist = trust)

Required in repo root or `.github/`: README ✓ · LICENSE ✓ · CONTRIBUTING ✓ ·
CODE_OF_CONDUCT ✓ · SECURITY ✓ · issue templates ✓ · PR template ✓.
Update them in the same PR as any process change. Templates must keep valid
`name:` / `about:` frontmatter or GitHub drops the checklist tick.

## Rule 4 — Releases (shipped rhythm beats launch luck)

- Tag `v0.1.0`, `v0.2.0`… never reuse a tag. Notes: what is new, what changed, how to upgrade.
- One small release every 1–2 weeks once code starts. Trending rewards velocity;
  a steady beat raises the baseline so each launch burst counts more.
- Every release: update README quickstart + roadmap status + CHANGELOG in the same PR.
- Publish an SBOM with each release (our own promise, from the anonymization design).

## Rule 5 — The 48-hour launch (only when MVP works)

Do not launch early. A half-finished launch burns the audience. Launch when:
demo GIF recorded, quickstart tested clean, `v0.1.0` tagged.

Stack these inside one 24–48h window (daily list resets midnight UTC):

| Hour | Action |
|---|---|
| 0 | Tag release. Post **Show HN** with repo link + demo GIF. Title: problem, not product name. |
| 0–2 | X post with the same GIF. Pin it. |
| 2–6 | 1–2 subreddits where users live (adapt post per sub). Relevant Discord/Slack channels, with mod permission. |
| 6–24 | Product Hunt (only if there is a click-and-try demo). Answer every comment in <2h. |
| 24–48 | Follow-up technical post (how anonymization works). Submit awesome-list PRs. |

File bugs/docs fixes from comments within 24h and say so publicly ("you said → we fixed").

Target list first (easier than All Languages): make sure GitHub detects the right
primary language (check `.gitattributes` a week before launch; Python/TypeScript mix).

## Rule 6 — Awesome lists & steady spread (after launch, then monthly)

Submit PRs (one list at a time, follow each list's rules, no spam):

- `awesome-self-hosted`, `awesome-llm`, `awesome-ai-gateway` / LLM-gateway lists
- `awesome-privacy`, `awesome-MCP` / MCP servers lists
- Arabic/EN AI lists once Arabic support is proven by tests

Also: answer questions on Stack Overflow/Reddit/X with a link only when it truly helps.
One helpful answer > ten promotional posts.

## Rule 7 — Weekly maintenance (1 hour, every week)

- [ ] Reply to all issues/PRs (<48h). Label `good first issue` x3 minimum, always.
- [ ] Check stars/forks/day (Insights → Traffic). Note what spiked them.
- [ ] One small public thing: release, demo clip, or short technical post.
- [ ] README still true? Quickstart still runs? Fix in same-week PR if not.
- [ ] New contributor? Thank them by name in the PR + release notes.

## Rule 8 — Content that spreads (what to post)

Works: 30s demo GIF of masking (`Sarah Malik → <PERSON_1>`), fail-closed demo,
"we killed the detector and the request stopped" clip, Arabic masking clip,
one-command install screen recording, changelog GIFs.

Post cadence at MVP: 1 demo + 1 technical write-up per release. Same asset,
adapted per channel. Never post the same text word-for-word everywhere.

## Rule 9 — Metrics (judge by velocity, not totals)

Weekly, note in `docs/GROWTH_LOG.md` (create at MVP):
stars/day (7-day avg) · forks · clones/views (Insights) · issues answered <48h % ·
quickstart success reports · awesome-list accepts. If stars/day is flat for 2 weeks:
ship a demo or a release — do not just repost.

## Rule 10 — README update checklist (copy into every release PR)

- [ ] First screen still in Rule-1 order? Demo still the current build?
- [ ] Quickstart run on a clean machine this PR? Paste the exact output in the PR.
- [ ] Features table status true (Done / In progress / Planned)?
- [ ] Badges still ≤5 and all green/working? No dead links (click every link)?
- [ ] Arabic section updated with the change (EN+AR parity from MVP on)?

---

## Status log

- 2026-12-15: Playbook created. Repo created empty by owner. Initial files pushed
  (README, goal/research/plan/prompts, community files, license). Settings checklist
  (Rule 2) is manual — owner to paste description/topics/social preview in GitHub UI.
- Launch (Rule 5) is **blocked until MVP demo + quickstart work**. Do not launch early.
