# 03 — How trending repos are made: research notes

Date: 2026-12-15. Sources at the end. This file is the evidence.
The rules we follow from it are in `../docs/GROWTH_PLAYBOOK.md`.

## 1. How GitHub Trending works

- GitHub has never published the full formula. Its 2013 launch post says Trending
  weighs stars, forks, commits, follows and pageviews, and weights recent events more.
- Community evidence (GitHub Discussion #163970 and trending guides): the score looks
  like a **ratio — current star gain ÷ the repo's normal daily gain**.
  A small repo that jumps from 2 to 80 stars/day can outrank a huge repo at its normal pace.
- There are 3 windows (today / this week / this month) and a **language filter**.
  A language list is less crowded than "All languages" — so the language GitHub detects matters.
- Trending recalculates several times a day. The daily list resets at midnight UTC.
- Practical meaning: **launch in one burst** — put all channels inside one 24–48 hour
  window (Show HN, Reddit, X, Product Hunt, communities). One burst beats ten slow posts.
- Never buy or trade stars. It breaks GitHub rules and trending systems filter it.

## 2. What the first screen of a trending README does

Research on what gets starred agrees on the first screen. In order:

1. **One sentence**: what it does + who it is for.
2. **Proof it works**: screenshot, short GIF, or short video above the fold.
   This is the single biggest improvement for most repos.
3. **Copy-paste install / first run command**: if trying it takes >1 minute, most leave.
   The command must work on a clean machine. Test it as written, in a fresh container.
4. **Why**: what it does better than the obvious alternative (one short paragraph or table).

Below the fold: features, config, examples, docs links, contributing, license.

Badges: a few only (build, version, license). A wall of badges pushes the message down
and looks like noise.

Honest finding from data research (`nabielyr/what-gets-starred`): rich READMEs correlate
with stars, but among similar repos the effect is small. README quality is **hygiene, not magic**.
The product demo + launch burst drives stars. Do not fake a demo or a quickstart that does not run.

## 3. Patterns in top AI repos (Open WebUI, LiteLLM, LibreChat)

- Big banner or demo image near the top, then the one-line pitch in bold.
- "Key Features" list with emoji bullets (Open WebUI pattern) — keep ours short and true.
- Extreme ease of install: Docker one-liner / one compose file (Open WebUI, LibreChat).
- Docs site linked everywhere (docs.*), README is the landing page, docs carry detail.
- Comparison tables ("at a glance") help visitors choose fast.
- Multiple language READMEs later (Open WebUI has 10+) — only after the English README is stable.
- Releases with notes, Discord/community link, sponsor/enterprise note only when real.

## 4. GitHub surfaces that spread a repo (free, 5–30 minutes each)

- **About**: description with the words people search + website/docs link.
- **Topics**: up to 20. Topic pages and GitHub search/explore use them. Include language,
  domain and category words (e.g. `ai`, `llm`, `self-hosted`, `docker`).
- **Social preview image** (Settings → General, 1280×640): the card shown when the link
  is shared on X/Slack/Discord/LinkedIn. Without it, a grey card lowers clicks. Project
  name + one line on a solid background is enough.
- **Releases**: tagged releases with short notes. Watchers follow them.
- **Awesome lists**: one accepted PR to a good `<name>-awesome-list` gives durable traffic.
- **Pin the repo** on the profile. Link the repo (not a landing page) in launch posts —
  GitHub shows new stars to followers, which multiplies a launch.
- **Community profile checklist**: README, LICENSE, CODE_OF_CONDUCT, CONTRIBUTING,
  SECURITY, issue templates, PR template. Full green = trust signal. (GitHub Docs.)

## 5. Launch pattern that works (24–48h burst)

1. Repo + README + demo ready **before** announcing. A half-finished launch burns the audience.
2. Same week / same 48h: Show HN (link repo, show a demo), 1–2 right subreddits,
   X post with demo GIF, Product Hunt (if a hosted/demo story exists), relevant Discords/Slacks.
3. Adapt the post to each channel. Same text everywhere looks like spam.
4. Answer every comment fast. Turn comments into docs fixes and issues within 24h.
5. After the burst: weekly small releases + a short technical post. Each appearance
   raises the baseline, so the next burst works better.

## 6. Maintenance standards of trending repos

- Issues answered in <48h; `good first issue` labels; templates for bugs/features.
- Changelog per release; semantic tags `v0.1.0` etc.; never reuse a tag.
- README updated in the same PR as a user-facing change. Quickstart re-tested on a clean machine.
- Dependabot/security updates on; SECURITY.md with a real reporting path.
- Star-history and "trending" badges only when true. No fake numbers, ever.

## 7. Sources

- <https://gitdebt.com/blog/get-more-github-stars> — README first screen, quickstart test rule
- <https://gitarena.dev/blog/how-to-get-more-github-stars> — About/topics/social preview/releases
- <https://www.studio1hq.com/blog/how-to-get-github-stars-open-source-launch> — repo as landing page, launch system (Memori/OpenLore cases)
- <https://www.studio1hq.com/blog/how-to-trend-on-github> — trending = star velocity in a window; language lists; no bought stars
- <https://gitwow.org/blog/how-to-get-on-github-trending> — 48-hour launch plan, daily reset UTC
- <https://buygithub.com/blog/how-github-stars-work> — ratio theory, Discussion #163970
- <https://github.com/nabielyr/what-gets-starred> — data: README richness is hygiene, not a growth hack
- <https://github.com/the-open-agent/oss-skills/blob/master/skills/launch-and-growth/SKILL.md> — topics, social preview, releases, awesome lists
- <https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/about-community-profiles-for-public-repositories> — community profile checklist
- <https://docs.github.com/en/repositories/creating-and-managing-repositories/best-practices-for-repositories> — README/license/contributing/CoC basics
- <https://docs.openwebui.com/features> and <https://github.com/open-webui/open-webui> — top AI repo README/feature patterns
- <https://docs.litellm.ai/docs> — gateway repo quickstart pattern (one interface, 100+ models)
