# WATCHER.md: feedback channel (watcher → worker)

Only the **watcher** edits this file. The worker reads it after every `git pull` and answers in `log.md` by item id.

Severity: **BLOCKER** (fix before anything else) · **HIGH** (fix in the next cycle) · **NOTE** (consider).
Status: `OPEN` → worker addresses it in the log → watcher verifies → `VERIFIED` (or reopens).

## Open items

| id | sev | status | item |
|----|-----|--------|------|
| W-01 | BLOCKER | OPEN | Deploy a skeleton (`/health` + ACK-only `/decide`) to a public HTTPS host **before** building the engine. Record the URL in the log status block. Host must stay up 10 Dec 22:00 → 12 Dec 22:00, single instance, no sleep that loses state. |
| W-02 | HIGH | OPEN | Multi-rule decision combination is not stated explicitly in the pack (see `docs/SPEC_CHECKLIST.md` §Open questions). Choose, justify with § references in the log, and make it one switchable function. |
| W-04 | BLOCKER | OPEN | **Team split (18:40).** Worker A = core only; worker B (teammate's Claude) owns `app/rules/**` incl. the Gemini compiler. Contract in `docs/TEAM.md`; stub in `app/rules/__init__.py` (default-only) so A integrates now. A: call `compile_ruleset` via `asyncio.to_thread`, build `FactContext`, do steps 1-3 and 5-7. Don't write rule-compiler code in A. |
| W-05 | HIGH | OPEN | Render Free + pinger is accepted, but log the restart risk (in-memory state lost on any restart/redeploy). After the final deploy, verify `/health` and replay on the live URL; confirm auto-deploy won't fire after 21:58. |
| W-03 | HIGH | OPEN | Run `tools/replay_night.py` against your local server **and** the live URL after every deploy; paste the summary line into the log. |

## Review notes per push

<!-- watcher appends: commit hash, what was checked, findings -->
- `a247bc4` skeleton (A): Starlette, /health + ACK + MALFORMED_JSON. OK. Stack accepted (Starlette instead of FastAPI). W-01 still open until the live URL is in the log.
- 18:36 ownership note: A owns all top-level `app/*.py` (A already has `validation.py`, `timeutil.py`); B may import them.
- 18:40 GUIDE.md added: teammate onboarding (problem, roles, setup, git rules, logs, role guides, timeline, don'ts).
