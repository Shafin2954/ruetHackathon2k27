# Night Watch: engineering log

Format and rules: see `AGENTS.md` §3. Status block is rewritten every commit; entries below are append-only.

<!-- STATUS:BEGIN -->
## Current status: FINAL
- **Phase:** FINAL (final push at 21:14 on the team lead's instruction; nothing is pushed after the last log-only push, and nothing after 21:58). Core per PS §5-§10; rules: hand parser first -> OpenAI gpt-5.4-mini (Gemini flash-lite only if the parser cannot read the text) -> deterministic guards (invented keyword, window / include-current) -> parser tree or `unknown.*`; multi-rule combination per the organizer clarification (W-25)
- **Live URL:** https://night-watch-sh54.onrender.com  (Render Free, Singapore, service `night-watch-sh54`, auto-deploy from `main`; one uvicorn worker; self-ping every 3 min)
- **Last replay (local, 21:14, both `RULES_LLM=off` and LLM on):** Night 0 `40/40`; CORE-ISO `77/77`; CORE-LEDGER `116/116`; CORE-ORDER `85/85`; CORE-RUSH `190/190`; QA-REALISTIC-RULES `116/116`; dup identical on all
- **Last replay (live, 21:15, 2715c5b = final deploy):** Night 0 `40/40`; CORE-ISO `77/77`; CORE-LEDGER `116/116`; CORE-ORDER `85/85`; CORE-RUSH `190/190`; QA-REALISTIC-RULES `116/116`; dup identical on all; max latency 1.6 s; `/health` ok
- **Offline tests (21:14):** `test_core_combine` 10/10; `test_core_compile_guard` OK; `test_rules_corpus` 540/545 (5 None, no wrong trees); `test_rules_engine` facts 65/65, B-6 OK, night H 98/98, combination edges OK; `test_rules_features` 30/30
- **Working:** everything in PS §5-§10 + rule compile with three layers
- **Broken / missing:** nothing known. Known limit: 5 of 545 corpus texts compile to "never matches" when both LLMs are down
- **Next 3 steps:** none: frozen. Keep the service up until 12 Dec 22:00; do not push or redeploy
- **Blockers / questions for team lead:** (a) external uptime pinger on `/health` every 5 min: please confirm it is set (the service pings itself every 3 min, but an external monitor is the real guarantee); (b) make the repo public at 22:00 (team lead only)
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

### [18:50 BST] Core scenario nights, compile prefetch, team split handled
- **Goal:** prove the core (ordering, idempotency, validation, ledger, holds, verdicts, freeze, rush) with hand-computed nights; adapt to the team split (W-04).
- **Changes:**
  - `app/engine.py`: rules reached only through the frozen interface of `docs/TEAM.md` (`compiler.compile_ruleset`, `evaluator.run_rules`/`facts_read`, `features.FactContext`/`HistItem`, `keywords.GRADED_FACTS`). New `Night.prepare(ev)`: SESSION_START / RULES_UPDATE start compiling the moment they arrive (before their seq's turn); `process()` awaits that task at the turn. Explanation text now says when capacity turned HOLD into APPROVE and when the account was frozen.
  - `app/sequencer.py`: `Pending.prepared` carries the prefetch task into `process()`.
  - `app/main.py`: W-06 startup log line (`GEMINI_API_KEY is NOT set ...`) when the key is missing.
  - `tests/make_core_nights.py` (new, A-owned) generates `tests/core_nights/*.json` (A-owned; `tests/nights/` stays QA's):
    - `ledger_holds_verdicts_freeze.json`: credit, approve, HOLD (reserves), capacity 1/hour -> `HOLD_CAPACITY_EXCEEDED` (matched_rules kept), FRAUD verdict releases + marks payee -> `counterparty.confirmed_fraud` true -> DECLINE, INSUFFICIENT_FUNDS, DECLINE+freeze -> FREEZE action, money-in still credited while frozen, ACCOUNT_FROZEN, INTERNAL approve credits receiver, next Dhaka hour has fresh capacity, LEGIT captures + credits INTERNAL receiver, repeated verdict no effect, disabled rule skipped, ooo wave (5 before 4).
    - `ordering_gap_dup_validation.json`: MALFORMED_JSON (bad text, JSON array), INVALID_FIELD (amount -5, amount `true`, bad ts), MISSING_FIELD (absent field, nested null), UNKNOWN_TYPE, UNKNOWN_ACCOUNT, UNKNOWN_SESSION, all with seq 3 and none taking the turn; dropped seq 3 -> seq 4 answered after the 1500 ms gap timeout; feature counts exclude the given-up seq; late copy of 3 after 4 s -> STALE_SEQ; duplicate -> identical; duplicate with another `received_at` -> identical; different amount -> PAYLOAD_MISMATCH.
    - `rush_30_one_account.json`: 30 concurrent CARD_TXN of 1000 on a 10000 account, delivered newest-first in one wave: exactly seqs 2-11 approved (balance 9000..0), 12-31 INSUFFICIENT_FUNDS.
  - Removed my interim `app/rules_a.py` adapter (never committed): the 18:48 revision made B take over my existing rules files, so the engine calls them directly.
- **Decisions:** expected bodies are computed by hand from PS §10 (comments in the generator), not copied from the server. Kept "never 422" (RL §1.8: the expected answer is always the ACK) as recorded in TEAM.md.
- **Spec refs:** PS §6, §6.2, §8.4, §10.1-§10.5; RL §1.6, §1.8.
- **Tests:** `python tools/replay_night.py --base http://127.0.0.1:8014 tests/core_nights/*.json problem/Night_Watch_Night_0.json --dup` ->
  `REPLAY CORE-LEDGER: checks 116/116, deliveries fully correct 19/19`, `REPLAY CORE-ORDER: checks 69/69, deliveries fully correct 19/19`, `REPLAY CORE-RUSH: checks 190/190, deliveries fully correct 32/32, max latency 885ms`, `REPLAY P-03: checks 40/40, deliveries fully correct 7/7`; duplicates identical on every night.
- **Deploy:** this push redeploys Render; live replay depends on the team lead setting `GEMINI_API_KEY` (W-06).
- **Problems / open questions:** live compile blocked on the key; until B's fallback parser lands, a Gemini outage means rules never match.
- **Watcher items:** W-04: handled (engine uses the frozen interface; rules files are B's after B's first log commit). W-06: startup warning added; key is the team lead's action. W-05: restart risk acknowledged: any Render restart/redeploy loses in-memory nights; mitigations: no pushes after 21:55, pinger keeps the free instance awake, GC only drops nights idle > 6 h. W-03: local replays above; live after the key.
- **Next:** README; live replay; extra core scenarios.

### [18:52 BST] Sequencer fix: duplicate arriving while its original is being processed
- **Goal:** close an idempotency hole found in review.
- **Changes:** `app/sequencer.py`: the drain loop keeps an event in the buffer until its response is stored (was: popped before processing). Before, a duplicate that arrived while the original was still being processed (realistic for SESSION_START/RULES_UPDATE, whose compile awaits Gemini for 1-3 s) was not found in `store` or `buffer` and was queued again as a new event; it then never got its turn (request hangs to the 8 s timeout) and the gap timer could even move `next_seq` backwards. Now the duplicate finds the entry and waits on the same future. Added a guard so the gap timer never moves `next_seq` backwards. `tests/make_core_nights.py`: CORE-ORDER now sends a RULES_UPDATE twice in the same wave plus the next event (default HOLD with reason NONE -> `HOLD ["NONE"]`).
- **Decisions:** none new.
- **Spec refs:** PS §6 (duplicates answered exactly like the first), PS §6.2/§12 (8 s).
- **Tests:** local `REPLAY CORE-ORDER: checks 85/85, deliveries fully correct 22/22`, CORE-LEDGER 116/116, CORE-RUSH 190/190, P-03 40/40, `--dup` identical everywhere. Live (before this push): `REPLAY P-03: checks 33/40` (key missing), `REPLAY CORE-RUSH: checks 190/190, deliveries fully correct 32/32, max latency 1108ms`.
- **Deploy:** pushed; Render auto-deploys.
- **Problems / open questions:** live rules wait on the team lead's `GEMINI_API_KEY` in Render.
- **Watcher items:** W-03 (live replay pasted), W-06 (still waiting for the key).
- **Next:** README; isolation/verdict edge-case night.

### [18:58 BST] README + isolation / verdict edge-case night
- **Goal:** README complete for submission; cover isolation and the "no money effect" verdict cases.
- **Changes:** `README.md`: live URL, architecture diagram + design points (one process, lock-free concurrency, ordering, idempotency, ledger, rules, W-02), run/test/deploy instructions, **AI assistants used** (Claude Code / Claude Opus 5.5 for worker A + watcher; placeholders for B's and QA's assistants; Gemini `gemini-3.5-flash` + `gemini-3.5-flash-lite` at runtime). `tests/make_core_nights.py` + `tests/core_nights/isolation_verdict_edges.json`: two nights interleaved with the same account ids (`A-1`), capacity 0 in one night (every HOLD becomes `APPROVE ["HOLD_CAPACITY_EXCEEDED"]`, matched_rules kept), FRAUD verdict on a held INTERNAL transfer releases to the sender and never credits the receiver, verdicts on a future seq and on a non-money seq have no effect (the future one is not applied later either), second HOLD in the same hour under capacity 2.
- **Decisions:** a verdict whose ref_seq is not processed yet is simply ignored (PS §10.4 "is still in the future"); nothing is remembered for later.
- **Spec refs:** PS §6 (isolation), §10.1, §10.3, §10.4.
- **Tests:** `REPLAY CORE-ISO: checks 77/77, deliveries fully correct 14/14`, `duplicates identical: 14/14` (local, 127.0.0.1:8015).
- **Deploy:** pushed with this commit (no server code change).
- **Problems / open questions:** W-06 still waits for `GEMINI_API_KEY` on Render.
- **Watcher items:** W-03: local replays above; W-06 open (team lead).
- **Next:** core latency review; fallback parser if B has not started by 19:00.

### [19:02 BST] Gemini free-tier quota hit -> OpenAI primary; connection warm-up
- **Goal:** keep rule compilation working for 48 h of grading.
- **Changes:** `app/compiler.py`: new OpenAI provider (`_llm_openai`, chat completions, JSON mode, `reasoning_effort: none`, seed 7); primary model `gpt-5.4-mini`, hedge/fallback `gemini-3.5-flash-lite` (env `RULES_MODEL`, `RULES_FALLBACK_MODEL`); `httpx` keep-alive 240 s; `warmup()` opens the TLS connections. `app/main.py`: startup task re-warms the LLM connections every 3 min; startup log says which keys are present (W-06). `README.md` / `.env.example`: OpenAI added (AI assistants used, env vars).
- **Decisions:**
  - Local test run got `429 GenerateRequestsPerDayPerProjectPerModel-FreeTier = 20` from Gemini: the team lead's Gemini key is free tier (20 requests/day/model), which grading would exhaust in minutes. Team lead added an OpenAI key ($27 credit). Benchmarked on a 16-text paraphrase corpus (nested not/any/all, typed values "the number 1" / "the string", unknown concepts, empty lists, Bangla contains_any, enum plain words): `gpt-5.4-mini` 16/16 semantically exact (one equivalent extra `all` nesting), avg 1.5 s, max 2.0 s; `gpt-4.1-mini` 14/16, avg 3.4 s; `gemini-3.5-flash` 16/16 (before the quota ran out). Cost is ~a few tenths of a cent per rule text and every text is cached, so the credit covers far more than the grading run.
  - First compile after a deploy took 5.1 s on Render (cold TLS/DNS) vs 1.1-1.7 s warm (measured live with fresh texts: 3 rules 1.08-1.40 s, 8 rules 1.19-1.70 s), hence the warm-up loop.
  - B had not started by 19:00, so per `docs/TEAM.md` A keeps the rules files (compiler, prompt, evaluator, features, keywords) and writes the fallback parser.
- **Spec refs:** PS §5.1/§12 (8 s), RL §1.8 (compile counts toward the 8 s).
- **Tests:** local, all nights green with gpt-5.4-mini: `REPLAY P-03: checks 40/40`, `CORE-LEDGER 116/116`, `CORE-ORDER 85/85`, `CORE-RUSH 190/190`, `CORE-ISO 77/77`, duplicates identical everywhere. Live 18:52 (Gemini build): every night 100%.
- **Deploy:** pushed; live compile needs `OPENAI_API_KEY` in Render (otherwise falls to the Gemini free quota, then never-match).
- **Problems / open questions:** fallback parser still missing; Gemini quota resets in ~19 h.
- **Watcher items:** W-06: keys are now in the team lead's hands (OpenAI on Render); fallback parser is next (A, since B is absent). W-03: replays above.
- **Next:** fallback parser.

### [19:12 BST] Hand-written fallback parser (W-06)
- **Goal:** rules must still compile when both LLMs fail (outage, quota, timeout); W-06 / TEAM.md priority 1.
- **Changes:**
  - `app/fallback_parser.py` (new): deterministic English -> condition tree for the desk's conventions (RL §1.7). Steps: mask quoted values (kept exactly, Bangla included), drop the "(transfers, MFS cash-outs, card payments or bill payments)" parenthetical, read the outcome with `compiler.extract_outcome()` and cut the outcome phrases out; protect phrases whose "or"/"," are not connectors ("X or more", "X or less", "missing or null", ", counting this one,"); tokenize into connectors (`it is not the case that`, `both`, `either`, `and`, `or`, `,`/`;`, `all of these:` / `three things come together:`, `any one of these:`, `and on top of both of those`) and leaf phrases; recursive descent (`both A and B` -> all, `either A or B` -> any, `not` binds to the next item, intro lists take the rest, top level all/any by its connectors, a bare and/or mix is rejected). Each leaf -> (fact, op, value): comparator by the fixed convention words (gte/lte/gt/lt/neq/in/not_in/contains_any/is_missing/eq; "the number N" / "the string ..." typed values; plain-word enums like "elderly", "sent by RTGS", "aged 60 or more" = "60+"), fact by keyword cues + window minutes + "counting this one" (e.g. failed logins + 45 min -> `f.failed_logins_45m`; outgoing payments count 10 min -> `f.out_count_10m`; different sending accounts to the same payee 15 min -> `f.senders_15m`). Windows the table does not define and unrecognised concepts become `unknown.*` (always missing, RL §1.6 item 5).
  - `app/compiler.py`: parser result is validated with `check_cond`, logged as `compiled by the fallback parser`; `RULES_LLM=off` env switch skips the LLMs (for testing the parser alone).
  - `tests/rules_corpus.json` (19 texts with expected trees: my 16 paraphrases + the 3 Night 0 texts) and `tests/test_rules_corpus.py` (`--llm` for the full path).
- **Decisions:** order is LLM (OpenAI) -> LLM (Gemini) -> parser, because the LLMs are more general (16/16 on the corpus) and the parser is strict; the parser only has to be right on the standard phrasings. A rule the parser cannot read fully still never matches (never worse than before).
- **Spec refs:** RL §1.3, §1.4, §1.6 item 5, §1.7, §1.8.
- **Tests:** `python -X utf8 tests/test_rules_corpus.py` -> `corpus: 17/19 fallback` (the 2 misses use non-convention wording: "hour 0 or later", and a list mixing a feature with an empty-list leaf). Server with `RULES_LLM=off` (parser only): `REPLAY P-03: checks 40/40`, `CORE-ISO 77/77`, `CORE-LEDGER 116/116`, `CORE-ORDER 85/85`, `CORE-RUSH 190/190`. Same nights with the LLM path: all 100%.
- **Deploy:** pushed (auto-deploy).
- **Problems / open questions:** live still needs `OPENAI_API_KEY` on Render; until then live compiles go Gemini free quota (exhausted today) -> parser.
- **Watcher items:** W-06: fallback parser in place (parser-only run passes Night 0 40/40).
- **Next:** live replay; wider corpus.

### [19:14 BST] OpenAI key live, offline-compile test, LLM budget (W-07, W-08, W-09)
- **Goal:** close the watcher items from 1769bc0 and confirm the live service compiles with OpenAI.
- **Changes:** `app/compiler.py`: docstring now names `app/fallback_parser.py` (the import was already fixed in c21061e). `tests/test_rules_corpus.py`: offline mode also runs the real compile path `compiler._compile_text` with `RULES_LLM=off` and fails unless every text the parser handles comes back with `source: "hand"` and the same tree.
- **Decisions:** LLM budget (W-08), measured with one real call: a compile is 3337 input tokens (3200 of them served from OpenAI's prompt cache, because the 3.1k-token system prompt is identical every time) + ~100 output tokens, no reasoning tokens. Even at a pessimistic $1/M input and $5/M output that is < $0.004 per compile. Every distinct rule text is compiled once per process (cache by exact text), so 50 hidden nights x 10 distinct texts = 500 compiles = about $2 of the $27 credit. The keep-warm loop only calls the free `GET /v1/models/<model>` endpoint (no tokens, no Gemini generate quota). Gemini flash-lite stays only as a hedge (fires after 2.5 s or on an OpenAI error); no other free-tier Gemini model is used. No more fresh-text latency tests on the live URL. W-09: build filters are a dashboard setting on a non-blueprint service, so it is a request to the team lead (status block); redeploys before 21:58 are harmless (Render switches instances with zero downtime; state only matters from 22:00).
- **Spec refs:** AGENTS.md §4 (LLM: cache, timeout, fallback); RL §1.8.
- **Tests:** `python -X utf8 tests/test_rules_corpus.py` -> `corpus: 17/19 fallback`, `compile with RULES_LLM=off goes through the fallback parser: OK`. Live replay (c21061e/7436a68, OpenAI key present per Render log 19:04 `OPENAI_API_KEY present`): `REPLAY P-03: checks 40/40, deliveries fully correct 7/7, max latency 2428ms`; `REPLAY CORE-ISO: checks 77/77 ... 2530ms`; `REPLAY CORE-LEDGER: checks 116/116 ... 1130ms`; `REPLAY CORE-ORDER: checks 85/85 ... 1849ms`; `REPLAY CORE-RUSH: checks 190/190 ... 1071ms`; duplicates identical 7/7, 14/14, 19/19, 22/22, 32/32.
- **Deploy:** this commit auto-deploys (no runtime change except a docstring).
- **Problems / open questions:** fallback parser 17/19 -> W-10 next.
- **Watcher items:** W-07 (already verified by watcher; docstring fixed + offline-compile test added as asked), W-08 addressed (numbers above), W-09 answered (request to team lead in status block).
- **Next:** W-10: widen the parser corpus to every keyword row and operator phrasing; target 100% with `RULES_LLM=off`.

### [19:25 BST] Fallback parser to 276/276, no wrong trees, LLM keyword guard (W-10, W-11, W-12)
- **Goal:** make the hand-written parser a real 48-hour safety net (W-10: 100% with `RULES_LLM=off`), remove every wrong tree (W-11: a wrong tree is worse than None because under `not` it turns into always-true), and measure the primary LLM path (W-12).
- **Changes:**
  - `tests/make_rules_corpus_wide.py` (new) builds `tests/rules_corpus_wide.json` (171 texts, expected trees written by hand from RL §2): >= 2 paraphrases for every `f.*` keyword and window, every built-in, every event field, every operator phrasing of RL §1.7 (gte/lte/gt/lt words, neq, not, is one of / is none of (also one element), contains any ignoring case, is missing or null, `is null` = eq null, empty lists and empty groups, "the number 1" / "the string \"7000\""), outcome first / last / in a second sentence, both/either/all of these/any one of these/N things. `tests/rules_corpus.json`: rewrote my 2 non-standard texts ("hour 0 or later", "one of an empty list ... contains") into §1.7 wording.
  - `tests/test_rules_corpus.py` (B now owns tests; merged by hand with B's 19:15 version, nothing of B's dropped): B's loader of every `rules_corpus*.json` + per-file score, plus my offline-compile check, a comparison that treats `all[all[..]]`, `any[any[..]]` and one-element groups as equal, and an invented-keyword guard check.
  - `app/fallback_parser.py`:
    - the outcome stripper now only removes a LEADING if/when; before, it cut everything up to the first "when" anywhere, which broke "the hour on a clock in Dhaka when it happened ...";
    - phrases whose `or`/`and`/`,` are not connectors are glued before splitting: kind lists ("transfers or MFS cash-outs", "logged in or made transfers"), "city or district", ", in the 90 minutes before", ", counting / not counting this one,", ", is 3 or more" (a comma right before "is" never starts a new condition); the four outgoing kinds said without parentheses become "outgoing payments";
    - fixed thresholds inside a feature's definition (f.dev_big_60m ">= 10000", f.small_card_10m "<= 100") are masked ONLY inside a windowed leaf about a device / a card after "of/worth/for", so "the amount is at least 10000 Taka" stays a real comparison (my first version masked it everywhere: caught by the corpus);
    - "not counting this one" / "excluding this one" no longer triggers the include-current cue (out_sum_30m vs _inc, payers_60m vs senders_to_cp_60m);
    - new cues for every event field (agent, card, device, customer id, own account, home city with a text value -> `event.customer.home_geo`, first-paid date, salary payer, remittance country, login worked, this device change old/new device, this password reset method, beneficiary.*, verdict / ref_seq); "SIM card replaced"; "bills"; "most recent"; "adding up to";
    - eq also reads "was", "was done by (the method)", "sells", "came from"; in/not_in read "one of:" and "sells one of"; enum values in lists must match exactly (a whole clause like "the card was used online" is never a list value);
    - elliptical second comparison ("is 0 or more and less than 5") reuses the previous leaf's fact, only right after "and";
    - W-11: a subject that names a table concept (transfer, card, device, payee, memo, amount, hour, ...) but matches no keyword now makes the whole parse fail (None -> next layer) instead of becoming `unknown.*`; `unknown.*` is only for subjects with no table words (an intentionally undefined concept).
  - `app/compiler.py`: invented-keyword guard. If the LLM's tree uses a fact name that is neither a keyword of the table nor `unknown.*` (it produced `f.senders_to_cp_15m` once), the hand parser's tree is used when it parses the whole text cleanly (source `hand:repair`), else the made-up names are renamed to `unknown.<name>` (same meaning: always missing, never echoed in `facts`).
  - `app/prompt.py`: explicit lines for what the LLM got wrong on the wide corpus: the four "different sending accounts to the same payee" features by window and include-current; "this device change" / "this password reset" = event.* vs the latest earlier one = f.*; "saved payee"/"beneficiary" = event.beneficiary.*; "is null" = eq null; never build new keyword names; "elderly" is always the segment (after the prompt edit the model once read it as age band 60+, so it is pinned).
- **Decisions:** keep the LLM primary: it generalises to unseen wording, while the parser is exact on the desk conventions but brittle outside them. The parser never guesses: anything not fully understood returns None, then the rule gets a never-matching condition (RL §1.8: never 422).
- **Spec refs:** RL §1.7 (all conventions), RL §2 (keyword table), RL §1.6 item 5 (undefined names are missing), RL §1.8.
- **Tests:** `python -X utf8 tests/test_rules_corpus.py` -> `rules_corpus.json: 19/19`, `rules_corpus_b.json: 86/86`, `rules_corpus_wide.json: 171/171`, `corpus: 276/276 fallback`, `compile with RULES_LLM=off goes through the fallback parser: OK`, `invented-keyword guard: OK`. LLM path on all 276 (OpenAI only, Gemini disabled, 8 at a time, about $0.60): `275/276`, the miss is equivalent (see status). `python -X utf8 tests/test_rules_features.py` -> `features: 26/26`. Local replay, server with `RULES_LLM=off` and server with LLM: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys; live replay goes in the next entry.
- **Problems / open questions:** none.
- **Watcher items:** W-10 addressed (276/276 with LLMs off, >= 2 paraphrases per row, every operator, outcome-first); W-11 addressed (a)-(e) all fixed + the cue-word rule; W-12 addressed (275/276 on the primary path, prompt fixed for every real miss).
- **Next:** live replay on this deploy; then more paraphrase variety from B/QA if they add texts.

### [19:27 BST] Live replay of 22b8536 + README rules section
- **Goal:** verify the parser/guard build on the live URL and bring the README in line with the code.
- **Changes:** `README.md`: rules box lists `app/fallback_parser.py`; "Rules" design point describes the three layers (LLM with strict validation + invented-keyword guard -> hand parser that never guesses -> never-matching condition, never 422) and the text cache; Test section adds the corpus test, B's feature tests and the `RULES_LLM=off` run; AI-assistants section: worker A's agent also wrote the rules module and the wide corpus, worker B's assistant wrote corpus B and the feature tests (ownership changed at 19:00, TEAM.md).
- **Decisions:** none new.
- **Spec refs:** RL §1.8.
- **Tests:** live (Render deploy `dep-dcdag7c9v7es73edcre0`, commit 22b8536, live 19:25): `REPLAY P-03: checks 40/40, deliveries fully correct 7/7, max latency 2507ms`; `REPLAY CORE-ISO: checks 77/77 ... 1324ms`; `REPLAY CORE-LEDGER: checks 116/116 ... 1777ms`; `REPLAY CORE-ORDER: checks 85/85 ... 1590ms`; `REPLAY CORE-RUSH: checks 190/190 ... 1115ms`; duplicates identical 7/7, 14/14, 19/19, 22/22, 32/32.
- **Deploy:** 22b8536 live; this docs commit redeploys the same code.
- **Problems / open questions:** none.
- **Watcher items:** W-10, W-11, W-12 (see 19:25 entry) now also verified live by this replay.
- **Next:** watcher review; feature freeze 21:30.

### [19:33 BST] Compile policy: Gemini only when the parser can't read the text; hard LLM deadline; tasks for B
- **Goal:** stop an unmeasured, quota-limited model (Gemini flash-lite free tier) from deciding rules when we have a measured answer, and make sure a hanging LLM can never push a compile past the 8 s limit.
- **Changes:** `app/compiler.py`:
  - `_compile_text` now runs the hand parser FIRST (microseconds). If it understood the text: OpenAI runs alone, capped at `PRIMARY_ALONE_S` = 4.5 s, and on error/timeout the parser's tree is used; no Gemini call. If the parser cannot read the text: as before, OpenAI first, Gemini flash-lite raced in after 2.5 s or on an OpenAI error, first valid wins. The final fallback reuses the parser result instead of parsing twice.
  - `_llm_hedged` has a hard deadline of its own: before, it relied on httpx timeouts, but those apply per read/connect, not to the whole request, so a trickling response could run past the budget.
  - New file `logs/tasks-for-worker-b.md` (A's file): B's next tasks, at the user's request ("if you find anything to do by worker B, push it to an md file").
- **Decisions:** OpenAI stays primary (it handles wording the parser was not tuned for); on the corpora the parser is 276/276 and OpenAI 275/276 (1 equivalent), while Gemini flash-lite was never measured and has 20 requests/day. So the parser outranks Gemini, but not OpenAI.
- **Spec refs:** PS (8 s limit per request); RL §1.8.
- **Tests:** offline policy test with fake models (no network): parser tree + OpenAI ok -> `llm:gpt-5.4-mini` 0.0 s; parser tree + OpenAI hangs -> `hand` at 4.5 s, no Gemini call; parser tree + OpenAI error -> `hand` 0.0 s; parser can't read + OpenAI hangs -> Gemini at 2.5 s; parser can't read + OpenAI error -> Gemini 0.0 s; parser can't read + both hang -> None at 6.0 s (rule gets the never-matching condition). `tests/test_rules_corpus.py` -> `corpus: 276/276`, offline compile OK, guard OK. Local replay on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys; live replay in the next entry.
- **Problems / open questions:** none.
- **Watcher items:** W-08 (fewer Gemini calls: only for texts the parser can't read).
- **Next:** live replay; then handle B's reports.

### [19:40 BST] W-15 window/include-current guard, W-16, two nested parses, compile-policy test
- **Goal:** W-15 (BLOCKER): the LLM "snaps" a window the table does not define to the nearest real keyword (B: "card payments in the 20 minutes before" -> `f.card_30m` 4/4 runs; "15 minutes, counting this transfer" -> `f.senders_to_cp_60m`). RL §1.6 item 5: an undefined window is a missing fact. W-16: parser "had not been active for 400 days".
- **Changes:**
  - `app/compiler.py` `_window_mismatch(text, tree)`: for every `f.*` leaf whose keyword has a window W (from `keywords.FEATURES`), the text must contain "W minutes", and the include-current wording must match the keyword's `inc` flag. The wording is read after "W minutes" up to the next window / ";" / sentence end; if that part says nothing, it looks back only to the start of the same clause (after the last ";", ":", " and ", " or ", "either", "both"), so another clause's "counting this one" cannot leak in. "not counting / excluding / other than this one" = does not count. A failing LLM tree -> the hand parser's tree if it passes the same guard (`hand:repair`), else the failing leaves become `unknown.*` (missing). The parser's own output goes through the same guard.
  - `app/prompt.py`: B's 19:30 lines: "is equal to null" -> eq null; "something other than" -> neq (never not_in); never use the nearest window; include-current must match.
  - `app/fallback_parser.py`: "had not been active / active for / was active" -> `event.customer.last_active_days`; cue words that forbid a silent `unknown.*` now also include days/active/opened/tonight (W-11 rule, W-16); "two things are both true:" group intro; "the payee is new to the customer".
  - `tests/test_core_compile_guard.py` (new, A): (1) the guard flags none of the 303 hand-written expected trees in all corpora (no false positives) and catches all 4 snapping cases, with the parser giving the right keyword each time; (2) the compile policy with fake models (no network): which layer answers when OpenAI is fine / hangs / is down and the parser did / did not understand the text, all within the 6 s budget; (3) a snapped LLM tree is replaced by the parser's `unknown.*`.
  - `logs/tasks-for-worker-b.md`: B-1 renamed to the watcher's W-13 holdout file `tests/rules_corpus_holdout.json`; status of B's reported bugs.
- **Decisions:** keep LLM-first (B's hard set, effectively held out for the parser: parser 25/28 before today's fixes, LLM 27/28) with the deterministic guards after it; the guard only ever replaces an LLM leaf with the parser's tree or with "missing", never invents a keyword.
- **Spec refs:** RL §1.6 items 4-5, RL §2 (windows and "the current event also counts"), RL §1.7.
- **Tests:** `tests/test_rules_corpus.py` -> `rules_corpus.json: 19/19`, `rules_corpus_b.json: 86/86`, `rules_corpus_hard.json: 28/28`, `rules_corpus_wide.json: 171/171`, `corpus: 304/304 fallback`, offline compile OK, invented-keyword guard OK. `tests/test_core_compile_guard.py` -> 12/12 `compile guard/policy: OK`. `tests/test_rules_features.py` -> `features: 26/26`. Full LLM compile path on all 304 texts (OpenAI + guards, Gemini disabled, 8 at a time, about $0.60): `304/304` (2 repaired by the guard, 1 answered by the parser after OpenAI took > 4.5 s). Local replay on both servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys; live replay in the next entry.
- **Problems / open questions:** none.
- **Watcher items:** W-15 addressed (guard + test); W-16 addressed; W-13: holdout corpus requested from B (`logs/tasks-for-worker-b.md` B-1), compile order stays LLM -> guard -> parser until its result.
- **Next:** live replay; holdout results from B.

### [19:46 BST] W-17, W-18, BUG-G1: strict field phrases, nearest-window include check, outcome reader
- **Goal:** W-17 (BLOCKER): the parser mapped undefined concepts that share one table word onto real fields ("the merchant's rating" -> `event.merchant.id`, "device trust level" -> `event.device_id`, "4 distinct accounts ... payee" -> `event.counterparty.account_id`). W-18 / B's BUG-G1 (BLOCKER): my W-15 guard rejected correct trees when "counting this one" stood before the window or a " or " sat in between. Plus B's blind corpora C (46) and holdout (47).
- **Changes:**
  - `app/fallback_parser.py`: generic field fallbacks (agent, customer id, own account, card, device, merchant, payee account) go through `_tight()`: the subject must be just that noun plus filler words ("the card used", "the merchant"), otherwise the whole rule fails (None) instead of reading a real field; a windowed subject ("in the N minutes before") that matched no feature fails instead of falling through to event fields; a payee phrase that is not bank/name/account fails; "distinct" = "different"; "cash out" / "cash withdrawals" = cash-outs; "this one included", "with this one included", "this transfer included" are include-current; "If, in the 60 minutes before this one, ..." (leading window, comma after "If"); ", totals ..." continues its subject; "a Dhaka clock showed hour 3" -> eq; "opened the account N days ago"; entry mode is checked before the card id; `parse_rule` itself now applies the W-15 guard, so the parser and the compile path always agree.
  - `app/compiler.py`:
    - `_window_mismatch` rewritten: every counting / not-counting phrase is assigned to its NEAREST "N minutes" mention (ties go to the window before it) and each window is judged by its own phrases only. Before, a look-back cut at " or "/" and " broke on "3 or more" and on the outgoing-kinds parenthesis. Parentheses are dropped first.
    - Silence about the current event fails only for the two keywords with a non-counting twin (`f.out_sum_30m_inc`, `f.senders_to_cp_60m`); an include-only keyword (agents_90m, card_max_120m, cp_senders_30m, senders_15m) is the only one that fits and matches (agreed with the watcher on B's cases).
    - `extract_outcome` prefers the desk's outcome form "approve it / hold it / decline it" (RL §1.7), so "when three things hold:" no longer makes the decision ambiguous.
  - `logs/tasks-for-worker-b.md`: status of B's bugs, next tasks B-5..B-7.
- **Decisions:** for an undefined concept the parser now returns None for the whole rule (W-17). With a single leaf that equals `unknown.*` (never matches); with the LLM up, the LLM produces `unknown.*` itself.
- **Spec refs:** RL §1.6 item 5, RL §1.7 (outcome words, "enough detail that exactly one keyword fits"), RL §2.
- **Tests:** `tests/test_core_compile_guard.py` -> `compile guard/policy: OK` (guard flags 0 of 402 expected trees, snapping cases caught, policy cases ok). `tests/test_rules_corpus.py` -> `rules_corpus.json 19/19`, `b 86/86`, `c 44/46`, `hard 34/34`, `holdout 46/47`, `wide 171/171`, `corpus: 400/403 fallback`, `compile path with RULES_LLM=off: 400/403`, never worse than the parser OK, guard OK (the 3 misses: "payee's risk score", "merchant's rating", "device trust level" -> None, want unknown.*; same behaviour for a one-leaf rule). B's tests: `features: 30/30`, `engine facts night: 65/65`. LLM path with guards (OpenAI only): hard `34/34`, C + holdout `93/93`. Local replay on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all. OpenAI spend by A today: about $1.60 (pessimistic), no more corpus runs planned.
- **Deploy:** this push auto-deploys; live replay next.
- **Problems / open questions:** none.
- **Watcher items:** W-17 addressed; W-18 addressed (nearest-window assignment + parenthesis drop, and `tests/test_core_compile_guard.py` is now in my pre-push routine together with the corpus test and both replays); W-15 completed (include-only policy); W-16 verified by B's holdout; W-13 answered: on B's blind holdout the parser alone is 46/47 after fixes (40/47 before them), the LLM path with guards 47/47, so the order stays LLM -> guards -> parser.
- **Next:** live replay; B-5..B-7 results; feature freeze 21:30.

### [19:50 BST] Built-in self-ping against Render Free spin-down
- **Goal:** the external uptime monitor is not confirmed yet. Render Free spins a service down after 15 minutes without inbound traffic; a cold start (~30 s+) on the graders' first request would miss the 8 s limit and lose nothing else only because state is empty then.
- **Changes:** `app/main.py`: `_self_ping()` GETs our own public `RENDER_EXTERNAL_URL/health` (env var set by Render itself; locally it is unset and nothing happens). It runs in the existing 3-minute `_keep_warm` loop, after the LLM connection warm-up. The request goes out to the internet and back in through Render's proxy, so it counts as inbound traffic.
- **Decisions:** keep it in addition to the external monitor, not instead of it: if the instance is ever restarted or stopped by Render, only an outside pinger wakes it up again.
- **Spec refs:** AGENTS.md hard rule 2 (stay up 22:00 10 Dec - 22:00 12 Dec); PS (8 s per request).
- **Tests:** one-off `_self_ping()` with `RENDER_EXTERNAL_URL=https://night-watch-sh54.onrender.com` from this machine -> `GET https://night-watch-sh54.onrender.com/health "HTTP/1.1 200 OK"`. Local replay (LLM on) after the change: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`.
- **Deploy:** this push auto-deploys; it also carries 5dba87d. Live replay in the next entry.
- **Problems / open questions:** team lead: please still confirm the external monitor (status block).
- **Watcher items:** none.
- **Next:** live replay on this deploy.

### [19:55 BST] BUG-H1, a 5dba87d regression found by a differential check, README R-1..R-4
- **Goal:** B's BUG-H1 (W-17's "None for the whole rule" loses branches: "it is not the case that the merchant's rating is less than 2" must be always TRUE, "either the payee's risk score is 80 or more or the amount is 100000 Taka or more" must keep the amount branch) and B's README read-through R-1..R-5.
- **Changes:**
  - `app/fallback_parser.py` `_tight()`: when the subject is an owner noun (merchant, payee, device, card, agent, customer) followed DIRECTLY by at most 3 attribute words with no keyword-table cue word ("merchant's rating", "device trust level", "payee's risk score"), the leaf is `unknown.<owner>_<attribute>` (always missing, RL §1.6 item 5), so `not` and `any` work. Anything else that is not just the noun still fails the whole rule (W-17). Comparator words ("or more", "less than", "something other than", "does not equal") and an event-kind suffix ("for this login attempt", "in this card payment", "for this cash-out") are filler.
  - Payee subjects that are not bank/name/account go through the same rule (was: always fail).
  - "the customer is not equal to / is something other than X" -> `event.customer.id neq` (was `unknown.*` in every version).
  - `README.md`: "Rules" rewritten for the real compile order (parser first; OpenAI alone 4.5 s when the parser read the text, Gemini raced in only when it did not), the guards, and "cached within the process" (R-1, R-2, R-3); "stored (including 422s)" dropped (R-3); combination says duplicates removed and NONE dropped (R-4); hosting says the external monitor is set by the team lead plus the self-ping.
  - `logs/tasks-for-worker-b.md`: B-8 (second blind set on today's changes).
- **Decisions:** a differential check (`scratchpad diff_fields.py`: 56 field subjects x 5 operators = 280 rules, current parser vs 20db495) found that 5dba87d had broken "the card used is something other than "C-1"" (None) and "the device used for this login" (None); and that my first BUG-H1 version turned "the device used during this login attempt" into `unknown.device_attempt`. Hence the "attribute right after the owner noun" condition. After the fix the only differences from 20db495 are the two customer-neq improvements. R-5 (the 19:40 entry's "no false positives" covered only the 4 corpora of that moment): correct, the 19:46 entry's 402-tree check is the one to quote.
- **Spec refs:** RL §1.4 (not over a missing leaf is true), §1.6 item 5, §1.7 (neq phrases are only "is not equal to" / "is something other than").
- **Tests:** `tests/test_rules_corpus.py` -> `b 86/86`, `c 46/46`, `hard 36/36`, `holdout 47/47`, `wide 171/171`, `rules_corpus.json 19/19`, `corpus: 405/405 fallback`, `compile path with RULES_LLM=off: 405/405`, never worse OK, guard OK. `tests/test_core_compile_guard.py` -> OK. `tests/test_rules_features.py` -> `30/30`. `tests/test_rules_engine.py` -> `65/65`, B-6 checks OK. Local replay (19:48) on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys; live replay in the next entry.
- **Problems / open questions:** none.
- **Watcher items:** W-17 edge case (BUG-H1) addressed; W-13: B's next blind set (B-8) keeps the overfitting check going.
- **Next:** live replay of this deploy; B-8 results; feature freeze 21:30.

### [19:58 BST] W-21 / BUG-I1..I3: one shared include-current wording table, clause-scoped guard that flags only clear contradictions
- **Goal:** W-21 (BLOCKER): the W-15 guard still rejected correct trees in B's corpus D ("…, and, counting this payment, the sum … in the 30 minutes" was assigned to the previous clause's 10-minute window; "(counting this payment)" was dropped with all parentheses). BUG-I2/I3: the parser did not know "without this payment", "as well as this one", "this one counting too", "and this transfer also counts", "except this one", "but not this transfer".
- **Changes:**
  - New `app/phrases.py`: `INC_RE`, `NEG_RE` (the wording that says the current event counts / does not count), `PHRASE_RE` (the whole phrase, for gluing) and `said(text)` -> True / False / None. Both the parser and the guard import it, so they cannot disagree (B's suggestion).
  - `app/compiler.py` guard: `_clean()` blanks quoted values and ONLY the desk's outgoing-kinds list "(transfers, MFS cash-outs, card payments or bill payments)"; other parentheses keep their text. `_phrases_by_window()` cuts the text into clauses (`;`, `:`, sentence end, ", and", ", or", "and,", bare and/or except in "3 or more", "missing or null"); each phrase belongs to the nearest window IN ITS CLAUSE; a phrase in a clause without a window belongs to the sentence's only window, else it is ignored; a window with both kinds of phrase is unclear. `_window_mismatch()`: the window check stays strict (the keyword's "W minutes" must be in the text); the include check flags a leaf only if EVERY mention of its window has a clear contradicting phrase. Silence trusts the tree, also for the two keywords with a non-counting twin (W-21: a false reject turns a correct rule into never-match; the LLM reads synonyms better than our regexes). Removed `_inc_said`, `_HAS_EXCL_TWIN`, `_inc_ok`.
  - `app/fallback_parser.py`: `_fact` uses `said()`; `_protect` glues every `PHRASE_RE` form and drops a leading ", and" ("…, and this transfer also counts" stays in its leaf).
  - `tests/test_core_compile_guard.py`: the silence-on-twin case moved from "caught" to "trusted (W-21)"; added M3 (phrase between two windows), P6 (phrase in parentheses) as trusted and a two-window contradiction as caught.
- **Decisions:** W-21's principle accepted: the snap the include check prevents is rare (the prompt pins include-current), while a false reject silently kills a correct rule for the whole night. The window check (the common snap) stays strict.
- **Spec refs:** RL §1.6 items 1, 4, 5; RL §1.7; RL §2 (inc flags).
- **Tests:** `tests/test_rules_corpus.py` -> `rules_corpus.json 19/19`, `b 86/86`, `c 46/46`, `d 33/33`, `e 20/20`, `hard 36/36`, `holdout 47/47`, `wide 171/171`, `corpus: 458/458 fallback`, `compile path with RULES_LLM=off: 458/458`, never worse OK, guard OK. `tests/test_core_compile_guard.py` -> `compile guard/policy: OK` (guard flags 0 of 457 expected trees). B's `features: 30/30`, `engine facts night: 65/65`, B-6 OK. LLM path with guards on hard + D + E: `89/89` (6 hand:repair: the LLM got an include/exclude wrong, the guard caught it, the parser's tree was used). Local replay (19:53) on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys; live replay once the deploys settle (watcher's a001089 note: a deploy swap wipes an open night, so never replay across a deploy; after 21:58 there are none).
- **Problems / open questions:** none.
- **Watcher items:** W-21 addressed; W-19, W-20 verified by the watcher.
- **Next:** live replay; B's next blind set (B-8); feature freeze 21:30.

### [20:00 BST] README guard paragraph matches W-21
- **Goal:** W-20 (README must match the code): the "Rules" step 3 written at 19:55 still described the pre-W-21 silence policy.
- **Changes:** `README.md` "Rules" step 3: window check strict; include-current wording flags only a clear contradiction, phrase -> nearest window in its own clause, silence trusts the tree; shared wording table `app/phrases.py`.
- **Decisions:** none new.
- **Spec refs:** RL §1.6 item 5, RL §2.
- **Tests:** docs only; no code changed since 886dbb0 (its tests in the 19:58 entry).
- **Deploy:** auto-deploy (same code as 886dbb0).
- **Problems / open questions:** none.
- **Watcher items:** W-20 kept accurate.
- **Next:** live replay once deploys settle.

### [19:57 BST] Live replay of the W-21 deploy; timestamp correction
- **Goal:** verify 886dbb0 (W-21 guard, shared wording table) on the live URL.
- **Changes:** `log.md` only (status block: phase line rewritten for the current compile order, live replay result).
- **Decisions:** waited until Render had finished swapping instances (886dbb0 live 19:54:49, then a630f8f, B's log commit with the same code, live 19:55:32) before replaying, because a swap wipes an open night (watcher a001089).
- **Spec refs:** PS §5 (8 s per request).
- **Tests:** live, `tools/replay_night.py --base https://night-watch-sh54.onrender.com problem/Night_Watch_Night_0.json tests/core_nights/*.json --dup` -> `REPLAY P-03: checks 40/40 ... max latency 1415ms`, `CORE-ISO 77/77 (1548ms)`, `CORE-LEDGER 116/116 (1082ms)`, `CORE-ORDER 85/85 (1605ms)`, `CORE-RUSH 190/190 (1179ms)`, duplicates identical 7/7, 14/14, 19/19, 22/22, 32/32. `/health` -> `{"status":"ok"}`.
- **Deploy:** a630f8f live (code = 886dbb0).
- **Problems / open questions:** **timestamp correction:** the headings of my entries "19:46", "19:50", "19:55", "19:58" and "20:00" were ahead of the clock; the real commit times (BST) are 19:40 (5dba87d), 19:42 (1549b3f), 19:49 (101d9ac), 19:53 (886dbb0), 19:54 (d855081). Content unchanged. From now on headings use `date`.
- **Watcher items:** W-21 live-verified by this replay (B verified it offline in a630f8f).
- **Next:** process B-8 / watcher items on the 20-40 min loop; feature freeze 21:30.

### [19:58 BST] Robustness checks (watcher 19:57): parallel cold nights, LLMs unreachable, memory
- **Goal:** the watcher's robustness list before the freeze: load with cold compiles, behaviour with both LLM APIs unreachable, memory over 48 h.
- **Changes:** none to code; `log.md` only. Committed locally and pushed with the final status, to avoid another redeploy that wipes live nights (watcher a001089).
- **Decisions:**
  - **Memory:** nights idle for 6 h are dropped (`_gc` in `app/main.py`, run every 500 requests). That is far longer than any night, so a running night is never dropped. The compile cache holds only rule texts and trees (small). No change needed.
  - **LLMs down at startup:** `compiler.warmup()` catches every error and uses 10 s timeouts, and it runs as a background task, so startup and `/health` never wait on it.
  - **LLMs down during a night:** OpenAI is capped at 4.5 s when the parser has a tree, and the whole compile is capped at 6 s. A circuit breaker would cut the 4.4 s but adds risk this close to the freeze; the margin to 8 s is enough.
- **Spec refs:** PS §5 (8 s per request), AGENTS.md hard rule 2.
- **Tests:**
  - Cold cache (fresh server, LLM on), Night 0 + 4 core nights replayed IN PARALLEL with `--dup`: `P-03 40/40 (1706ms)`, `CORE-ISO 77/77 (1159ms)`, `CORE-LEDGER 116/116 (1319ms)`, `CORE-ORDER 85/85 (1505ms)`, `CORE-RUSH 190/190 (880ms)`.
  - LLM APIs blackholed (server started with `HTTPS_PROXY=http://10.255.255.1:9`, so every OpenAI / Gemini connection hangs): `P-03 40/40 (4359ms)`, `CORE-ISO 77/77 (4343ms)`, `CORE-LEDGER 116/116 (4347ms)`, `CORE-ORDER 85/85 (4323ms)`, `CORE-RUSH 190/190 (880ms)`, duplicates identical on all; log shows one "LLM warmup failed" warning and no traceback.
- **Deploy:** not deployed (goes out with the final push).
- **Problems / open questions:** none. Known limit (W-05): a Render restart loses open nights; mitigated by no pushes after 21:58 and the pingers.
- **Watcher items:** watcher 19:57 items 1-3 answered.
- **Next:** final live replay and FINAL status by 21:50.

### [20:02 BST] W-22: parser type/unit sanity check, BUG-J1..J4; LLM score on blind F + G
- **Goal:** W-22 / B's blind round F: the parser gave 3 wrong trees (J1 `f.out_cnt_60m gt 120000` for "paid out more than 120000 Taka"; J2 `f.mins_since_reset eq "CALL_CENTER"`; J3 `unknown.the_customer_had_less_than_taka lt 2000`) and 7 None. Plus the primary-path score on F.
- **Changes:** `app/fallback_parser.py`:
  - `_sane(leaf, clause)` on every parsed leaf (wrong tree -> give up, the rule goes to the LLM / never-match): a text or boolean value on a numeric keyword (count / sum / max / distinct / mins_since); "Taka" in a clause compiled to a count / distinct / mins_since keyword, except the two counts whose definition has a Taka threshold (`f.dev_big_60m`, `f.small_card_10m`); an `unknown.*` name that contains a greater/less comparison word (the comparison was read as part of the subject).
  - Cues: a Taka amount of outgoing payments is a sum (J1); "the way ... was reset" is the method (J2); "available to spend" is the balance (J3); "unsuccessful login", "the device was changed N minutes ago", "started paying this payee" (J4).
- **Decisions:** the first version of the Taka check also hit `f.dev_big_60m` / `f.small_card_10m` (11 corpus regressions) and the comparison-word check also hit the eq verb "equals" kept in an unknown slug; both narrowed. Left as None (safe, the LLM reads them): "moved the account to the device", "customers who logged in or sent transfers from this device", "had the memo", unquoted "46-59".
- **Spec refs:** RL §1.4 (a wrong leaf under `not`), RL §1.5 (types), RL §2.
- **Tests:** LLM path with guards (OpenAI, about $0.12): blind F + G `llm-only corpus: 61/61`. Offline `tests/test_rules_corpus.py`: `b 86/86`, `c 46/46`, `d 33/33`, `e 20/20`, `f 38/42`, `g 19/19`, `hard 36/36`, `holdout 47/47`, `wide 171/171`, `corpus: 515/519 fallback`, compile path `515/519`, never worse OK, guard OK. `tests/test_core_compile_guard.py` OK; features `30/30`; engine `65/65`, B-6 OK; field-phrase differential vs 20db495 unchanged (2 improvements only). Local replay (20:01) on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys (also carries the 19:58 robustness entry).
- **Problems / open questions:** none.
- **Watcher items:** W-22 addressed.
- **Next:** live replay after the deploy settles; FINAL by 21:50.

### [20:16 BST] Live replay of the W-22 deploy
- **Goal:** verify 725eae3 on the live URL.
- **Changes:** `log.md` only (committed locally; pushed with the next change to avoid a redeploy that wipes live nights).
- **Decisions:** replayed only after Render had finished (f379f42, B's test commit carrying the same app code, live 20:14:32).
- **Spec refs:** PS §5 (8 s).
- **Tests:** live `--dup`: `P-03 40/40 (1977ms)`, `CORE-ISO 77/77 (1458ms)`, `CORE-LEDGER 116/116 (1488ms)`, `CORE-ORDER 85/85 (1659ms)`, `CORE-RUSH 190/190 (1084ms)`, duplicates identical on all; `/health` ok.
- **Deploy:** f379f42 live.
- **Problems / open questions:** none.
- **Watcher items:** W-22 live-verified.
- **Next:** check-ins at 20:22 / 20:53 / 21:17; FINAL by 21:50.

### [20:33 BST] W-24 README AI assistants, W-23 field-word overlap (BUG-K1)
- **Goal:** W-24 (BLOCKER, contest rule AGENTS.md §0.8): README "AI assistants used" still had the placeholders for B and QA. W-23 / B's BUG-K1 (holdout2 22/26, LLM-down only): "the payee's bank branch" -> `event.counterparty.bank`, "the agent's licence age" -> `event.customer.age_band`.
- **Changes:**
  - `README.md` "AI assistants used": teammate 2 (worker B + QA) used Claude Code (Anthropic, Claude Opus 5.5) for the blind corpora, feature and engine tests, bug reports, live replays and the video script draft; OpenAI `gpt-5.4-mini` for corpus measurement (`--llm`). Gemini line corrected (used only when the parser cannot read the text; B's R-6). Teammate 3: nothing added until the team lead confirms (status block).
  - `app/fallback_parser.py`: payee bank / payee name go through `_tight()` like W-17 (whole phrase, nothing after it; "payee's bank branch" -> `unknown.payee_bank_branch`, "the bank of the payee" still the bank); the age band applies only when no other owner (agent, merchant, payee, device, card, beneficiary, biller) is named.
- **Decisions:** "the agent's licence age is less than 30 days" now gives None (the agent branch gives up because "age" is a table word). Inside "both ... and ..." that never matches, the same as the expected `unknown.*` leaf; only under `not` / `either` would it differ, and only with the LLM down. Not worth more risk before the freeze.
- **Spec refs:** RL §1.6 item 5, AGENTS.md §0.8.
- **Tests:** `tests/test_rules_corpus.py` -> `b 86/86`, `c 46/46`, `d 33/33`, `e 20/20`, `f 38/42`, `g 19/19`, `hard 36/36`, `holdout 47/47`, `holdout2 25/26`, `wide 171/171`, `corpus: 540/545 fallback`, compile path `540/545`, never worse OK, guard OK (all 5 misses None, no wrong trees). `tests/test_core_compile_guard.py` OK; features `30/30`; engine B-6 OK, realistic night H `84/84`, combination edges OK; field-phrase differential vs 20db495 unchanged; probes: "the payee's bank is", "the bank of the payee is one of", "the payee's name is", "the name of the payee is something other than", "the customer's age band is" all still map to their fields. Local replay (20:32) on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical on all.
- **Deploy:** this push auto-deploys (also carries the 20:16 log entry).
- **Problems / open questions:** team lead: teammate 3's assistant and the Team section (status block).
- **Watcher items:** W-24, W-23 addressed; W-22 live-verified at 20:16.
- **Next:** live replay after the deploy; check-ins 20:53 / 21:17; FINAL by 21:50.

### [20:34 BST] Live replay of the W-23/W-24 deploy
- **Goal:** verify 7878fe2 on the live URL.
- **Changes:** `log.md` only (committed locally, pushed with the next fix or the final push).
- **Decisions:** replayed after Render reported 7878fe2 live (20:33:59).
- **Spec refs:** PS §5 (8 s).
- **Tests:** live `--dup`: `P-03 40/40 (1793ms)`, `CORE-ISO 77/77 (1289ms)`, `CORE-LEDGER 116/116 (1537ms)`, `CORE-ORDER 85/85 (1622ms)`, `CORE-RUSH 190/190 (1226ms)`, duplicates identical on all; `/health` ok.
- **Deploy:** 7878fe2 live.
- **Problems / open questions:** none.
- **Watcher items:** W-23, W-24 live.
- **Next:** check-ins 20:53 / 21:17; FINAL by 21:50.

### [20:40 BST] W-24: teammate 3 in "AI assistants used"
- **Goal:** W-24: the team lead confirmed (via the watcher) that teammate 3 used no AI assistant.
- **Changes:** `README.md` "AI assistants used": added "Teammate 3: no AI assistant used." Teammate 2 (worker B + QA: Claude Code, Anthropic, Claude Opus 5.5; OpenAI `gpt-5.4-mini` for the corpus measurement runs) was already listed in 7878fe2. No placeholder left in that section. Status block: blocker (c) now only the "Team" section names.
- **Decisions:** none.
- **Spec refs:** AGENTS.md §0.8.
- **Tests:** docs only; no code changed since 7878fe2 (live 100% at 20:34).
- **Deploy:** auto-deploy (same code as 7878fe2).
- **Problems / open questions:** team lead: names for the README "Team" section.
- **Watcher items:** W-24 complete.
- **Next:** check-ins 20:53 / 21:17; FINAL by 21:50.

### [20:36 BST] README Team section (held for the final push)
- **Goal:** the team lead (via the watcher) wants GitHub handles in README "Team".
- **Changes:** `README.md` "Team": the team lead (worker A and watcher sessions, deploy, submission) and teammate 2 (worker B and QA) by GitHub handle; one line marked HANDLE PENDING for teammate 3. Committed locally; goes out with the final push (watcher's request: no separate push).
- **Decisions:** none.
- **Spec refs:** none.
- **Tests:** docs only.
- **Deploy:** not deployed yet (final push).
- **Problems / open questions:** teammate 3's handle (status block). **Timestamp correction:** the previous entry headed "20:40" was written at 20:35 (commit 4faf625).
- **Watcher items:** none.
- **Next:** fill teammate 3's handle when it arrives; FINAL by 21:50.

### [20:37 BST] README Team: teammate 3's handle (held for the final push)
- **Goal:** the team lead (via the watcher) gave teammate 3's GitHub handle.
- **Changes:** `README.md` "Team": the HANDLE PENDING line replaced by teammate 3's handle (QA; no AI assistant used). No placeholder left in README. Status block: blocker (c) removed. Committed locally; goes out with the final push.
- **Decisions:** none.
- **Spec refs:** none.
- **Tests:** docs only.
- **Deploy:** not deployed yet (final push).
- **Problems / open questions:** none.
- **Watcher items:** W-24 complete.
- **Next:** final live replay and FINAL status by 21:50.

### [20:48 BST] W-25: reason_codes only from matched rules with the winning decision (organizer clarification)
- **Goal:** W-25 (BLOCKER): organizer clarification on Discord at 20:31, relayed by the team lead: "reason_codes contains reasons only from matched rules whose decision is the winning rule-engine decision, not from every matched rule." The same clarification confirms strictest-wins and that a duplicate may differ only in received_at (both already so).
- **Changes:**
  - `app/evaluator.py` `combine()`: the reasons loop skips matched rules whose decision is not the winning decision; evaluation order, dedup, NONE dropped, `["NONE"]` if empty all unchanged; `matched_rules` still lists every matched rule; docstring updated.
  - New `tests/test_core_combine.py` (10 cases): HOLD ATO + DECLINE CARD_TESTING -> `DECLINE ["CARD_TESTING"]`, reverse order, two DECLINE reasons in order with a HOLD between, duplicates, winning rules only NONE -> `["NONE"]`, APPROVE+reason loses to HOLD, non-matching rules, stop, default.
  - `README.md` "Multi-rule combination" rewritten with the clarification.
  - `logs/tasks-for-worker-b.md` B-9: two expectations in B's `tests/test_rules_engine.py` `combo_checks()` assert the old behaviour ("priority tie by code point", "hold then decline+freeze": both now `["ACCOUNT_TAKEOVER"]`).
- **Decisions:** checked first that nothing official contradicts it: Night 0 and every night in `tests/core_nights` and `tests/nights` have no delivery with two matched rules, so no expected answer changes. The pack itself does not state the combination (README already said so), so the organizer's clarification is the authority.
- **Spec refs:** PS §10.2 step 4-5; RL §1.2; organizer clarification 10 Dec 20:31.
- **Tests:** `tests/test_core_combine.py` -> `combine (W-25): 10/10`. `tests/test_rules_features.py` -> `30/30`. `tests/test_rules_engine.py` -> facts `65/65`, B-6 OK, night H `84/84`, combination edges `FAIL (2)` = exactly the two old-behaviour expectations handed to B (B-9). Corpus `540/545`, guard/policy OK. Local replay (20:48) on `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, QA-REALISTIC-RULES `101/101`, duplicates identical on all.
- **Deploy:** this push auto-deploys now (watcher asked not to hold a scoring change); it also carries the held README Team commits. Live replay next.
- **Problems / open questions:** none.
- **Watcher items:** W-25 addressed.
- **Next:** live replay; FINAL by 21:50.

### [20:52 BST] Live replay of the W-25 deploy
- **Goal:** the watcher wanted W-25 (a scoring change) replayed live.
- **Changes:** `log.md` only (committed locally, pushed with the final push).
- **Decisions:** replayed after Render reported ed38907 (B's verification commit, same app code as 9889729) live at 20:51:20.
- **Spec refs:** organizer clarification 20:31; PS §5.
- **Tests:** live `--dup`: `P-03 40/40 (1751ms)`, `CORE-ISO 77/77 (1134ms)`, `CORE-LEDGER 116/116 (1453ms)`, `CORE-ORDER 85/85 (1605ms)`, `CORE-RUSH 190/190 (998ms)`, `QA-REALISTIC-RULES 116/116 (143ms; includes B's W-25 acceptance deliveries)`, duplicates identical on all; `/health` ok. B: engine combination edges OK, night H 98/98 after B-9 (7a10eee).
- **Deploy:** ed38907 live.
- **Problems / open questions:** none.
- **Watcher items:** W-25 live-verified.
- **Next:** check-in 21:17; feature freeze 21:30; FINAL by 21:50.

### [21:14 BST] FINAL push (team lead: "do the final push now")
- **Goal:** the team lead (via the watcher) asked for the final push now instead of 21:36.
- **Changes:** `log.md` status block set to FINAL. This push also carries the held log commit (live replay of W-25). App code unchanged since 9889729.
- **Decisions:** one code-free final push, then one log-only push with the live replay result (before 21:55), then nothing.
- **Spec refs:** AGENTS.md §0.1, §5.
- **Tests:** offline: combine 10/10, compile guard OK, corpus 540/545, engine 65/65 + B-6 OK + night H 98/98 + combination edges OK, features 30/30. Local replay (21:14) on the `RULES_LLM=off` and LLM servers: Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, QA-REALISTIC-RULES `116/116`, duplicates identical on all.
- **Deploy:** this push auto-deploys; live replay next.
- **Problems / open questions:** none.
- **Watcher items:** final-push request.
- **Next:** live replay; log it; stop.

### [21:15 BST] FINAL live replay (last push)
- **Goal:** verify the final deploy and record it; this is worker A's last push.
- **Changes:** `log.md` only (status block live-replay line + this entry).
- **Decisions:** after this push nothing more from worker A; the deploy this push triggers has the same app code as 2715c5b/9889729.
- **Spec refs:** AGENTS.md §0.1, §2.6, §5.
- **Tests:** Render showed 2715c5b live at 21:14:56. Live `--dup`: `P-03 40/40 (230ms)`, `CORE-ISO 77/77 (134ms)`, `CORE-LEDGER 116/116 (148ms)`, `CORE-ORDER 85/85 (1616ms)`, `CORE-RUSH 190/190 (1108ms)`, `QA-REALISTIC-RULES 116/116 (163ms)`, duplicates identical on all; `/health` -> `{"status":"ok"}`.
- **Deploy:** 2715c5b live; this log-only push redeploys the same code.
- **Problems / open questions:** team lead: confirm the external uptime monitor; make the repo public at 22:00.
- **Watcher items:** final-push request done.
- **Next:** none. Frozen.

### [22 Dec 2026] Home page with an animated walkthrough
- **Goal:** the bare service URL returned 404, so visitors could not see what the project does. Added after the contest at the team lead's request.
- **Changes:** `app/home.html` (new, one self-contained file), `app/main.py` (`GET /` serves it), `README.md` (one line). `/health` and `/decide` are unchanged.
- **Decisions:** the animation follows the organisers' practice night (`problem/Night_Watch_Night_0.json`). A button sends those seven events to `/decide` with a random `session_id`, delivering seq 4 before seq 3. The status block is left as the record of the contest state.
- **Spec refs:** none, outside the graded API.
- **Tests:** `RULES_LLM=off`: all test files pass and every replay night is fully correct; page checked in a browser at 1280 px and 375 px, live-run button returns HOLD by R-ATO-03 with balance 65000.
- **Deploy:** not deployed; a merge to `main` redeploys the service.
- **Problems / open questions:** the git hooks still block commits because of the contest freeze date.
- **Watcher items:** none.
- **Next:** merge to deploy.

### [22 Dec 2026] Paid LLM path off by default
- **Goal:** `/decide` is public, so anyone could spend the team's API credit; the team lead asked for the paid API to be unreachable.
- **Changes:** `app/compiler.py` (`llm_enabled()`, checked before every compile and in `warmup()`), `tests/test_core_compile_guard.py` (turns the path on for its fake models), `.env.example`, `README.md`, `app/home.html`.
- **Decisions:** `RULES_LLM` now has to be `on` to call OpenAI or Gemini. The default is the hand parser alone: 540 of 545 corpus texts, no wrong trees; the other 5 compile to "never matches".
- **Spec refs:** RL §1.7.
- **Tests:** all test files pass; all replay nights fully correct with keys set and `RULES_LLM` unset, with zero outbound LLM requests.
- **Deploy:** goes live with the merge to `main`.
- **Problems / open questions:** none.
- **Watcher items:** none.
- **Next:** none.
