# GUIDE.md: teammate guide for tonight

Start here if you just joined. Ten minutes of reading, then go to your role's section.
Contest: **RUET CSE Fest 2K27 · BYTE CITY AI Hackathon · Mission 01 "Night Watch"**, Thursday 10 Dec 2026.
**Build window 18:00–22:00 BST. Our own code freeze is 21:58; the git hooks enforce it.**

---

## 1. What we are building (2-minute version)

A **real-time fraud-rule engine** for a fictional bank, as one HTTPS API:

- `GET /health` → `{"status":"ok"}`
- `POST /decide` → receives one bank event (JSON) and must return one exact JSON decision within **8 seconds**

After 22:00 an automated grader plays many simulated "nights" against our live URL for **48 hours**. One night = one `session_id`.
Each night has a handful of accounts and a stream of events (logins, SIM swaps, device changes, password resets, beneficiary adds,
transfers, MFS cash-outs, card payments, bill payments, salary credits, remittances, analyst verdicts, rule updates).

For every event the service must:

1. **Put it in order.** Events have `seq` 1…N but arrive out of order, twice, late or never. Wait up to 1500 ms for a missing one,
   then give up on it. A duplicate gets exactly the same answer as the first time. A late copy of a given-up event gets `409 STALE_SEQ`.
2. **Validate it.** Bad input gets exact error codes: `400 MALFORMED_JSON / MISSING_FIELD / INVALID_FIELD / UNKNOWN_TYPE /
   UNKNOWN_SESSION / UNKNOWN_ACCOUNT`, `409 PAYLOAD_MISMATCH / STALE_SEQ`, `422 COMPILATION_FAILED`.
3. **Keep the ledger.** Balances, holds (reserved money), freezes, hourly hold capacity, analyst verdicts (FRAUD releases a hold,
   LEGIT captures it).
4. **Apply the bank's rules, which are written in plain English** and can be replaced mid-night. Example:
   *"If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, … then
   decline it as an account takeover, freeze the account, and don't check any further rules."*
   We translate each text into an exact condition tree using a keyword table of ~40 facts/features
   (e.g. `f.failed_logins_45m`, `counterparty.is_new`), then evaluate it.
5. **Answer** with `decision` (APPROVE/HOLD/DECLINE/ACK), `reason_codes`, `matched_rules`, `actions` (FREEZE), `balance_after`,
   `facts` (the value of every fact the rules read) and `explanation`.

**Scoring (100):** Facts & features 18 · Rule engine 14 · Concurrency 12 · Out-of-order 12 · Consequences 12 · Ledger 10 ·
Idempotency 9 · Validation 7 · Isolation 6. Every field of every answer is a separate check.

Full spec: `problem/Night_Watch_Problem_Statement.pdf` and `problem/Night_Watch_Rule_Language.pdf` (authoritative).
Digest of every trap: `docs/SPEC_CHECKLIST.md`. Practice night with exact expected answers: `problem/Night_Watch_Night_0.json`.

---

## 2. Who does what

| Who | Role | Owns (only the owner edits) | Writes their log in |
|---|---|---|---|
| Team lead + Claude session | **Worker A: core server** | `app/main.py`, `app/validation.py`, `app/sequencer.py`, `app/engine.py`, `app/timeutil.py`, `requirements.txt`, deploy files, `README.md` | `log.md` (also the overall STATUS block) |
| Teammate 2 + Claude Pro | **Worker B: rules module** | `app/compiler.py`, `app/prompt.py`, `app/evaluator.py`, `app/features.py`, `app/keywords.py`, `app/fallback_parser.py`, `tests/test_rules*.py` (after handover, see `docs/TEAM.md`) | `logs/worker-b-rules.md` |
| Teammate 3 | **QA / ops** | `tests/nights/*.json`, `docs/VIDEO_SCRIPT.md` | `logs/qa.md` |
| Team lead + Claude session | **Watcher** (reviews every push) | `WATCHER.md`, `GUIDE.md`, `docs/`, `tools/`, `.githooks/` | `WATCHER.md` |

Need a change in a file you don't own? Ask its owner (or the team lead). Never edit it yourself; that's how merge conflicts happen.

**Stack (fixed):** Python 3.12 + Starlette + uvicorn, **one process**, all state in memory.
**Host:** Render (Free, Singapore) at `https://night-watch-sh54.onrender.com`, auto-deploys every push to `main`, kept awake by an external pinger on `/health`.
**Rule translation:** Gemini API (key only in env var `GEMINI_API_KEY`) + hand-written fallback parser.

---

## 3. Setup (everyone, once)

Prerequisites: Git, Python 3.12, GitHub access to `Shafin2954/ruetHackathon2k27` (the team lead adds you as a collaborator;
accept the invite from your GitHub email/notifications).

```bash
git clone https://github.com/Shafin2954/ruetHackathon2k27.git
cd ruetHackathon2k27
git config core.hooksPath .githooks        # REQUIRED: turns on the safety hooks
git config user.name  "<your name>"
git config user.email "<your github email>"
pip install -r requirements.txt
```

Gemini key (worker B only, and only if you run the compiler locally): get it **privately** from the team lead, then create a local
file `.env` containing `GEMINI_API_KEY=...`. `.env` is gitignored. **Never paste the key into code, logs, commits, chat
or Discord.** The repo goes public at 22:00 and git history is permanent.

Run the server locally (once worker A's server code is in):

```bash
uvicorn app.main:app --port 8000 --workers 1
```

Replay the practice night and diff every graded field:

```bash
python tools/replay_night.py --base http://localhost:8000 problem/Night_Watch_Night_0.json
python tools/replay_night.py --base http://localhost:8000 --dup problem/Night_Watch_Night_0.json   # + duplicate check
python tools/replay_night.py --base http://localhost:8000 tests/nights/*.json
```

---

## 4. Git rules (these are what keep us from losing time)

1. Everyone commits straight to `main`. **Before every commit:** `git pull --rebase --autostash origin main`. **Push right after.**
2. **Add only your own files** (`git add app/fallback_parser.py logs/worker-b-rules.md`, not `git add -A`).
3. **Every commit must update your log file** (`log.md`, `logs/worker-b-rules.md` or `logs/qa.md`). The hook rejects it otherwise.
4. Commit message: `<area>: <what>`, e.g. `rules: f.out_count_{N}m windows`, `qa: duplicates night`.
5. **Never** `--no-verify`, never `push --force`, never delete remote branches.
6. If a pull hits a conflict in a file you don't own: `git checkout --theirs <file>` is almost always right; if unsure, ask in the team chat.

### What the hooks block (on purpose)

| Hook | Blocks |
|---|---|
| pre-commit | anything after **21:58 BST** · files like `.env`, `*.pem`, `*.key`, credentials JSON · added lines that look like API keys/tokens · commits that don't update a log file · files > 5 MB |
| pre-push | anything after 21:58 · pushes while the repo is **public** before 22:00 · force-pushes / remote deletions |

If the secret scanner flags a false positive, reword the line; don't bypass it.

---

## 5. Logs: write them like the video depends on it (it does)

The explanation video breaks ties, and it's made from the logs. Every commit adds an entry in your log file:

```
### [HH:MM BST] <short title>
- **Goal:** what this step was trying to do
- **Changes:** files/modules touched and what changed (be specific)
- **Decisions:** design choices + WHY; spec interpretation with the § you relied on
- **Spec refs:** e.g. PS §10.2 step 5, RL §1.6 item 3
- **Tests:** commands run and results (paste the replay summary line)
- **Deploy:** deployed? URL + commit hash, or "not deployed"
- **Problems / open questions:** anything unclear, failing or risky
- **Watcher items:** W-ids addressed / disputed (or "none")
- **Next:** the next concrete step
```

Also rewrite the short STATUS block at the top of your log each commit. Never delete old entries; correct them with a new one.

**`WATCHER.md`**: the watcher posts review items there (`W-01`, `W-02`…; BLOCKER / HIGH / NOTE). Read it after every pull.
Answer by id in your log ("Addressed W-07: …" or "Disagree with W-07 because …"). Don't edit `WATCHER.md`.

---

## 6. Role guides

### 6a. Worker B: rules module (teammate 2, Claude Pro)

> **19:02 update:** you were not running by 19:00, so worker A keeps the rules files and writes the hand parser itself.
> **If you join now, work on tests only:** `tests/rules_corpus.json` (many paraphrased rule texts + the exact compiled JSON you
> expect, per Rule Language §1.7 and §2) and `tests/test_rules*.py` (one unit test per keyword-table feature). Run them against
> the existing code, and send every failure to the team lead (who forwards it to worker A). Don't edit any `app/` file.
> The rule compiler now calls OpenAI `gpt-5.4-mini` first (env `OPENAI_API_KEY`); ask the team lead for a key privately if you
> want to run the LLM path locally. The rest of this section describes the original plan.

Your area is worth **~32 marks** (facts/features 18 + rule engine 14). Worker A already shipped engine v1 with a Gemini compiler,
evaluator and features that pass Night 0 locally. **You take over those files and make them robust**; you never touch the server code.

**You own:** `app/compiler.py`, `app/prompt.py`, `app/evaluator.py`, `app/features.py`, `app/keywords.py`, a new
`app/fallback_parser.py`, `tests/test_rules*.py`, `tests/rules_corpus*.json`. Your first commit to `logs/worker-b-rules.md` is the
handover; after it, worker A stops editing these files.

**Frozen interface** (used by `app/engine.py`; don't change these signatures, everything else is yours): `compiler.compile_ruleset`
(async, never raises), `evaluator.run_rules`, `evaluator.facts_read`, `features.HistItem`, `features.FactContext(...).get(name)`,
`keywords.GRADED_FACTS`. Details: `docs/TEAM.md`.

**What to do, in this order:**
1. **`app/fallback_parser.py`**: a deterministic, hand-written English → condition tree parser for the desk's fixed phrasing
   (RL §1.7: "X or more" = gte, "at least X" = gte, "more than X" = gt, "less than X" = lt, "is one of" / "is none of",
   "contains any of these, ignoring case", "it is not the case that …", "is missing or null", "both … and …", "either … or …",
   "all of these:", "any one of these:", outcome words, "and don't check any further rules" / "and keep checking the rest").
   Wire it into `compiler.py` so a rule still compiles when Gemini is down, slow or returns invalid output.
   **Why first:** without Gemini every rule silently never matches. The live server without the key scored 33/40 on Night 0, and the
   TRANSFER lost every rule check. During the 48-hour grading window Gemini outages or quota limits would cost us all the rules marks.
2. **Rule corpus** `tests/rules_corpus.json`: many paraphrased rules with the expected compiled JSON, covering every keyword and
   operator, outcome first/last, nesting, lists (incl. empty), typed values ("the number 1", "the string \"7000\""), unknown concepts.
   Run both Gemini and the fallback against it; fix `prompt.py` where Gemini is wrong.
3. **Feature unit tests** `tests/test_rules_features.py`: one per keyword-table row (window edges `[t−W, t]`, include-current flags,
   missing vs 0, distinct-by-type, Dhaka calendar days, `counterparty.*` built-ins).

**Quick check without a server:** the Night 0 rulesets must compile to exactly the JSON in Rule Language §1.7, and Night 0 seq 6
(TRANSFER) must give `HOLD`, `["ACCOUNT_TAKEOVER"]`, `["R-ATO-03"]` and facts
`{"f.mins_since_sim_swap": 15, "counterparty.is_new": true, "f.out_count_10m": 0, "f.failed_logins_45m": 2}`.
With the server: `uvicorn app.main:app --port 8000 --workers 1`, then `python tools/replay_night.py --base http://127.0.0.1:8000 problem/Night_Watch_Night_0.json`
(use `127.0.0.1`, not `localhost`, on Windows).

**Need a pip package?** Tell the team lead; worker A adds it to `requirements.txt` (`httpx` is already there).

**Kickoff prompt to paste into Claude Code** (inside the cloned repo; on Pro, prefer Sonnet for most of the work to stay inside
usage limits):

```
You are WORKER B (rules) in a live hackathon; it is closing at 22:00 BST. Read in order: GUIDE.md (section 6a is your job), docs/TEAM.md
(your files, the handover rule and the FROZEN interface used by app/engine.py), AGENTS.md (hooks, freeze 21:58, no secrets,
log format), WATCHER.md, docs/SPEC_CHECKLIST.md, then problem/Night_Watch_Rule_Language.pdf in full and Problem Statement
sections 7-10, then the existing code: app/compiler.py, app/prompt.py, app/evaluator.py, app/features.py, app/keywords.py.
You own ONLY those files plus a new app/fallback_parser.py, tests/test_rules*.py and tests/rules_corpus*.json. Log every commit
in logs/worker-b-rules.md (AGENTS.md section 3 format, detailed); your first log commit is the handover from worker A.
Priorities: (1) a deterministic hand-written fallback parser for the desk's fixed phrasing (Rule Language section 1.7), wired
into compiler.py so rules still compile when Gemini fails, times out or returns invalid output; (2) a paraphrase corpus with
expected compiled JSON covering every keyword and operator, run against Gemini and the fallback, fix prompt.py where wrong;
(3) unit tests for every feature in the keyword table (window edges, include-current, missing vs 0, distinct-by-type).
Never change the signatures of compile_ruleset, run_rules, facts_read, HistItem, FactContext.get, GRADED_FACTS. Before every
commit: git pull --rebase --autostash origin main; add only your files; run the Night 0 replay; push right after (every push
redeploys the live server, so push only green code).
```

### 6b. QA / ops (teammate 3)

**Right away (ops):**
1. When the live URL appears in the `log.md` STATUS block, create a free **UptimeRobot** (or cron-job.org) HTTP monitor on
   `<live URL>/health`, every **5 minutes**. Render Free sleeps after 15 idle minutes; a cold start would blow the 8-second limit.
   The monitor must keep running until **12 Dec 22:00**.
2. Every ~30 minutes, open `<live URL>/health` and run the replay against the live URL; post failures in the team chat.

**Main job: scenario test nights.** These catch the cheap marks (ordering, duplicates, validation, ledger) and are an
independent check on both workers. Write them in `tests/nights/`, in the **same format** as `problem/Night_Watch_Night_0.json`:
each delivery has `event`, `wave` (`"seq"` or `"ooo"` with a `block` number), the expected `status` and `body`.
The harness also supports `"raw": "<text>"` (send exactly that body, for MALFORMED_JSON) and `"delay_ms"` (wait before sending,
for gap timeouts and late copies). Work out the expected answers **by hand from the spec**, and note the § you used.
The checklist of nights to write is in `logs/qa.md`. Do the non-rules ones first (ooo + gap, late copy, duplicates, validation, ledger),
since they work even before the rules module lands. Use a plain default ruleset (`"rules": []`) for those.

**From 21:30:** write `docs/VIDEO_SCRIPT.md` (problem → architecture → how rules are compiled → how ordering/ledger work →
results) from the logs, and help record the video.

If you use any AI tool (ChatGPT, Gemini…), tell the team lead so it is listed in `README.md` ("AI assistants used" is mandatory).

---

## 7. Timeline (BST)

| Time | What |
|---|---|
| 18:50 | Skeleton live on Render, URL in `log.md` STATUS. QA sets up the pinger. |
| 19:00 | Worker B coding. **If B isn't running by 19:00, tell the team lead**; worker A takes the rules back. |
| 19:30 | Core: validation, ordering, duplicates, ledger, pipeline (against the stub rules). QA: first scenario nights pushed. |
| 20:30 | Rules module lands; Night 0 passes end to end locally. |
| 21:15 | All scenario nights green, locally and on the live URL. |
| 21:30 | **Feature freeze**: bug fixes only. README complete. Video script ready. |
| 21:45 | Final deploy. Replay on the live URL. `/health` OK. |
| 21:50 | Team lead submits the form: base URL + repo link + video. |
| 21:55 | Last push (logs marked FINAL). |
| 21:58 | Hooks block all commits/pushes. |
| 22:00–22:05 | Team lead makes the repo **public**. |
| until 12 Dec 22:00 | Service must stay up: don't touch Render, don't stop the pinger. |
| 14 Dec 22:00 | Top 40 announced. **No commits or redeploys until then**; any change zeroes the score. |

---

## 8. Hard don'ts (each can zero the team)

- No commit, push or redeploy after 21:58 on 10 Dec, until finalists are announced.
- No secrets in the repo, ever (it goes public).
- Don't change repo visibility, Render settings or the pinger unless you're the one assigned to it.
- Don't share the problem or our code with other teams during the round.
- Don't scale Render to more than one instance or run uvicorn with more than one worker (in-memory state would split).
- Don't add "sensible" fraud checks of our own. The spec says to enforce the rule text exactly, even if it looks wrong.

## 9. Where things are

| Path | What |
|---|---|
| `GUIDE.md` | this guide |
| `AGENTS.md` / `CLAUDE.md` | rules for the AI workers |
| `docs/TEAM.md` | roles, ownership, core↔rules interface |
| `docs/SPEC_CHECKLIST.md` | spec digest, traps, open questions |
| `WATCHER.md` | review items for the workers |
| `log.md`, `logs/*.md` | engineering logs (video source) |
| `problem/` | problem pack (PDFs authoritative, `.txt` for grep, Night 0 JSON) |
| `tools/replay_night.py` | replay a night against any URL and diff every graded field |
| `app/` | the service (rules files = worker B, the rest = worker A; see `docs/TEAM.md`) |
| `tests/nights/` | QA's scenario nights |
