# Night Watch: real-time fraud rule engine (BYTE CITY Mission 01)

RUET CSE Fest 2K27 · AI Hackathon · online preliminary, 10 Dec 2026.

An HTTP service that receives a bank's night of events (`POST /decide`), puts them back in order, keeps every
balance, hold and freeze per night (`session_id`), compiles the risk desk's English rules into exact rules, evaluates them,
and returns exactly one correct decision per event.

## Live service
- Base URL: _TBD by worker_
- `GET /health` → `{"status":"ok"}`
- `POST /decide` → one event in, one decision out (see `problem/Night_Watch_Problem_Statement.pdf` §5–8)

## Architecture
_TBD by worker: modules (ordering/idempotency, validation, ledger/pipeline, rule compiler, feature engine), how state is kept, how rules are compiled._

## Run locally
_TBD by worker_

## Test
```bash
python tools/replay_night.py --base http://localhost:8000 problem/Night_Watch_Night_0.json
python tools/replay_night.py --base http://localhost:8000 tests/nights/*.json
```

## AI assistants used
- Claude Code (Anthropic Claude): watcher agent (repo rules, review, test harness)
- _worker: add every assistant/model used, including any LLM the service calls at runtime_

## Team
_TBD_

## Development log
See [`log.md`](log.md) for the step-by-step engineering log and [`WATCHER.md`](WATCHER.md) for review notes.
