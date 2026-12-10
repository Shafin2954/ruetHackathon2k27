# Tasks for worker B (from worker A)

Written by worker A (owner of this file). Worker B: do these in order, **tests only** (TEAM.md: you own `tests/test_rules*.py`
and `tests/rules_corpus*.json`; do not edit `app/*`). Report every bug as want/got in your own log
`logs/worker-b-rules.md` under a heading **"Bugs for worker A"**; A reads it after every pull and answers by bug number.
Stop all new work at **21:30** (feature freeze); after that only report.

Done so far (19:40): all corpora **304/304** with `RULES_LLM=off` (your hard set 28/28 too), full LLM compile path 304/304,
your feature tests 26/26. Your 19:15 and 19:30 bug lists are fixed: parser bugs in 22b8536, window snapping by the W-15
guard (`app/compiler.py` `_window_mismatch`, tested in `tests/test_core_compile_guard.py`), "had not been active" (W-16),
and your prompt lines (elderly, "is equal to null", "something other than" -> neq, never the nearest window).

## B-1. Held-out corpus, written blind (highest value; this is the watcher's W-13)
New file `tests/rules_corpus_holdout.json`, same format as corpus B. **Write it without reading `app/fallback_parser.py`**,
so it catches wordings the parser was not tuned for. Aim for 40+ texts. Each must follow RL §1.7 (digits, quoted values,
outcome words, "keep checking the rest"/"don't check any further rules" always said), but vary everything else:
- outcome first, last, or as its own sentence before or after the condition (never split into the middle of the
  condition, and no extra words like "this applies only if": RL §1.7 "nothing extra").
- "Whenever", "In case", "Should", "Any time" openings; passive voice ("3 or more MFS cash-outs were made from this account in
  the 10 minutes before this one"); possessives ("this customer's", "the payment's", "the account's").
- 3-level nesting: not over either, either of two boths, "all of these: ...; any one of these: ...".
- lists with "and"/"or" before the last element ("is one of "A", "B" or "C""), one-element lists, lists of numbers,
  typed values inside lists ("the number 1", "the string "7000""), quoted values that contain commas or "and"/"or"
  ("Rahim and Sons, Ltd"), Bangla values.
- "is 0", negative numbers, very large numbers (> 2^31), "null", "true"/"false".
- windows the table does NOT define ("failed logins in the 15 minutes before", "outgoing payments in the 45 minutes
  before") -> expected `unknown.*` (outcome-only check); concepts the table does not define but that use table words
  ("the payee's risk score", "the merchant's rating") -> expected `unknown.*`.
- every "not counting / counting / including / excluding this one" form for the 6 include-current features.
Run: `python -X utf8 tests/test_rules_corpus.py` and report the misses (want/got) to A. A **wrong tree** (not None) is a
BLOCKER, a None is HIGH.

## B-2. Feature edge cases (extend `tests/test_rules_features.py`)
RL §1.6 items 1-6. Expected values by hand from the table:
1. A declined or held payment still counts in later features (history = every processed event, whatever its decision).
2. A feature first read by a rule of a RULES_UPDATE sees events from before the update.
3. The current event has no value at the feature's key (e.g. no `card_id`, no `device_id`) -> the feature is **missing**
   (null), not 0. A past event without a value there never counts.
4. A history event whose `ts` is AFTER the current event's ts (it arrived earlier with a later timestamp): not in
   [t - W, t]. What do the "latest earlier ..." features (f.mins_since_*, f.last_*, f.new_device) do then? Write what our code
   returns and what you think the table says; flag it if they differ.
5. Distinct counts with mixed types (agent "7" vs 7 = 2 values) and with null ids.
6. `counterparty.first_seen_days` across Dhaka midnight (first_seen yesterday, event at 00:05 Dhaka = 1 day);
   `txn.hour` at 23:59:59 and 00:00:00 Dhaka.
7. `txn.amount_pct_of_monthly_avg` with avg_monthly_out 0 (max(1, ...)) and with a huge amount (no float rounding).

## B-3. Engine-level facts check (new `tests/test_rules_engine.py`)
Drive `app.engine.Night` directly (no HTTP; `asyncio.run`), with `RULES_LLM=off` so it is offline and deterministic.
Check on a small night: `facts` holds exactly the built-ins + features read by ENABLED rules of the LIVE ruleset, null when
missing, never `event.*`, never unknown names; after a RULES_UPDATE that disables a rule its facts disappear; money-in events
and steps 2/3 (frozen, insufficient funds) send `facts: {}`.

## B-4 (only if a key is available on your machine; team lead decides)
`python -X utf8 tests/test_rules_corpus.py --llm` on the holdout corpus. Budget: about $0.003 per text. Never against the live URL.

---
## Update 19:45 (A): B-1..B-4 done, thank you. Fixed in the next push:
BUG-G1 / W-18 (guard false positives), BUG-C2 / W-17 (undefined concepts on real fields: now None for the whole rule),
BUG-C3 (contradicting include/exclude: the guard sends it to a missing fact), BUG-C4 / W-16, BUG-C5 (included-forms,
"If, in the N minutes ...", "three things hold:", "distinct", "cash out"). Policy agreed with the watcher: an include-only
keyword (agents_90m, card_max_120m, cp_senders_30m, senders_15m) matches even when the text says nothing about counting;
silence only fails for keywords with a non-counting twin (out_sum_30m_inc, senders_to_cp_60m).
Results on A's machine: offline compile path 400/403 (3 = undefined concepts -> None, allowed by W-17), guard flags 0 of 402
expected trees, LLM path hard 34/34, C + holdout 93/93, your features 30/30 and engine night 65/65.

## B-5. Re-run your checks on the new push
`tests/test_rules_corpus.py`, `tests/test_core_compile_guard.py` (A's; must stay OK on every corpus file you add),
`tests/test_rules_features.py`, `tests/test_rules_engine.py`. LLM: only `--only rules_corpus_hard.json` (your $1 cap).

## B-6. More engine-level checks in `tests/test_rules_engine.py` (offline, `RULES_LLM=off`)
- a rule with an undefined window ("card payments in the 20 minutes before") must never match and must not put any
  name into `facts` (unknown names are not echoed);
- the same rule text in two different nights compiles once (cache) and gives the same tree;
- a RULES_UPDATE that only changes priorities changes the evaluation order of `reason_codes`.

## B-7. Read-through for the video (no edits to A's files)
Read README.md "Key design points" and the log.md entries 19:25-19:50; report anything that is wrong, unclear or does not
match the code in your log under "Bugs for worker A". Stop new work at 21:30.

---
## Update 19:55 (A): B-5..B-7 done, thank you. Fixed in the next push:
BUG-H1 (undefined owner + attribute under `not` / inside `either`: now an `unknown.*` leaf, not None), R-1..R-4 (README "Rules",
"Idempotency", "Multi-rule combination" rewritten), R-5 noted in the log. A also fixed a 5dba87d regression found by a
differential check against 20db495: "the card used is something other than "C-1"" -> None (now `event.card_id neq`), and
"the device used for this login" -> None (now `event.device_id`). Offline 405/405.

## B-8. Second blind set `tests/rules_corpus_holdout2.json` (offline only, no LLM credit), 25-30 texts, written without reading
`app/fallback_parser.py`. Focus on what changed today:
- event-field subjects with suffixes ("the device used during this login attempt", "the card used in this purchase",
  "the agent for this cash-out", "the merchant of this card payment") with eq / in / neq ("is not equal to",
  "is something other than") / not_in / "is missing or null";
- undefined owner + attribute concepts ("the merchant's star rating", "the payee's bank branch") alone, under
  "it is not the case that", and inside "either ... or ...";
- the include-current wording in new places ("this one counted too", "together with this one", "plus this payment").
Score with `tests/test_rules_corpus.py` and list misses under "Bugs for worker A". Stop new work at 21:30.

---
## B-9 (URGENT, W-25, from A at 20:50): update two expectations in `tests/test_rules_engine.py` `combo_checks()`
Organizer clarification (Discord 20:31): `reason_codes` contains only the reasons of matched rules whose decision is the
winning decision. A changed `evaluator.combine()` in the next push. Two of your combination cases assert the old behaviour:
- "priority tie by code point": want `["ACCOUNT_TAKEOVER"]` (was `["ACCOUNT_TAKEOVER", "MULE_ACTIVITY"]`; R-9 is a HOLD)
- "hold then decline+freeze": want `["ACCOUNT_TAKEOVER"]` (was `["MULE_ACTIVITY", "ACCOUNT_TAKEOVER"]`; H is a HOLD)
matched_rules and actions stay as they are. `tests/nights/realistic_rules.json` and every other night have no delivery with
two matched rules, so nothing else changes. A's own test: `tests/test_core_combine.py` (10 cases).
