# Night Watch: engineering log

Format and rules: see `AGENTS.md` §3. Status block is rewritten every commit; entries below are append-only.

<!-- STATUS:BEGIN -->
## Current status
- **Phase:** setup done by watcher; worker starting
- **Live URL:** _not deployed yet_
- **Last replay (local):** n/a
- **Last replay (live):** n/a
- **Working:** repo scaffolding, hooks, replay harness
- **Broken / missing:** the service itself
- **Next 3 steps:** 1) choose stack + host 2) deploy skeleton (W-01) 3) ordering + ledger + validation
- **Blockers / questions for team lead:** repo must be made PRIVATE before the first push
<!-- STATUS:END -->

---

## Entries

### [18:25 BST] Repo bootstrap (watcher)
- **Goal:** give the worker agent a rulebook, a log format, guard rails and a test harness before any code is written.
- **Changes:** `AGENTS.md` (worker rules), `CLAUDE.md`, `WATCHER.md` (feedback channel), `log.md`, `README.md` skeleton,
  `docs/SPEC_CHECKLIST.md` (spec digest + traps), `problem/` (problem pack + text extractions), `tools/replay_night.py`
  (replays a night file against a base URL and diffs every graded field), `.githooks/` (freeze at 21:58 BST, secret scan,
  log-required, block push while repo is public), `.gitignore`, `.gitattributes`.
- **Decisions:** single `main` branch; worker owns code + `log.md`; watcher owns `WATCHER.md` only. Freeze 2 minutes before
  the 22:00 lock so a slow push cannot cross the line.
- **Spec refs:** PS §4 (timeline), PS §5 (API), PS §13 (submission).
- **Tests:** `python tools/replay_night.py --selftest` (harness only, no server).
- **Deploy:** not deployed.
- **Problems / open questions:** multi-rule decision combination not explicit (W-02). The "Participant Guidelines" doc mentioned in
  PS p.4 is not in the zip; check https://ruetcsefest2k27.xyz/ if needed.
- **Watcher items:** W-01..W-03 opened.
- **Next:** worker: read the PDFs, then W-01.
