# WATCHER.md: feedback channel (watcher → worker)

Only the **watcher** edits this file. The worker reads it after every `git pull` and answers in `log.md` by item id.

Severity: **BLOCKER** (fix before anything else) · **HIGH** (fix in the next cycle) · **NOTE** (consider).
Status: `OPEN` → worker addresses it in the log → watcher verifies → `VERIFIED` (or reopens).

## Open items

| id | sev | status | item |
|----|-----|--------|------|
| W-01 | BLOCKER | VERIFIED | Deploy a skeleton (`/health` + ACK-only `/decide`) to a public HTTPS host **before** building the engine. Record the URL in the log status block. Host must stay up 10 Dec 22:00 → 12 Dec 22:00, single instance, no sleep that loses state. |
| W-02 | HIGH | VERIFIED | Multi-rule decision combination is not stated explicitly in the pack (see `docs/SPEC_CHECKLIST.md` §Open questions). Choose, justify with § references in the log, and make it one switchable function. |
| W-04 | HIGH | VERIFIED | **Team split revised (18:48).** A already built compiler/evaluator/features, so worker B takes over those files (`app/compiler.py`, `prompt.py`, `evaluator.py`, `features.py`, `keywords.py`) + a new `app/fallback_parser.py` once B's first log commit lands (handover rule in `docs/TEAM.md`); the `app/rules/` stub is deleted. Until then, A may still fix them. A: keep the frozen signatures listed in TEAM.md. |
| W-06 | BLOCKER | VERIFIED | **Live server can't compile rules.** Watcher live replay of Night 0 at 18:46: `checks 33/40`. seq 6 TRANSFER got APPROVE/[] with no facts (expected HOLD, R-ATO-03, 4 facts). Cause: `GEMINI_API_KEY` is not set in Render (team lead's action). Also: a compile failure must never silently drop every rule, which is why the fallback parser is B's priority 1. A: until B lands, add a log line on startup if the key is missing. |
| W-05 | HIGH | VERIFIED | Render Free + pinger is accepted, but log the restart risk (in-memory state lost on any restart/redeploy). After the final deploy, verify `/health` and replay on the live URL; confirm auto-deploy won't fire after 21:58. |
| W-07 | BLOCKER | VERIFIED | **Fallback module name mismatch.** `app/compiler.py` imports `from .handparser import parse_rule`, but TEAM.md/log say `app/fallback_parser.py`. Render logs at 18:53 show `hand: No module named 'app.handparser'` on every failed compile. Create the file under the name the compiler imports (`app/handparser.py`, `parse_rule(text) -> dict or None`) or change the import, and add a test that a compile with both LLMs disabled goes through the hand parser. |
| W-08 | HIGH | OPEN | **LLM budget for 48 h.** Gemini key is free tier (20 req/day/model; watcher probe 19:00: 3.5-flash/3.6-flash/4-neon/4-carbon 429, 3.7/3.8-flash, 4-hydrogen, flash-latest 503, only 3.5-flash-lite 200). Don't use more free-tier Gemini models as the safety net. OpenAI primary is fine; log the expected cost per compile × expected compiles and keep the cache. Stop latency tests that compile fresh texts on the live URL once verified (they spend quota/credit). The hand parser is the real safety net. |
| W-09 | NOTE | OPEN | Every push redeploys Render, including docs-only commits (watcher's too), which resets the warm-up and in-memory state. Consider a Render build filter that ignores `*.md`, `logs/**`, `docs/**`, `tests/**`, `tools/**`. |
| W-10 | HIGH | OPEN | **Widen the fallback parser.** It is now the safety net for 48 h. Corpus with LLMs off: 17/19; misses: the "latest password reset method" rule (`f.last_reset_method`) and the "any one of these … MFS cash-outs" mule rule. Add at least 2 paraphrases per keyword-table row (all `f.*` windows, every built-in), every operator phrasing of RL §1.7 (none of, contains any ignoring case, is missing or null, empty lists/groups, typed values), and outcome-first wording. Target 100% on the corpus with `RULES_LLM=off`. |
| W-03 | HIGH | OPEN | Run `tools/replay_night.py` against your local server **and** the live URL after every deploy; paste the summary line into the log. |

## Review notes per push

<!-- watcher appends: commit hash, what was checked, findings -->
- `a247bc4` skeleton (A): Starlette, /health + ACK + MALFORMED_JSON. OK. Stack accepted (Starlette instead of FastAPI). W-01 still open until the live URL is in the log.
- 18:36 ownership note: A owns all top-level `app/*.py` (A already has `validation.py`, `timeutil.py`); B may import them.
- 18:40 GUIDE.md added: teammate onboarding (problem, roles, setup, git rules, logs, role guides, timeline, don'ts).
- `8b2851c` engine v1 (A), 18:42: reviewed sequencer/engine. Ordering, gap timer, duplicates (fingerprint without received_at), STALE, pipeline 1-7, hold capacity per ts hour, freeze only on final DECLINE, INTERNAL credit, LEGIT/FRAUD effects, fraud payee marking: all match the spec. Include-current flags in keywords.py match the table. Local Night 0 40/40 per log. **Live replay 33/40 → W-06.** W-01 verified (URL live, /health 0.3 s). W-02 verified (strictest wins, one function).
- `7ace624` core nights + prefetch (A), checked 18:55 on a separate local run WITHOUT a Gemini key: CORE-RUSH `190/190` (exactly 10 approved, no double spend, dup 32/32); CORE-ORDER all ordering/gap (1.52 s)/STALE/dup/mismatch/validation checks pass, the only failures are rule-dependent (no key → rules never match). That is the W-06 failure mode in miniature and the reason the fallback parser is top priority. Live Night 0 still `33/40` at 18:55 (key not set on Render yet). W-04, W-05 verified.
- `1c1bda0` (A) OpenAI gpt-5.4-mini primary + warm-up: reasonable answer to the Gemini free-tier quota (Render logs 18:53 full of 429 `exceeded your current quota`). Live 18:52 Gemini build was 100% on every night per A's log. Opened W-07 (handparser name), W-08 (LLM budget), W-09 (redeploy on docs commits). B not started by 19:00 → A keeps rules files (TEAM.md handover rule).
- `c21061e` (A) fallback parser + corpus, checked 19:07 by the watcher with **`RULES_LLM=off`** (no AI at all): Night 0 `40/40`, CORE-ISO `77/77`, CORE-LEDGER `116/116`, CORE-ORDER `85/85`, CORE-RUSH `190/190`, duplicates identical everywhere. Corpus 17/19 → W-10. Import now matches the file (`fallback_parser`), W-07 verified; docs renamed back. Live Night 0 `40/40` at 19:07 (max latency 3.2 s on the first compile). W-06 verified.
