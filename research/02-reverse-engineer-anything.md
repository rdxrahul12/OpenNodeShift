# 02 — Reverse Engineer Anything (REA): research notes

## 1. The GitHub topic

<https://github.com/topics/reverse-engineer-anything> collects repos where AI agents
reverse-engineer and rebuild closed software. Key repos found (2026-12-15):

| Repo | What it is |
|---|---|
| [`morluto/rea`](https://github.com/morluto/rea) | **Main tool.** "Reverse engineer anything with agents, from app behavior down to native binaries." MCP server + CLI (npm `rea-agents`), MIT. ⭐ counts in listings vary wildly (296k–495k across mirrors/dates — treat star counts as unreliable, check the repo). |
| [`AIshihzong/awesome-reverse-engineer-anything`](https://github.com/AIshihzong/awesome-reverse-engineer-anything) | Curated, checked cases: what agents rebuilt, by app, and which ones really used REA. Bilingual (EN/中文). Site: aishihzong.github.io/awesome-reverse-engineer-anything |
| [`git-sanbu/awesome-rea`](https://github.com/git-sanbu/awesome-rea) | Source-backed REA case studies (games, apps, hardware, integrations), 12 language editions. |
| [`maluramichael/awesome-reverse-engineer-anything`](https://github.com/maluramichael/awesome-reverse-engineer-anything) | Trending RE projects + star trends, refreshed daily. |
| [`smartworldarafath/REA_Skill`](https://github.com/smartworldarafath/REA_Skill) | 21 agent skills + 500 prompts for Claude Code/Codex/Cursor/Antigravity (source recovery, decompile, audits) — evaluate before use. |
| [`storytold/craft-anything`, `photocraft`, `artcraft`, …](https://github.com/storytold/craft-anything) | "Craft Anything" wave: clean-room rebuilds of closed apps (OBS, Photoshop-like tools, etc.). |
| [`kalil0321/reverse-api-engineer`](https://github.com/kalil0321/reverse-api-engineer) | Reconstruct APIs from observed traffic — relevant to our API studies. |

## 2. How REA (morluto/rea) works

From its README (MIT):

1. **You ask** your agent about an app, game or website on your computer.
2. **REA looks inside** — via tools such as Hopper, Ghidra, IDA, JADX/Kuna for
   binaries; JS/Electron/.NET/website analysis for web targets — and finds the code
   or behaviour behind the feature. REA **orchestrates** those tools; it does not
   decompile by itself.
3. **Your agent reads the evidence**: the code/behaviour, where it is used, and what
   is still unknown. It can ask REA follow-up questions.
4. **Your agent uses what it learned** to explain the feature, or to build and test a
   version for your project.

- Agents connect through **MCP**; the same steps run from the **CLI**
  (e.g. `npx -y rea-agents@latest analyze-javascript-application /path/to/app --json`).
- Analysis runs **locally**; results include evidence and stated limitations.
- Setup: `npx rea-agents setup` from a trusted folder **outside** the target project;
  choose your agent, approve the plan, restart the agent. Update with
  `npx rea-agents@latest setup`. Docs: <https://rea.tools/get-started/>,
  installation/CLI/MCP-contract guides in the repo (`docs/getting-started/`, `docs/reference/`).
- Also in the box: practice/RL environments built from recorded web/desktop sessions —
  useful later for testing our agent features.
- License: REA-authored code MIT; third-party tools keep their own licences.
  You must legally hold licences for commercial tools (IDA/Hopper/JEB).
- Disclaimer (paraphrased): lawful research, education, interoperability, preservation,
  and analysis of software you own or are authorised to examine.

## 3. What REA can and cannot do for **this** project

NodeShift is a **closed SaaS/web platform**. We do not have its binaries or source,
and we must not obtain them unlawfully. So our use of the REA method is:

- ✅ **Website/behaviour analysis**: REA website/JS analysis + manual observation of
  public pages, docs, `llms-full.txt`, the Anonymization Lab behaviour, pricing/about
  pages (public). Record evidence per feature.
- ✅ **Spec-first rebuild**: turn observed behaviour into a SPEC, then clean-room code.
- ✅ **Verification loops**: REA-style "explain with evidence, state limitations" for
  every feature; tests derived from observed examples.
- ✅ **API behaviour**: public API shapes (OpenAI-compatible endpoints are documented
  behaviour) — we implement the same *standard* API, our own code.
- ❌ No decompiling NodeShift private binaries (we have none, and will not seek any).
- ❌ No copying their code, JS bundles' proprietary logic, assets, copy, or branding.
  Public JS bundle *structure* may inform "what requests exist" only where lawfully
  accessible on a normal public page view — and even then we record behaviour, not code.
- ❌ No use of leaked/cracked material, other people's accounts, or unauthorised access.
  Trials/demos only with real accounts we are entitled to use, respecting terms.

This matches REA's own tags in the awesome lists: `REA` = provably used REA,
`AI-RE` = AI reverse engineering with other tools, `Rebuild` = clean-room rewrite
with no RE evidence. **Our features will mostly be `AI-RE` + `Rebuild`** — and that is
fine, provided the evidence trail is honest. Each SPEC must say which tag applies.

## 4. Local clone in this folder

- Clone target: `references/rea/` (`git clone --depth 1 https://github.com/morluto/rea.git`).
  Clone log: `references/clone-rea.log`. See `references/README.md`.
- The repo is large (~14k commits upstream; shallow clone still big and slow on some
  networks — run it in the background and check the log, do not block planning on it).
- After cloning: read `references/rea/README.md`, `AGENTS.md`, `docs/getting-started/`
  before running `npx rea-agents setup`. Run setup from a folder **outside** this
  project target folder, per upstream guidance, and back up agent config first
  (setup does this itself).

## 5. REA workflow adapted for NodeShift (our standard loop)

For each feature area (anonymisation, probes, gateway, admin, connectors, agents,
meetings, deploy):

1. **Question** — one focused question (template in `prompts/MASTER_PROMPTS.md` P1).
2. **Observe** — public pages + REA website analysis; save evidence notes with URLs/dates.
3. **SPEC** — `research/specs/<feature>.md`: behaviour, inputs/outputs, rules,
   edge cases, failure modes, unknowns, evidence links, REA tag (`REA`/`AI-RE`/`Rebuild`).
4. **Clean-room build** — implement from SPEC only; different author/agent pass than
   the observer where possible; no NodeShift assets/text/code.
5. **Verify** — SPEC-derived tests (observed examples become test cases); record results.
6. **Review** — licence check, branding check, "would an auditor see fail-closed?" check.

## 6. Sources

- <https://github.com/topics/reverse-engineer-anything>
- <https://github.com/morluto/rea> (README, license, docs links)
- <https://github.com/AIshihzong/awesome-reverse-engineer-anything> + site (REA definition, tags)
- <https://github.com/git-sanbu/awesome-rea>
- <https://github.com/maluramichael/awesome-reverse-engineer-anything>
- <https://github.com/smartworldarafath/REA_Skill>
- Search results for `rea.tools` guides (get-started, CLI/evidence, MCP prompts, supported targets)
