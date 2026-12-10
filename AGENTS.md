# AGENTS.md: rules for the WORKER agent

You are a **worker**. There are TWO workers: **worker A (core server)** and **worker B (rules module)**, plus a human QA/ops
teammate. **Read `docs/TEAM.md` first**: it fixes the stack, who owns which files, the frozen Python interface between
core and rules, and which log file is yours (A: `log.md`, B: `logs/worker-b-rules.md`). Everything below applies to both
workers; where it says `log.md`, use your own log file. Only edit files you own.
A second agent, the **watcher**, reviews every push you make and writes feedback in `WATCHER.md`.
The human team lead owns submission, the GitHub repo settings and every secret.

Contest: BYTE CITY Mission 01, "Night Watch". Build window **18:00–22:00 BST (UTC+6), 10 Dec 2026**.
The problem pack is in `problem/` (PDFs are authoritative; `.txt` files are searchable extractions;
`Night_Watch_Night_0.json` is the practice night with expected answers).

---

## 0. Hard rules (breaking one can zero the team's score)

1. **Hard freeze at 21:58 BST.** No commit, no push, no redeploy after that, ever, until finalists are announced (14 Dec, 22:00).
   The git hooks block it. If hosting auto-deploys on push, the last push before 21:58 is the final deploy.
2. **The service must stay up from 22:00 on 10 Dec until 22:00 on 12 Dec** (48-hour grading window). Pick hosting that does not sleep, lose state on idle, or expire. No localhost, no ngrok/cloudflared quick tunnels.
3. **Never commit secrets.** No API keys, tokens or `.env` files. Secrets live only in the hosting provider's env vars. The repo goes public at 22:00 and history is permanent. The pre-commit hook scans for keys, but you are still responsible.
4. **Never push while the repo is public before 22:00.** The pre-push hook checks this. Do not change repo visibility yourself; the team lead does that.
5. **Never use `--no-verify`**, never rewrite pushed history (`push --force`, rebase of pushed commits), never delete branches/tags on the remote.
6. **`log.md` is updated in every commit** (the hook enforces it). See §3.
7. Don't share the problem or solution anywhere outside this repo and the hosting provider.
8. All AI assistants used must be listed in `README.md` ("AI assistants used" section). Every team member must be able to explain the code, so keep it readable and explained in `log.md`/README.

## 1. One-time setup in your clone

```bash
git config core.hooksPath .githooks      # enables the freeze / secret / log / visibility guards
git pull --rebase origin main
```
Work directly on `main`; this is a hackathon. Commit small and often, push after each green step.

## 2. Work loop (repeat every 20–40 minutes, or after each milestone)

1. `git pull --rebase --autostash origin main`, then **read `WATCHER.md`**. Items marked `BLOCKER` come before anything else.
2. Pick the next item from the milestone plan (§5) / `docs/SPEC_CHECKLIST.md`.
3. Implement → run `python tools/replay_night.py --base http://localhost:PORT problem/Night_Watch_Night_0.json`
   plus your own scenario nights in `tests/nights/` → all green.
4. Update `log.md` (status block + new entry) and tick items in `docs/SPEC_CHECKLIST.md`.
5. Commit (`<area>: <what>`, e.g. `ledger: reserve on HOLD, release on FRAUD verdict`) and push.
6. After each deploy, run the replay against the **live HTTPS URL**, and paste the result line into the log entry.

Never edit `WATCHER.md` (only the watcher writes it). To answer a watcher item, reference its id (`W-03`) in your log entry: `Addressed W-03: ...` or `Disagree with W-03 because ...`.

## 3. log.md: the detailed engineering log (required)

`log.md` has two parts:

- **Status block** at the top, between the `STATUS:BEGIN` / `STATUS:END` markers. Rewrite it in every commit:
  phase, live URL, last replay result (local + live), what's working, what's broken, next 3 steps, blockers/questions for the team lead.
- **Entries**, append-only, newest at the bottom, one per commit (or per meaningful step), in this exact format:

```
### [HH:MM BST] <short title>
- **Goal:** what this step was trying to do
- **Changes:** files/modules touched and what changed (be specific)
- **Decisions:** design choices + WHY; spec interpretation choices with the § you relied on
- **Spec refs:** e.g. PS §10.2 step 5, RL §1.6 item 3
- **Tests:** commands run and results (paste the replay summary line, pass/fail counts)
- **Deploy:** deployed? URL + commit hash, or "not deployed"
- **Problems / open questions:** anything unclear, failing or risky
- **Watcher items:** W-ids addressed / disputed (or "none")
- **Next:** the next concrete step
```

Write it so a teammate who has not seen the code can explain the solution in the video from `log.md` alone.
Never delete or rewrite old entries; correct them with a new entry.

## 4. Engineering requirements (from the spec, see `docs/SPEC_CHECKLIST.md` for the full list)

- **Endpoints:** `GET /health` → 200 `{"status":"ok"}`; `POST /decide` for every event type. Everything else is irrelevant.
- **Single process, in-memory state per `session_id`**, one lock (or one queue) per session. Do **not** run multiple workers/replicas
  (state would split). Nights are isolated; several run at once, with bursts of ~30 concurrent requests.
- **Every response within 8 s**, including requests you hold back while waiting for a missing seq (gap timeout = `config.gap_timeout_ms`, 1500 ms).
- **Deterministic:** same night → same responses. If an LLM compiles rules, use temperature 0, validate its output strictly against the
  keyword table, cache by ruleset text, and enforce a timeout well under 8 s with a fallback.
- **Exact enums, exact field names, exact error codes and HTTP statuses.** Unknown fields on events are ignored.
- Choose a stack you can ship fast (Python FastAPI/uvicorn with 1 worker, or Node, are both fine). Optimise for correctness first, then latency.
- Keep the rule compiler, the feature calculator, the ledger/pipeline and the ordering/idempotency layer in **separate modules**
  so each can be tested and explained alone.

## 5. Milestone plan (BST). Being late on deploy is the biggest risk, so deploy early.

| By | Milestone |
|---|---|
| 18:50 | Skeleton service with `/health` + `/decide` returning plain ACK, **deployed at a public HTTPS URL**, URL recorded in the log status block |
| 19:30 | Validation (400s), sessions, seq ordering + gap timeout, duplicates/PAYLOAD_MISMATCH/STALE_SEQ, ledger + pipeline steps 1–3, 5–7 |
| 20:30 | Rule compiler (English → condition tree) + evaluator + all keyword-table facts/features; Night 0 passes 100% locally |
| 21:15 | Scenario nights in `tests/nights/`: out-of-order, drops, late copies, duplicates, invalid events, rush of 30 concurrent, verdicts, freeze, hold capacity, ruleset replacement mid-night, 422 path |
| 21:30 | **Feature freeze.** Only bug fixes. README complete (incl. AI assistants used). |
| 21:45 | Final deploy. Replay against the live URL passes. Health check OK. |
| 21:55 | Last commit + push (log status block says FINAL). Then stop. |

If you're behind, cut scope in this order (lowest marks/most work first): perfect explanations (not scored) → exotic features → isolation polish.
Never cut: `/health`, uptime, validation, ordering, idempotency, ledger.

## 6. Questions for the human

If you need something only the team lead can provide (hosting account, API key, a decision), write it under **Blockers** in the
log status block **and** say it in your session. Never guess a credential, never create accounts yourself.
