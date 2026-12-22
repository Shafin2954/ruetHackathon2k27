# Night Watch: real-time fraud rule engine (BYTE CITY Mission 01)

RUET CSE Fest 2K27 · AI Hackathon · online preliminary, 10 Dec 2026.

An HTTP service that receives a bank's night of events (`POST /decide`), puts them back in order, keeps every
balance, hold and freeze per night (`session_id`), compiles the risk desk's English rules into exact rules, evaluates them,
and returns exactly one correct decision per event.

## Live service
- Base URL: **https://night-watch-sh54.onrender.com** (Render web service, Singapore, one instance, one process)
- `GET /` → an animated walkthrough of the practice night, with a button that runs it on the live service
- `GET /health` → `200 {"status":"ok"}`
- Since the contest ended, the paid LLM path is **off by default**: the hand-written parser compiles the rules. Set `RULES_LLM=on` to use OpenAI / Gemini.
- `POST /decide` → one event in, one decision out (see `problem/Night_Watch_Problem_Statement.pdf` §5–8)

## Architecture

```
HTTP (app/main.py)
  │  body → JSON object?            400 MALFORMED_JSON
  │  app/validation.py              400 MISSING_FIELD / INVALID_FIELD / UNKNOWN_TYPE
  │  session + accounts known?      400 UNKNOWN_SESSION / UNKNOWN_ACCOUNT
  ▼
Sequencer, one per night (app/sequencer.py)
  │  duplicate → replay stored response · other payload → 409 PAYLOAD_MISMATCH · slot given up → 409 STALE_SEQ
  │  buffer by seq, process strictly in seq order, give up a missing seq after gap_timeout_ms
  ▼
Night = bank state + pipeline (app/engine.py)
  │  1 money in → credit, APPROVE      2 frozen → DECLINE ACCOUNT_FROZEN     3 funds → DECLINE INSUFFICIENT_FUNDS
  │  4 rules (below)                   5 hold capacity per Dhaka hour        6 FREEZE                7 apply money, store
  ▼
Rules
  app/compiler.py + app/prompt.py   English rule text → condition tree (OpenAI gpt-5.4-mini / Gemini backup, cached, validated)
  app/fallback_parser.py            hand-written parser of the desk's conventions (RL §1.7), used when no LLM answers
  app/evaluator.py                  operators with strict JSON types, missing-fact semantics, stop, multi-rule combination
  app/features.py + app/keywords.py every built-in fact and f.* feature of the keyword table, computed from the night's history
```

Key design points (details and spec references in [`log.md`](log.md)):

- **One process, in-memory state.** `SESSIONS[session_id]` holds a `Sequencer` and its `Night`. Nights never share state.
  uvicorn runs with `--workers 1`; there is no database, so the process is the single source of truth.
- **Concurrency without locks.** Everything runs on one asyncio event loop. A money event's pipeline (steps 1–7) contains no
  `await`, so two requests can never interleave inside a debit: a rush of 30 requests on one account cannot double-spend.
  Only rule compilation awaits (network call), and it runs inside the night's single drain loop, so later seqs wait behind it.
- **Ordering.** Each request waits on its own future until its seq has been processed. A missing seq is "noticed" when a later
  seq arrives; after `config.gap_timeout_ms` it is given up and the night goes on. A late copy then gets `409 STALE_SEQ`.
- **Idempotency.** The first response of every seq is stored with a fingerprint of the payload (all fields
  except `received_at`). Same payload → the stored response; different payload → `409 PAYLOAD_MISMATCH`. A duplicate of an
  event still waiting or being processed waits for the same answer. 400s are never stored and never take a seq's turn.
- **Ledger.** Available balance = opening + credits − approved debits − open holds. HOLD reserves, DECLINE does nothing,
  APPROVE debits (and credits the receiving account of an INTERNAL transfer). Analyst verdicts release (FRAUD) or capture
  (LEGIT) an open hold; a FRAUD verdict on a transfer marks its payee as `counterparty.confirmed_fraud` for the rest of the night.
- **Rules.** Outcome words are fixed by the desk's conventions ("decline it as ...", "freeze the account", "keep checking the
  rest"), so decision/reason/freeze/stop are read with regexes. The condition (`app/compiler.py`, `_compile_text`):
  1. The hand-written parser (`app/fallback_parser.py`) runs first (microseconds). It never guesses: it returns a tree only
     if it understood the whole text. An undefined concept said as owner + attribute ("the merchant's rating", "the device
     trust level") becomes an always-missing `unknown.*` leaf; any other subject it cannot place makes it give up (None).
  2. An LLM (OpenAI gpt-5.4-mini, no reasoning, `seed` fixed; keyword table in the prompt), output validated strictly (shape,
     operators, value types). If the parser had a tree, OpenAI runs alone for at most 4.5 s and the parser's tree is used on
     error or timeout. If the parser had none, Gemini flash-lite is raced in after 2.5 s or on an OpenAI error.
  3. Deterministic guards on the LLM tree: (a) a keyword name that is not in the table; (b) the window / include-current
     check (W-15, W-21): every windowed `f.*` keyword needs its own "N minutes" in the text (strict: an LLM that "snaps" an
     undefined 20-minute window to the 30-minute keyword is caught here), and the "counting this payment" / "not counting
     this payment" wording must not clearly contradict the keyword. Each such phrase belongs to the nearest window in its
     own clause; silence or an unclear assignment trusts the tree. The wording table (`app/phrases.py`) is shared by the
     guard and the parser. On a failed guard the parser's tree is used if it passes the same check; otherwise the
     offending leaves are renamed `unknown.*` (always missing, RL §1.6 item 5).
  4. Nothing usable: a condition that never matches. We never answer 422 (RL §1.8: the expected answer is always the ACK).

  Results are cached by exact text within the process, so one night always gets the same trees (after a restart the LLM is
  asked again; the guards and pinned prompt lines keep the known ambiguous phrasings stable). Compilation of a
  SESSION_START / RULES_UPDATE starts the moment it arrives, before its seq's turn, to stay far below the 8 s limit.
- **Multi-rule combination** (not in the pack; organizer clarification on Discord, 10 Dec 20:31): the strictest matched
  decision wins (DECLINE > HOLD > APPROVE); `reason_codes` holds only the reasons of matched rules whose decision IS the
  winning decision, in evaluation order, duplicates removed, `NONE` dropped (`["NONE"]` if nothing is left);
  `matched_rules` still lists every matched rule; no match gives the ruleset default. One function: `evaluator.combine()`,
  tested in `tests/test_core_combine.py`.

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env            # put OPENAI_API_KEY=... and GEMINI_API_KEY=... in it (never commit it)
uvicorn app.main:app --port 8000 --workers 1
```

## Test

```bash
# practice night from the organisers (exact expected answers)
python tools/replay_night.py --base http://127.0.0.1:8000 problem/Night_Watch_Night_0.json --dup
# worker A's core scenario nights (expected answers computed by hand in tests/make_core_nights.py)
python tests/make_core_nights.py
python tools/replay_night.py --base http://127.0.0.1:8000 tests/core_nights/*.json --dup
# QA's scenario nights
python tools/replay_night.py --base http://127.0.0.1:8000 tests/nights/*.json
# rule texts → trees, no server: every tests/rules_corpus*.json (hand parser; add --llm for the LLM path)
python -X utf8 tests/make_rules_corpus_wide.py && python -X utf8 tests/test_rules_corpus.py
# feature calculator, one test per keyword-table row (worker B)
python -X utf8 tests/test_rules_features.py
# the whole service with the LLM path on (uses your API credit; the default is off)
RULES_LLM=on uvicorn app.main:app --port 8000 --workers 1
```
On Windows use `127.0.0.1`, not `localhost` (each `localhost` request waits 2 s for an IPv6 fallback).

## Deploy
Render web service `night-watch-sh54` (free plan, Singapore), auto-deploy from `main`:
build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --timeout-keep-alive 75`.
Env vars (set in the Render dashboard, never in git): `OPENAI_API_KEY`, `GEMINI_API_KEY`, `PYTHON_VERSION=3.12.10`.
Render Free stops an instance after 15 minutes without inbound traffic, so `/health` is pinged from outside every 5 minutes
(external uptime monitor, set up by the team lead), and the service also requests its own public `/health` every 3 minutes
(`_self_ping` in `app/main.py`, using `RENDER_EXTERNAL_URL`; it keeps a running instance awake but cannot wake a stopped one).

## AI assistants used
- **Claude Code (Anthropic, Claude Opus 5.5)**: worker A agent (core server: HTTP, validation, ordering, idempotency, ledger,
  pipeline, deploy, core scenario nights, README; and the rules module: compiler, prompt, evaluator, features, fallback
  parser, wide rule corpus) and the watcher agent (repo rules, reviews, replay harness, spec checklist).
- **Claude Code (Anthropic, Claude Opus 5.5)**, run by teammate 2 as worker B and QA: the blind rule corpora
  (`tests/rules_corpus_*.json` except `wide`), the feature unit tests (`tests/test_rules_features.py`), the engine-level
  facts tests (`tests/test_rules_engine.py`), bug reports to worker A, live replays and the video script draft.
- **OpenAI `gpt-5.4-mini` for measurement**: worker B ran `tests/test_rules_corpus.py --llm` to score the LLM compile path
  on the corpora (no code was generated by it).
- **Teammate 3:** no AI assistant used.
- **OpenAI at runtime**: the service calls `gpt-5.4-mini` (reasoning off, JSON output) to turn each English rule text into a
  condition tree; validated against the keyword table and cached by text.
- **Google Gemini at runtime**: `gemini-3.5-flash-lite` is used only when the hand parser cannot read a rule text, raced
  in after 2.5 s or on an OpenAI error (the Gemini key is free tier, so it is only a backup); `gemini-3.5-flash` was used
  during development.

## Team
- **@Shafin2954**: team lead (worker A and watcher sessions, deploy, submission)
- **@Atef-ui**: teammate 2 (worker B and QA)
- **@Whimsilib**: teammate 3 (QA; no AI assistant used)

## Development log
See [`log.md`](log.md) for the step-by-step engineering log, [`logs/`](logs) for worker B and QA,
and [`WATCHER.md`](WATCHER.md) for review notes.
