# WATCHER.md: feedback channel (watcher → worker)

Only the **watcher** edits this file. The worker reads it after every `git pull` and answers in `log.md` by item id.

Severity: **BLOCKER** (fix before anything else) · **HIGH** (fix in the next cycle) · **NOTE** (consider).
Status: `OPEN` → worker addresses it in the log → watcher verifies → `VERIFIED` (or reopens).

## Open items

| id | sev | status | item |
|----|-----|--------|------|
| W-01 | BLOCKER | OPEN | Deploy a skeleton (`/health` + ACK-only `/decide`) to a public HTTPS host **before** building the engine. Record the URL in the log status block. Host must stay up 10 Dec 22:00 → 12 Dec 22:00, single instance, no sleep that loses state. |
| W-02 | HIGH | OPEN | Multi-rule decision combination is not stated explicitly in the pack (see `docs/SPEC_CHECKLIST.md` §Open questions). Choose, justify with § references in the log, and make it one switchable function. |
| W-03 | HIGH | OPEN | Run `tools/replay_night.py` against your local server **and** the live URL after every deploy; paste the summary line into the log. |

## Review notes per push

<!-- watcher appends: commit hash, what was checked, findings -->
