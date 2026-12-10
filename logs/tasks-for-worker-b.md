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
