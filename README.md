# Night Watch: real-time fraud rule engine (BYTE CITY Mission 01)

RUET CSE Fest 2K27 · AI Hackathon · online preliminary, 10 Dec 2026.

An HTTP service that receives a bank's night of events (`POST /decide`), puts them back in order, keeps every
balance, hold and freeze per night (`session_id`), compiles the risk desk's English rules into exact rules, evaluates them,
and returns exactly one correct decision per event.

## Live service
- Base URL: **https://night-watch-sh54.onrender.com** (Render web service, Singapore, one instance, one process)
- `GET /health` → `200 {"status":"ok"}`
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
Rules (worker B's modules)
  app/compiler.py + app/prompt.py   English rule text → condition tree (OpenAI gpt-5.4-mini / Gemini backup, cached, validated; fallback parser)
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
- **Idempotency.** The first response of every seq is stored (including 422s) with a fingerprint of the payload (all fields
  except `received_at`). Same payload → the stored response; different payload → `409 PAYLOAD_MISMATCH`. A duplicate of an
  event still waiting or being processed waits for the same answer. 400s are never stored and never take a seq's turn.
- **Ledger.** Available balance = opening + credits − approved debits − open holds. HOLD reserves, DECLINE does nothing,
  APPROVE debits (and credits the receiving account of an INTERNAL transfer). Analyst verdicts release (FRAUD) or capture
  (LEGIT) an open hold; a FRAUD verdict on a transfer marks its payee as `counterparty.confirmed_fraud` for the rest of the night.
- **Rules.** Outcome words are fixed by the desk's conventions, so decision/reason/freeze/stop are read with regexes; the
  condition is compiled by an LLM (OpenAI, Gemini as backup) with the keyword table in the prompt and validated strictly. Compilation of a
  SESSION_START / RULES_UPDATE starts the moment it arrives, before its seq's turn, to stay far below the 8 s limit.
- **Multi-rule combination** (not stated explicitly in the pack): strictest decision wins (DECLINE > HOLD > APPROVE),
  reason codes of matched rules in evaluation order. One function: `evaluator.combine()`.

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
```
On Windows use `127.0.0.1`, not `localhost` (each `localhost` request waits 2 s for an IPv6 fallback).

## Deploy
Render web service `night-watch-sh54` (free plan, Singapore), auto-deploy from `main`:
build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --timeout-keep-alive 75`.
Env vars (set in the Render dashboard, never in git): `OPENAI_API_KEY`, `GEMINI_API_KEY`, `PYTHON_VERSION=3.12.10`.
An external monitor pings `/health` every 5 minutes so the free instance never idles out.

## AI assistants used
- **Claude Code (Anthropic, Claude Opus 5.5)**: worker A agent (core server: HTTP, validation, ordering, idempotency, ledger,
  pipeline, deploy, core scenario nights, README) and the watcher agent (repo rules, reviews, replay harness, spec checklist).
- **Worker B's assistant** (teammate 2): rules module (compiler, prompt, evaluator, features, fallback parser). _B: name it here._
- **QA teammate's assistant** (if any): scenario nights. _QA: name it here._
- **OpenAI at runtime**: the service calls `gpt-5.4-mini` (reasoning off, JSON output) to turn each English rule text into a
  condition tree; validated against the keyword table and cached by text.
- **Google Gemini at runtime**: `gemini-3.5-flash-lite` is raced against OpenAI when OpenAI is slow or fails
  (the Gemini key is free tier, so it is only a backup); `gemini-3.5-flash` was used during development.

## Team
_TBD by the team lead._

## Development log
See [`log.md`](log.md) for the step-by-step engineering log, [`logs/`](logs) for worker B and QA,
and [`WATCHER.md`](WATCHER.md) for review notes.
