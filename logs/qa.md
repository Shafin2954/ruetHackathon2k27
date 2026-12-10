# QA / ops log (teammate 3)

Owner: teammate 3 (see `docs/TEAM.md`). **20:28 BST: teammate 3 had made no commits, so worker B (Atef-ui, teammate 2) took over QA/ops as well, at the user's request; team lead please confirm. B keeps writing only QA-owned files here (`tests/nights/*.json`, `docs/VIDEO_SCRIPT.md`, this log).** One entry per commit: what scenario night you added, which spec § it tests, and how you computed the expected answers.

<!-- STATUS:BEGIN -->
## Current status
- **Owner now:** worker B (teammate 2) acting as QA since 20:28 BST
- **Live URL:** https://night-watch-sh54.onrender.com, `/health` 200 in 0.33 s at 20:26
- **Last live replay (21:00, `--dup`, code 9889729 = W-25):** P-03 40/40, CORE-ISO 77/77, CORE-LEDGER 116/116, CORE-ORDER 85/85, CORE-RUSH 190/190, QA-REALISTIC-RULES 116/116; duplicates identical on all; max latency 2.2 s
- **External uptime monitor:** NOT confirmed (blocker below)
- **Next:** live replay every ~30 min until 21:45 (21:00, 21:45); refresh the ⟳ numbers in `docs/VIDEO_SCRIPT.md` at 21:45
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

### [20:31 BST] Video script drafted (`docs/VIDEO_SCRIPT.md`)
- **Goal:** GUIDE.md §6b: the explanation video script from the logs (problem -> architecture -> rules -> ordering/ledger -> results).
- **Changes:** new `docs/VIDEO_SCRIPT.md`: six sections, about 5 minutes (~800 words), two speakers (Lead = team lead, T2 = teammate 2 as worker B + QA), screen cues per section, a numbers table with the source of every number, a shot list, and the exact live replay command. Numbers marked ⟳ must be refreshed after the 21:45 live replay.
- **Decisions:** every claim checked against the code and logs (e.g. compile order and who wins between LLM and parser from `app/compiler.py` and README; rush "exactly 10 approved" from the watcher's review; 545 corpus sentences = 355 by B + 190 by A; 49 features + 8 built-ins from `app/keywords.py`). Honest limits included (in-memory state on Render Free, combination rule is our interpretation, parser is a safety net at about 85-90% on blind wording).
- **Spec refs:** PS §11.2, §13 (video breaks ties only).
- **Tests:** n/a (document). Word count of the spoken lines: 807.
- **Deploy:** not deployed (docs only).
- **Problems / open questions:** the *Participant Guidelines* (not in the problem pack) may set a length / format / upload rule for the video: team lead please check before recording. README "AI assistants used" still has the B and QA placeholders (reported to A as R-6 in `logs/worker-b-rules.md`).
- **Next:** live replay at 21:00; refresh ⟳ numbers at 21:45.

### [20:48 BST] QA night updated for W-25 (multi-match reason_codes)
- **Goal:** W-25 asks to update night expectations that relied on the old reason_codes behaviour.
- **Changes:** checked every night file: Night 0, the four core nights and the QA night have no delivery with two matched rules, so no expected answer changes. Because then no replay night tests W-25 at all, `tests/nights/realistic_rules.json` gets seq 14 (REMITTANCE_IN, A-2 +50000) and seq 15 (night-hour DECLINE rule + elderly-scam HOLD rule both match -> DECLINE `["ACCOUNT_TAKEOVER"]`, matched `["G-NIGHT", "G-SCAM"]`); SESSION_END is now seq 16.
- **Decisions:** same expected answers as `tests/test_rules_engine.py` night H (worker B).
- **Spec refs:** PS §8.2, §10.2; organizer clarification 20:31 (W-25).
- **Tests:** offline engine run: seq 15 fails on the current code (reason_codes has the HOLD rule's reason too) and passes with the W-25 fix simulated. Live replay of this night will show the same 1 failing check until A deploys W-25.
- **Deploy:** not deployed.
- **Problems / open questions:** none.
- **Next:** live replay 21:00 (expect QA night 1 check red if W-25 is not deployed yet).

### [21:01 BST] Live replay 21:00: every night 100%, W-25 live
- **Goal:** scheduled QA live check (GUIDE.md §6b, every ~30 min).
- **Changes:** none (log only).
- **Decisions:** none.
- **Spec refs:** PS §5, §6, §12.
- **Tests:** live `https://night-watch-sh54.onrender.com`, `--dup`, at 21:00 on main 276cdb9 (app code 9889729): P-03 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, **QA-REALISTIC-RULES `116/116`** (incl. seq 15, the W-25 multi-match case: DECLINE `["ACCOUNT_TAKEOVER"]` only); duplicates identical on all; max latency 2212 ms.
- **Deploy:** not deployed.
- **Problems / open questions:** external uptime monitor still unconfirmed (status block).
- **Next:** final live replay 21:45; refresh ⟳ numbers in `docs/VIDEO_SCRIPT.md`.

### [21:18 BST] Validation probe (21 subtle cases) + score self-assessment
- **Goal:** strongest evidence for the Validation dimension (7 marks) beyond CORE-ORDER's one-case-per-code, and an honest per-dimension estimate for the team.
- **Changes:** none committed (probe script run against a local `RULES_LLM=off` server on port 8766, then stopped).
- **Tests:** 21 cases, all as the spec requires: amount 10.5 / true / 0 / "100" -> 400 INVALID_FIELD; unknown rail / segment / age band -> INVALID_FIELD; ts with "Z", fractional seconds, 30 Feb -> INVALID_FIELD; `counterparty.first_seen` key absent -> MISSING_FIELD, bad date -> INVALID_FIELD; customer.id null and device_id absent -> MISSING_FIELD; seq 0 / "2" -> INVALID_FIELD; type "transfer" -> UNKNOWN_TYPE; INTERNAL to an unknown A- account -> UNKNOWN_ACCOUNT; a JSON array body -> MALFORMED_JSON; memo absent -> 200. One case first looked wrong: received_at earlier than ts -> 400 INVALID_FIELD; PS §7.2 says received_at is "never earlier than ts", so that is an impossible value and the server is right (my expectation was wrong).
- **Self-assessment (our tests, not the grader's):** Facts & features 18 and Rule engine 14: every test green (features 30/30, engine nights exact, corpora 540/545 without AI, 61/61 blind with AI), risk = unseen wordings / LLM outage; Concurrency 12: rush exactly 10 of 30 approved, 190/190 live; Out-of-order 12: CORE-ORDER 85/85 live; Consequences 12: follows rule correctness; Ledger 10: 116/116 live; Idempotency 9: duplicates identical on every night, received_at excluded (organizer-confirmed); Validation 7: 21/21 subtle cases + all codes; Isolation 6: 77/77 live. Biggest risk overall: uptime during the 48 h (external monitor unconfirmed; a restart loses open nights).
- **Deploy:** not deployed.
- **Next:** final live replay 21:43.
