# QA / ops log (teammate 3)

Owner: teammate 3 (see `docs/TEAM.md`). **20:28 BST: teammate 3 had made no commits, so worker B (Atef-ui, teammate 2) took over QA/ops as well, at the user's request; team lead please confirm. B keeps writing only QA-owned files here (`tests/nights/*.json`, `docs/VIDEO_SCRIPT.md`, this log).** One entry per commit: what scenario night you added, which spec § it tests, and how you computed the expected answers.

<!-- STATUS:BEGIN -->
## Current status
- **Owner now:** worker B (teammate 2) acting as QA since 20:28 BST
- **Live URL:** https://night-watch-sh54.onrender.com, `/health` 200 in 0.33 s at 20:26
- **Last live replay (20:28, `--dup`):** P-03 40/40, CORE-ISO 77/77, CORE-LEDGER 116/116, CORE-ORDER 85/85, CORE-RUSH 190/190, QA-REALISTIC-RULES 101/101; duplicates identical on all; max latency 2.2 s
- **External uptime monitor:** NOT confirmed (blocker below)
- **Next:** live replay every ~30 min until 21:45; `docs/VIDEO_SCRIPT.md` before 21:30
- **Blockers / questions for team lead:** create (or confirm) the external monitor: UptimeRobot or cron-job.org, HTTP GET `https://night-watch-sh54.onrender.com/health` every 5 min, running until 12 Dec 22:00. A human must do this (AGENTS.md §6: agents never create accounts). The built-in self-ping cannot wake a stopped instance (WATCHER.md review of 1549b3f).
<!-- STATUS:END -->

## Scenario nights to write in `tests/nights/` (same format as `problem/Night_Watch_Night_0.json`)
- [x] `ooo_and_gap.json` -> covered by A's `tests/core_nights/ordering_gap_dup_validation.json` (CORE-ORDER)
- [x] `late_copy.json` -> covered by CORE-ORDER (`delay_ms`, 409 STALE_SEQ)
- [x] `duplicates.json` -> CORE-ORDER (409 PAYLOAD_MISMATCH) + `--dup` on every night
- [x] `validation.json` -> CORE-ORDER (all six 400 codes incl. MALFORMED_JSON via `raw`)
- [x] `ledger.json` -> `tests/core_nights/ledger_holds_verdicts_freeze.json` (CORE-LEDGER)
- [x] `freeze_capacity.json` -> CORE-LEDGER + `tests/nights/realistic_rules.json` (capacity on a matched rule, freeze)
- [x] `rules_update.json` -> `tests/nights/realistic_rules.json` (RULES_UPDATE disables a rule; features see earlier events) + B's offline `tests/test_rules_engine.py`

## Entries

### [20:28 BST] QA takeover, live replay of every night, realistic-rules night over HTTP
- **Goal:** take over QA/ops (teammate 3 absent); check the live service end to end; fill the one gap in the scenario nights.
- **Changes:** new `tests/nights/realistic_rules.json` (QA-REALISTIC-RULES, 14 deliveries): three realistic desk rules (account takeover after device change + password reset + new beneficiary; scam call to an elderly customer; night-hour payment away from home) through HTTP + the sequencer, with an out-of-order wave (seq 5 before seq 4). Expected answers were worked out by hand (same night as `tests/test_rules_engine.py` night H, where every field cites its spec section). Checklist above: items already covered by A's `tests/core_nights/*.json` ticked with the file that covers them.
- **Decisions:** no duplicate nights for what CORE-ORDER / CORE-LEDGER / CORE-RUSH / CORE-ISO already cover; the missing piece was English rules + features + pipeline over HTTP.
- **Spec refs:** PS §6, §8.2, §10.2-§10.5; RL §1.6, §2.
- **Tests:** local server with `RULES_LLM=off`, `--dup`: QA-REALISTIC-RULES `101/101`, P-03 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all. **Live** (`https://night-watch-sh54.onrender.com`, `--dup`): same six results, all 100%, max latency 2154 ms (P-03), 2113 ms (QA night: first compile of 3 new rule texts, at most 3 OpenAI calls, about $0.01).
- **Deploy:** not deployed (QA files only; this push redeploys Render with the same code, W-09).
- **Problems / open questions:** external uptime monitor unconfirmed (status block).
- **Next:** `docs/VIDEO_SCRIPT.md`; live replay again around 21:00 and 21:45.
