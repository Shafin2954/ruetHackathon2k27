# Night Watch: explanation video script

Owner: QA (written by teammate 2 acting as QA, see `logs/qa.md`). Source: `log.md`, `logs/worker-b-rules.md`,
`logs/qa.md`, `README.md`, `WATCHER.md`. Target length: **about 5 minutes** (~800 spoken words at ~160 words/min; trim §5 first if a limit applies). PS §11.2 / §13: the video
is used only to break ties, so it should be clear and honest rather than flashy.

**Before recording (21:45):** re-run the live replay and update every number marked ⟳. Check the *Participant Guidelines*
for any length / format / upload rule (it is not in the problem pack). Speakers: **Lead** (team lead, ran worker A and the
watcher) and **T2** (teammate 2, worker B + QA). Every member must be able to explain the code (AGENTS.md §0.8).

---

## 1. The problem (0:00–0:35) · Lead
**Screen:** title slide → problem statement §1–§3.

> "Night Watch is a real-time fraud-rule engine for a bank. A grader streams simulated nights of banking events to our
> API. For every event we return exactly one correct decision within 8 seconds. Three things make it hard: the bank's
> fraud rules arrive as plain English and change mid-night; money is real, so balances must never go wrong under bursts of
> concurrent requests; and the network is messy: events arrive late, twice, out of order, or never."

## 2. Architecture (0:35–1:35) · Lead
**Screen:** the ASCII diagram in `README.md` → `app/` folder.

> "It's one Python 3.12 service, Starlette on uvicorn with a single worker, deployed on Render in Singapore. All state is
> in memory, one object per night, so nights never share anything.
> A request goes through three layers. First, validation: every malformed request gets its exact 400 code. Second, a
> sequencer per night: it buffers events by sequence number and processes them strictly in order. A missing event is given
> up after the night's gap timeout, 1.5 seconds, and a late copy then gets 409 STALE_SEQ. Duplicates get exactly the stored
> first answer; the same number with a different payload gets 409 PAYLOAD_MISMATCH. Third, the bank pipeline, the seven
> steps of section 10.2: money in, frozen, funds, rules, hold capacity, freeze, then apply the money.
> Concurrency needs no locks: everything runs on one event loop and the money steps never pause, so a rush of 30
> requests on one account can't double-spend. Our rush test approves exactly 10 out of 30 and declines the rest."

## 3. Turning English into rules (1:35–3:05) · T2 (rules) + Lead
**Screen:** a rule text from Night 0 → its compiled JSON (Rule Language §1.7) → `app/compiler.py`.

> **T2:** "The hardest part is the rules. Each rule is a sentence like: *if the customer's SIM was swapped 60 minutes ago or
> less and it's a transfer to a new payee, decline it as an account takeover and freeze the account.* The outcome words are
> fixed by the desk's conventions, so we read decision, reason, freeze and stop with regular expressions. The condition goes
> through layers.
> First, our hand-written parser, which knows every phrasing convention in the rulebook. Then OpenAI gpt-5.4-mini, given the
> keyword table, with its output strictly validated; the model's answer is used when it passes the guards, otherwise the
> parser's. After the model come deterministic guards: a made-up keyword name, or a
> time window the text never mentions, for example a 20-minute card window that the model 'snapped' to 30 minutes, is
> rejected and the parser's answer is used instead. If nothing understands a rule, it simply never matches. We never answer
> 422, because the rulebook says the expected answer is always an ACK.
> Compiled rules are cached by exact text, and compiling starts the moment a rule update arrives, so we stay far below
> 8 seconds."
>
> **Lead:** "Then every rule is evaluated in priority order, with exact operator semantics: a missing fact makes a
> comparison false, even 'not equal', so 'it is not the case that' turns it true, exactly as section 1.4 says. The 49
> features and 8 built-in facts are computed from the night's full history, so a rule added mid-night still sees earlier events."

## 4. Money and decisions (3:05–3:40) · Lead
**Screen:** `app/engine.py` `_money()`.

> "HOLD reserves money until an analyst decides: FRAUD releases it, LEGIT captures it. Analysts can take only so many holds
> per Dhaka-clock hour; beyond that a HOLD becomes APPROVE with HOLD_CAPACITY_EXCEEDED. A decline rule with freeze freezes
> the account for the rest of the night, but salary still comes in. When several rules match, the strictest decision wins.
> The rulebook doesn't state that explicitly, so it's one switchable function."

## 5. How we tested (3:40–4:30) · T2
**Screen:** `tests/` folder → a corpus entry → replay output.

> "We split the work: one agent built the service, a second agent, the watcher, reviewed every push, and I tested the
> rules module and did QA. The team has 545 English test sentences with their exact expected answers, 355 of them mine, including blind sets written
> without looking at the parser, traps where an AI tends to 'help', and the same phrase like 'counting this payment' at
> every position in a sentence. They found real bugs: the parser splitting 'city or district' on the word 'or', the model
> snapping time windows, and a guard that rejected correct rules. All were fixed and re-verified.
> We replay whole nights against the live URL with a harness that diffs every graded field and resends every event to
> check duplicates."

## 6. Results and honest limits (4:30–5:10) · Lead
**Screen:** replay summary lines.

> "Results: the practice night is 40 out of 40 on the live service ⟳; our five scenario nights, covering ordering, ledger,
> rush, isolation and realistic rules, are 100% live ⟳; without any AI the rule compiler gets 540 of 545 test sentences ⟳;
> with the AI, 61 of 61 on our blind sets. Total AI cost for testing was under two and a half dollars.
> Limits: the free host keeps state in memory, so a restart during grading would lose open nights; we stopped all deploys
> after 21:58 to avoid that. And the hand parser alone is a safety net, not a replacement: on unusual blind wording it gets
> about 85 to 90 percent, which is why the AI stays first."

---

## Numbers (source of truth for the video, refresh ⟳ at 21:45)
| What | Value | Source |
|---|---|---|
| Live replay, `--dup`, 20:28 | P-03 40/40, CORE-ISO 77/77, CORE-LEDGER 116/116, CORE-ORDER 85/85, CORE-RUSH 190/190, QA-REALISTIC-RULES 101/101; duplicates identical; max latency 2.2 s ⟳ | `logs/qa.md` |
| Rush of 30 on one account | exactly 10 approved, no double spend | `WATCHER.md` review of 7ace624 |
| Rule sentences, no AI (offline) | 540/545 (no-AI compile path; the 5 misses are safe "can't read" cases, no wrong rules) ⟳ | `logs/worker-b-rules.md` |
| Rule sentences, AI path | blind F+G 61/61; held-out 47/47; corpus C 46/46; hard 34/34 | `log.md`, `logs/worker-b-rules.md` |
| Feature / engine tests | features 30/30; engine nights 65/65 and 84/84; rule-combination edges OK | `logs/worker-b-rules.md` |
| AI cost for testing | about $1.60 (A) + $0.72 (B), pessimistic prices | `log.md`, `logs/worker-b-rules.md` |

## Shot list
1. Title + team names. 2. Problem statement §3 table. 3. README architecture diagram. 4. Night 0 rule text → compiled JSON
(RL §1.7). 5. `app/compiler.py` compile order. 6. `app/engine.py` `_money()`. 7. `tests/rules_corpus_hard.json` one trap.
8. Terminal: `python tools/replay_night.py --base https://night-watch-sh54.onrender.com --dup problem/Night_Watch_Night_0.json tests/core_nights/*.json tests/nights/*.json`.
9. Closing slide: live URL + repo.
