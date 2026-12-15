# references/ — external tools cloned for study (not our product code)

| Folder / file | What | Source | Licence |
|---|---|---|---|
| `rea/` | REA — Reverse Engineer Anything (MCP server + CLI for AI agents: inspect binaries, JS/Electron apps, .NET, APKs, firmware, websites; explain with evidence; rebuild) | <https://github.com/morluto/rea> (topic: <https://github.com/topics/reverse-engineer-anything>) | MIT (REA-authored code); third-party tools keep their own licences |
| `clone-rea.log` | Clone command output + completion marker | local | — |

Rules:
- This folder is a **study clone**. It is not part of our product, must not be
  committed into the future product repo, and is a shallow clone (`--depth 1`).
- We use REA for lawful, authorised analysis only (its own disclaimer):
  public website behaviour, education, interoperability.
- To set REA up: read `rea/README.md` + `rea/docs/getting-started/installation.md`,
  then run `npx rea-agents setup` from a trusted folder **outside** the target
  project (setup backs up your agent config first).
- If the clone is incomplete (large repo, slow network), re-run:
  `git clone --depth 1 --single-branch https://github.com/morluto/rea.git references/rea`
  and check `clone-rea.log` for `EXIT:0`.
