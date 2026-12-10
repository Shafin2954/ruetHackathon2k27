# TEAM.md: who does what (binding for every agent and human)

Stack (fixed): **Python 3.12 + Starlette + uvicorn, ONE worker process**, in-memory state (chosen by worker A, see log.md).
Host: Render (Free, Singapore) `https://night-watch-sh54.onrender.com`, auto-deploy from `main`, kept awake by an external `/health` pinger.
Runtime LLM for rule compiling: Gemini, key only in env var `GEMINI_API_KEY` (local `.env` is gitignored; Render env var set by team lead).

> **18:48 revision:** worker A already shipped a complete engine v1 (`8b2851c`) including the compiler, evaluator and features,
> and it passes Night 0 40/40 locally. Worker B therefore **takes over the existing rules files** (below) instead of writing a
> new `app/rules/` package. The old `app/rules/` stub is deleted.

> **19:02 status:** B had not started by 19:00, so **worker A keeps all rules files and writes `app/fallback_parser.py`**.
> If teammate 2 joins later, B works on **tests only** (no conflicts): `tests/rules_corpus*.json` (paraphrases + expected compiled JSON)
> and `tests/test_rules*.py` (feature unit tests), and reports bugs to A via the team lead. Rule compile is now OpenAI `gpt-5.4-mini`
> primary (env `OPENAI_API_KEY`), Gemini free tier as hedge, hand parser as the last fallback.

## Roles and file ownership

Only the owner edits a file. Need a change in someone else's file? Ask its owner (via the team lead) or the watcher (`WATCHER.md`).

| Role | Who | Owns | Log file |
|---|---|---|---|
| **Worker A: core** | Claude session on the team lead's machine | `app/main.py`, `app/validation.py`, `app/sequencer.py`, `app/engine.py`, `app/timeutil.py`, any new `app/core*`, `requirements.txt`, deploy files, `README.md`, `tests/test_core*.py` | `log.md` (also owns the overall STATUS block) |
| **Worker B: rules** | Claude on teammate 2's machine | `app/compiler.py`, `app/prompt.py`, `app/evaluator.py`, `app/features.py`, `app/keywords.py`, new `app/fallback_parser.py`, `tests/test_rules*.py`, `tests/rules_corpus*.json` | `logs/worker-b-rules.md` |
| **QA / ops** | teammate 3 (human, any AI) | `tests/nights/*.json`, `docs/VIDEO_SCRIPT.md` | `logs/qa.md` |
| **Watcher** | Claude session (team lead) | `WATCHER.md`, `GUIDE.md`, `docs/`, `tools/`, `.githooks/` | `WATCHER.md` |

**Handover rule:** worker A keeps the rules files until worker B's **first commit to `logs/worker-b-rules.md`** lands on `main`.
From then on A does not edit them (A reports rules bugs to B through the team lead). If B is not running by **19:00**, A keeps them.

Every commit must update the author's own log file (hook-enforced: `log.md`, `logs/*.md` or `WATCHER.md`). Same entry format as `AGENTS.md` §3.

## Git protocol (avoid conflicts)

- Everyone commits to `main`. Before every commit: `git pull --rebase --autostash origin main`. Push right after.
- Small commits, only your own files. Never `git add -A` blindly; add your paths.
- Never force-push, never `--no-verify`. Freeze 21:58 BST. Every push to `main` redeploys Render, so push only green code.

## Interface between core (A) and rules (B): frozen, do not change these signatures

Used by `app/engine.py` (A). B may change everything else inside the rules files.

```python
# app/compiler.py
async def compile_ruleset(ruleset: dict) -> dict
    # -> {"default": {...}, "rules": [{"id", "when", "then": {"decision","reason","freeze"}, "stop", "source", ...}]}
    # never raises; an uncompilable rule gets a never-matching condition and source == "failed"
    # (team decision: never answer 422, because RL §1.8 says the expected answer is always the ACK)

# app/evaluator.py
def run_rules(rules: list, default: dict, get) -> tuple[str, list, list]   # (decision, reason_codes, matched rule dicts)
def facts_read(when: dict, acc: list) -> list                              # fact names a condition reads

# app/features.py
class HistItem(seq, type, t, ev)                                           # one processed event (t = epoch seconds)
class FactContext(ev, t, dt, history, avail_before, fraud_payees)          # .get(name) -> value or None (missing)

# app/keywords.py
GRADED_FACTS                                                               # built-ins + f.* names that go into `facts`
```

Split of responsibility:
- **B:** English → condition tree (Gemini + the new hand-written fallback), the prompt, the keyword table, every built-in fact and
  feature, operator semantics, rule order/stop, multi-rule combination (`evaluator.combine()`, decided as strictest wins in log.md 18:42).
- **A:** HTTP, validation, ordering/gap timeout, duplicates, history bookkeeping, ledger, pipeline steps 1–3 and 5–7, verdicts,
  freeze, hold capacity, `balance_after`, `explanation`, deploy.

## Worker B priorities (highest value first)

1. **`app/fallback_parser.py`**: deterministic English → condition tree for the desk's fixed phrasing (RL §1.7), wired into
   `compiler.py` so a rule still compiles when Gemini is down, slow or returns invalid JSON. Today a Gemini failure means the
   rule never matches (live replay without the key: 33/40, the TRANSFER lost every rule check). This is the single biggest risk
   to the 32 rules/facts marks during the 48-hour grading window.
2. **Rule corpus** `tests/rules_corpus.json`: many paraphrases (outcome first/last, one/two sentences, nested both/either/all/any,
   "it is not the case that", "is missing or null", lists, empty lists, typed values like "the number 1" / "the string "7000"",
   unknown concepts) covering every keyword and operator, with the expected compiled JSON. Test Gemini **and** the fallback against it;
   tighten `prompt.py` where Gemini is wrong.
3. **Feature unit tests** `tests/test_rules_features.py`: one test per keyword-table row for window edges `[t−W, t]`, include-current
   flags, missing-vs-0, distinct-by-type, Dhaka calendar days, `counterparty.*` built-ins.
