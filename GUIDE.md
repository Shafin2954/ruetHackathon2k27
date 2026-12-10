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
| Team lead + Claude session | **Worker A: core server** | `app/main.py`, top-level `app/*.py`, `app/core/**`, `requirements.txt`, deploy files, `README.md` | `log.md` (also the overall STATUS block) |
| Teammate 2 + Claude Pro | **Worker B: rules module** | `app/rules/**`, `tests/test_rules*.py` | `logs/worker-b-rules.md` |
| Teammate 3 | **QA / ops** | `tests/nights/*.json`, `docs/VIDEO_SCRIPT.md` | `logs/qa.md` |
| Team lead + Claude session | **Watcher** (reviews every push) | `WATCHER.md`, `GUIDE.md`, `docs/`, `tools/`, `.githooks/` | `WATCHER.md` |

Need a change in a file you don't own? Ask its owner (or the team lead). Never edit it yourself; that's how merge conflicts happen.

**Stack (fixed):** Python 3.12 + Starlette + uvicorn, **one process**, all state in memory.
**Host:** Render (Free, Singapore), kept awake by an external pinger on `/health`.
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
2. **Add only your own files** (`git add app/rules/` not `git add -A`).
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

Your module is worth **~32 marks** (facts/features 18 + rule engine 14) and is the hardest part. You work behind a frozen interface,
so you never touch the server code and the server never touches yours.

**The interface** (`app/rules/__init__.py`, already in the repo as a working stub that always returns the default):

```python
compile_ruleset(ruleset: dict) -> CompiledRuleset     # raise CompileError -> server answers 422
empty_ruleset(default: dict) -> CompiledRuleset
CompiledRuleset.fact_names() -> list[str]              # built-ins + f.* features read by ENABLED rules; never event.*
evaluate(rs, event: dict, ctx: FactContext) -> RuleResult
FactContext(history, available_balance, confirmed_fraud_payees)   # built by the server
RuleResult(decision, reason_codes, matched_rules, freeze, facts)
```

Full contract and the split of responsibility: `docs/TEAM.md`. Don't change these names or signatures; add anything else you like
inside `app/rules/`.

**What to build, in this order:**
1. Keyword table as data + every built-in fact and `f.*` feature computed from `event` + `ctx.history`
   (windows `[t−W, t]` inclusive; "current event counts" differs per feature; missing vs 0 differs per feature; Dhaka clock).
2. `evaluate`: rules sorted by (priority, id); disabled rules skipped; `stop`; type-strict operators (booleans are not numbers);
   missing/null/wrong type → leaf false (even for `neq`/`not_in`), `not` flips it; `contains_any` = NFC + lowercase substring;
   multi-rule combination (the spec doesn't say it outright: decide, justify in your log); `facts` for every fact any enabled rule reads.
3. `compile_ruleset`: English → condition tree. Gemini at temperature 0 with the keyword table in the prompt, strict validation of the
   output (unknown names become an always-missing fact, never invented), cache by text, < 5 s or raise `CompileError`.
   Plus a hand-written fallback for the desk's fixed phrasing (RL §1.7: "X or more" = gte, "more than X" = gt, "is one of",
   "it is not the case that", "is missing or null", "and don't check any further rules"…).

**How to test without a server:** the Night 0 rulesets must compile to exactly the JSON shown in Rule Language §1.7, and evaluating
Night 0 seq 6 (TRANSFER) with seqs 1–5 as history must give `HOLD`, `["ACCOUNT_TAKEOVER"]`, `["R-ATO-03"]` and facts
`{"f.mins_since_sim_swap": 15, "counterparty.is_new": true, "f.out_count_10m": 0, "f.failed_logins_45m": 2}`.

**Need a pip package** (e.g. a Gemini SDK)? Tell the team lead, who has worker A add it to `requirements.txt`; `httpx` is already there.

**Kickoff prompt to paste into Claude Code** (run it inside the cloned repo; on Pro, prefer Sonnet for most of the work to
stay inside usage limits):

```
You are WORKER B (rules module) in a live hackathon; it is closing at 22:00 BST. Read in order: GUIDE.md, docs/TEAM.md (your scope, file
ownership and the FROZEN Python interface in app/rules/__init__.py), AGENTS.md (rules: hooks, freeze 21:58, no secrets, log
format), WATCHER.md, docs/SPEC_CHECKLIST.md, then problem/Night_Watch_Rule_Language.pdf in full and Problem Statement sections
7-10. You own ONLY app/rules/** and tests/test_rules*.py, and log every commit in logs/worker-b-rules.md (AGENTS.md section 3
format, detailed). Build: (1) the keyword table + every built-in fact and f.* feature computed from (event, FactContext.history,
available_balance, confirmed_fraud_payees) with exact window/inclusion/missing semantics; (2) evaluate: priority/id order, stop,
type-strict operators, missing -> false, multi-rule combination (justify your choice in the log), facts for all enabled rules;
(3) compile_ruleset: English rule text -> condition tree using Gemini (env GEMINI_API_KEY, temperature 0, strict validation
against the keyword table, cache by text, < 5 s or raise CompileError) with a hand-written parser fallback for the desk's fixed
phrasing. Test without a server: Night 0 rulesets must compile to the JSON in Rule Language section 1.7, and Night 0 seq 6 must
give HOLD, [R-ATO-03] and the exact expected facts. Before every commit: git pull --rebase --autostash origin main; add only
your files; push right after. Ask the team lead if you need a dependency added to requirements.txt.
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
| `app/` | the service (`app/rules/` = worker B, the rest = worker A) |
| `tests/nights/` | QA's scenario nights |
