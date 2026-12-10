# Night Watch: engineering log

Format and rules: see `AGENTS.md` §3. Status block is rewritten every commit; entries below are append-only.

<!-- STATUS:BEGIN -->
## Current status
- **Phase:** engine v1 (validation, ordering, idempotency, ledger, pipeline, features, LLM rule compiler) pushed; Render redeploying
- **Live URL:** https://night-watch-sh54.onrender.com  (Render Free, Singapore, service `night-watch-sh54`, auto-deploy from `main`)
- **Last replay (local):** Night 0 `checks 40/40, deliveries fully correct 7/7` (+ `--dup`: duplicates identical 7/7)
- **Last replay (live):** skeleton only so far (`/health` 200 in 1.2 s); engine replay after this deploy
- **Working:** everything in PS §5-§10 except the hand-written fallback parser
- **Broken / missing:** hand-written fallback parser; scenario nights in `tests/nights/`; README
- **Next 3 steps:** 1) live replay after deploy 2) scenario nights (ooo, drops, dup, invalid, rush, verdicts, freeze, capacity) 3) fallback parser
- **Blockers / questions for team lead:** (a) add env var `GEMINI_API_KEY` in the Render dashboard (Environment tab of `night-watch-sh54`) with the FULL key: your local `.env` value is missing the leading `AQ.` (the code re-adds it, but please fix both); (b) create a free UptimeRobot / cron-job.org monitor: GET `https://night-watch-sh54.onrender.com/health` every 5 min, keep it running until 12 Dec 22:00 (Render Free sleeps after 15 min idle)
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

### [18:34 BST] Worker start: spec read, stack + host chosen, skeleton
- **Goal:** read the pack, decide stack/host with the team lead, ship an ACK-only skeleton for W-01.
- **Changes:** `app/main.py` (Starlette app: `GET /health` -> `{"status":"ok"}`, `POST /decide` -> plain ACK, 400 MALFORMED_JSON for non-JSON / non-object bodies), `app/__init__.py`, `requirements.txt` (starlette, uvicorn, httpx), `.python-version`, `.env.example` (names only, no values).
- **Decisions:**
  - Stack: Python 3.12 + Starlette + uvicorn, **one process, one worker**. All night state lives in memory in that process; asyncio's single thread runs each event's pipeline without awaits, so a rush of 30 requests on one account is serialised for free (no double spending) (PS §6, §12).
  - Host: team lead chose **Render Free** (Singapore) + an external pinger on `/health` every 5 min so the instance never idles out (Render Free sleeps after 15 min idle; a cold start would break the 8 s limit, PS §12). Netlify/Vercel rejected: serverless functions keep no memory between requests and run many copies, so per-night state would be lost/split.
  - Rule compiler: team lead provided a **paid-tier Gemini key** -> LLM compiles each rule text (temperature 0, cached by text, output validated against the keyword table), hand-written parser as fallback. Key only in env vars (`GEMINI_API_KEY`), never in git.
- **Spec refs:** PS §5 (API), §5.1 (HTTP behaviour), §12 (time limits), RL §1.8 (compile counts toward 8 s).
- **Tests:** local `curl` on `/health` (200 ok), `/decide` with `{"a":1}` (ACK) and `xx` (400 MALFORMED_JSON).
- **Deploy:** not yet (this commit is what Render will build).
- **Problems / open questions:** W-02 (multi-rule combination) decided in the ledger/rules commit.
- **Watcher items:** W-01 in progress (skeleton pushed, Render service next).
- **Next:** create the Render web service, verify `/health` over HTTPS, record URL.

### [18:42 BST] Engine v1: validation, sequencer, ledger + pipeline, features, LLM compiler
- **Goal:** the whole decision path of PS §6-§10 and RL §1-§2, Night 0 green.
- **Changes (one module per concern):**
  - `app/validation.py`: shape checks -> 400 codes. Fixed check order: envelope present -> `type` string/known (UNKNOWN_TYPE) -> envelope values (seq int >= 1, ts/received_at format `YYYY-MM-DDTHH:MM:SS+06:00`, received_at >= ts) -> type fields in PS §7.3 order (absent/null -> MISSING_FIELD, wrong type/enum/non-positive amount/bool-as-int -> INVALID_FIELD). Customer block (7 fields), counterparty (`first_seen` key required, may be null), merchant, beneficiary, config, ruleset all checked. `memo` optional (absent/null ok, else string).
  - `app/main.py`: HTTP layer. MALFORMED_JSON (not JSON / not object) -> validate -> UNKNOWN_SESSION (no SESSION_START seen) -> UNKNOWN_ACCOUNT (money event account, or INTERNAL counterparty, not in config.accounts) -> sequencer. 400s are never stored and don't take the seq's turn (PS §8.4).
  - `app/sequencer.py`: per-night ordering + idempotency. All accepted events go into a buffer keyed by seq; one drain coroutine processes `next_seq` strictly in order; each HTTP request waits on its own future. Duplicate (same seq, same payload) -> stored first response; different payload -> 409 PAYLOAD_MISMATCH; duplicate of a still-buffered event waits for the same answer; seq below `next_seq` never processed -> 409 STALE_SEQ.
  - `app/engine.py`: `Night` = one night's state (available balance per account, frozen set, open holds, holds used per Dhaka hour, confirmed-fraud payees, history) and the 7-step pipeline of PS §10.2.
  - `app/features.py` + `app/keywords.py`: keyword table as data; one generic routine computes every feature (types, key, window [t-W, t] inclusive, include-current flag, filter, aggregate count/distinct/sum/max/latest/mins_since). Built-in facts computed in `FactContext`, lazily, cached per event.
  - `app/evaluator.py`: condition evaluation with the strict typing rules of RL §1.4, `combine()` for W-02.
  - `app/compiler.py` + `app/prompt.py`: rule text -> compiled rule (see decisions).
- **Decisions:**
  - **W-02 (several matched rules):** strictest decision wins, DECLINE > HOLD > APPROVE; `reason_codes` = reasons of the matched rules in evaluation order, de-duplicated, NONE dropped, `["NONE"]` if nothing left; no match -> `[default.decision]` / `[default.reason]`. Why: PS §10.2 step 6 says "any matched DECLINE rule has freeze" (several matches can feed one final decision), PS §8.2 says reason_codes come "from the matched rules" with "order matters" (so a list in evaluation order), and the bank would not let an APPROVE rule override a DECLINE rule of the same night. One function: `evaluator.combine()`.
  - **Payload comparison ignores `received_at`:** a re-delivery is received at another time by definition; PS §7.2 says no rule or step uses it.
  - **Gap timer:** a missing seq is "noticed" when the first later event arrives; after `gap_timeout_ms` from then, every missing seq below the smallest buffered seq is given up and the night continues. Late copies (>= 4 s later, PS §6.2) then get STALE_SEQ.
  - **Concurrency:** single asyncio thread; the pipeline for a money event runs without awaiting, so two requests can never interleave inside a debit (no double spending in a 30-request rush). Only rule compilation awaits, and it runs inside the night's single drain loop, so later seqs wait behind it.
  - **Compiler:** outcome (decision/reason/freeze/stop) read by regex because the outcome words are fixed (RL §1.7 outcome table); condition compiled by Gemini (`gemini-3.5-flash`, temperature 0, JSON mode, minimal thinking) with the keyword table + conventions + Night 0 examples in the system prompt (`app/prompt.py`); output validated (ops, value types, list ops). If the primary model errors or takes > 2.5 s, `gemini-3.5-flash-lite` is raced against it; first valid answer wins. Cached by exact text, so the same text always compiles the same way within the process. Compilation starts as soon as a RULES_UPDATE arrives (prefetch), before its seq's turn. Concepts not in the table compile to `unknown.*` facts = always missing (RL §1.6 item 5). A rule that cannot be compiled gets a never-matching condition instead of a 422: RL §1.8 says the expected answer is always the ACK, so a 422 can only lose checks.
  - Facts in the response: every built-in fact + feature read by any enabled rule of the live ruleset (never `event.*`, never unknown names), `null` when missing (PS §8.2). Steps 2/3 and money-in responses send `facts: {}`.
  - Hold capacity key = `ts[:13]` (date + hour on the Dhaka clock, since every ts is +06:00); only final HOLDs consume it (PS §10.3).
- **Spec refs:** PS §6, §6.2, §7.2-§7.7, §8.2-§8.4, §10.1-§10.5; RL §1.3-§1.8, §2.
- **Tests:** `python tools/replay_night.py --base http://127.0.0.1:8012 problem/Night_Watch_Night_0.json` -> `REPLAY P-03: checks 40/40, deliveries fully correct 7/7, max latency 24ms`; with `--dup` -> `duplicates identical: 7/7`, 40/40. (Use 127.0.0.1, not localhost: on Windows `localhost` adds a 2 s IPv6 fallback per request.) Gemini compile of the Night 0 texts: 1.2-2.3 s per rule, output identical to RL §1.7.
- **Deploy:** pushing this commit triggers the Render auto-deploy; live replay in the next entry.
- **Problems / open questions:** Render needs `GEMINI_API_KEY` set by the team lead, otherwise every rule falls back (hand parser not written yet -> rule never matches).
- **Watcher items:** W-01: live URL recorded (`/health` 200). W-02: decided above (strictest wins), switchable in `evaluator.combine()`. W-03: local replay pasted above; live replay after this deploy.
- **Next:** live replay; scenario nights; hand-written fallback parser.
