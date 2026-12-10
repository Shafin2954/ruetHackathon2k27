# TEAM.md: who does what (binding for every agent and human)

Stack (fixed): **Python 3.12 + Starlette + uvicorn, ONE worker process**, in-memory state (chosen by worker A, see log.md 18:34). Package root: `app/`.
Host: Render (Free, Singapore) kept awake by an external `/health` pinger. Runtime LLM for rule compiling: Gemini, key only in env var `GEMINI_API_KEY` (local `.env` is gitignored).

## Roles and file ownership

Only the owner edits a file. If you need a change in someone else's file, ask them (your log + session) or the watcher (`WATCHER.md`).

| Role | Who | Owns | Log file |
|---|---|---|---|
| **Worker A: core** | Claude session on the team lead's machine | `app/main.py`, every `app/*.py` module and `app/core/**` (validation, sessions, seq ordering + gap timeout, idempotency, ledger, pipeline steps 1–3 and 5–7, verdicts, freeze, hold capacity), `requirements.txt`, deploy files (`Dockerfile`/`Procfile`/`render.yaml`…), `README.md`, `tests/test_core*.py` | `log.md` (also owns the overall STATUS block) |
| **Worker B: rules** | Claude on teammate 2's machine | `app/rules/**` (English → compiled rules incl. the Gemini-based compiler + hand-written fallback, evaluator, every keyword-table fact and feature, multi-rule combination), `tests/test_rules*.py` | `logs/worker-b-rules.md` |
| **QA / ops** | teammate 3 (human, any AI) | `tests/nights/*.json` (hand-made scenario nights with expected answers), `docs/VIDEO_SCRIPT.md` | `logs/qa.md` |
| **Watcher** | Claude session (team lead) | `WATCHER.md`, `docs/TEAM.md`, `docs/SPEC_CHECKLIST.md`, `tools/`, `.githooks/` | n/a |

Every commit must update the author's own log file (hook-enforced: `log.md` or `logs/*.md`). Same entry format as `AGENTS.md` §3.

Shared helpers: worker B may **import** (never edit) A's helpers such as `app/timeutil.py` (timestamp parsing, Dhaka clock).

## Git protocol (avoid conflicts)

- Everyone commits to `main`. Before every commit: `git pull --rebase --autostash origin main`. Push right after.
- Small commits, only your own files. Never `git add -A` blindly; add your paths.
- Never force-push, never `--no-verify`. Freeze 21:58 BST.

## Interface between core (A) and rules (B): frozen contract

`app/rules/__init__.py` exposes exactly this (the stub is already in the repo and returns the ruleset default, so A can integrate immediately; B replaces the internals, not the signatures):

```python
class CompileError(Exception): ...                       # core answers 422 COMPILATION_FAILED

@dataclass
class CompiledRuleset:
    version: str
    default: dict                                         # {"decision": ..., "reason": ...}
    rules: list                                           # B's internal compiled form
    def fact_names(self) -> list[str]: ...                # built-in facts + f.* features read by ENABLED rules; never event.*

def compile_ruleset(ruleset: dict) -> CompiledRuleset: ...   # may raise CompileError; blocking call
def empty_ruleset(default: dict) -> CompiledRuleset: ...     # after a failed SESSION_START compile

@dataclass
class FactContext:                                        # built by A for each money-out event reaching step 4
    history: list[dict]          # every valid, non-duplicate event already processed this night, seq order, raw event dicts, NOT incl. current
    available_balance: int       # account.balance = available balance of event.account_id just before this event
    confirmed_fraud_payees: set  # payee account_ids confirmed FRAUD by analyst verdicts so far

@dataclass
class RuleResult:
    decision: str                # APPROVE | HOLD | DECLINE (after combining matched rules, or the default)
    reason_codes: list[str]      # ["NONE"] when nothing to report
    matched_rules: list[str]     # ids in evaluation order
    freeze: bool                 # any matched DECLINE rule said freeze (A applies it only if the FINAL decision is DECLINE)
    facts: dict                  # {name: value or None} for every name in fact_names()

def evaluate(rs: CompiledRuleset, event: dict, ctx: FactContext) -> RuleResult: ...
```

Split of responsibility:
- **B** computes every built-in fact and feature from `event` + `ctx` (txn.hour, txn.geo_is_home, amount pct, counterparty.*, all `f.*` windows), does rule ordering (priority, id), stop, missing/type-strict semantics and multi-rule combination.
- **A** does validation, ordering, duplicates, history bookkeeping, pipeline steps 1–3, calls `evaluate` at step 4, then hold capacity (5), freeze action (6), money + `balance_after` + `explanation` + storing (7). A owns analyst verdict effects and `confirmed_fraud_payees`.
- A calls `compile_ruleset` via `await asyncio.to_thread(...)` so a slow compile (e.g. LLM call) never blocks other sessions. B must return in < 5 s or raise `CompileError`.
- B tests without a server: compile the Night 0 rulesets and compare with the compiled JSON in Rule Language §1.7; evaluate Night 0 seq 6 with the history of seqs 1–5 and compare decision/matched_rules/facts with the expected body.
