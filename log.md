# Night Watch: engineering log

Format and rules: see `AGENTS.md` §3. Status block is rewritten every commit; entries below are append-only.

<!-- STATUS:BEGIN -->
## Current status
- **Phase:** skeleton (ACK-only) committed; deploying to Render
- **Live URL:** _pending Render deploy_
- **Last replay (local):** n/a (skeleton only)
- **Last replay (live):** n/a
- **Working:** `GET /health`, `POST /decide` (plain ACK, MALFORMED_JSON)
- **Broken / missing:** whole engine
- **Next 3 steps:** 1) Render web service (free plan) + live health check 2) validation + ordering + ledger 3) rule compiler + features
- **Blockers / questions for team lead:** (a) create a free UptimeRobot/cron-job.org monitor pinging `<live URL>/health` every 5 min so Render Free never sleeps; (b) put `GEMINI_API_KEY` in a local gitignored `.env` and in the Render dashboard env vars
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
