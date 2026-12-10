# Spec checklist and traps (watcher's digest)

PS = Problem Statement PDF, RL = Rule Language PDF. **The PDFs win** over this file if they disagree.
Worker: tick `[x]` when an item is implemented **and** covered by a replay test. Scoring weights are in brackets.

## Scoring dimensions (PS §11)
Facts & features 18 · Rule engine 14 · Concurrency 12 · Out-of-order 12 · Consequences/Taka 12 · Ledger 10 · Idempotency 9 · Validation 7 · Isolation 6.
Each graded field is a check: HTTP status/error code, `decision`, `reason_codes`, `matched_rules`, `actions`, `balance_after`, each value in `facts`.
`explanation` is required on money events but **not scored**. You are graded against *your own* night path (a mistake is not re-counted).

## HTTP / API (PS §5, §8)
- [ ] `GET /health` → 200 `{"status":"ok"}`; grader waits up to 90 s before the first night.
- [ ] `POST /decide` for all types. 8 s timeout per request (timeout = all checks fail, event has no money effect).
- [ ] Non-money event response is exactly `{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}`.
- [ ] Money response: `decision`, `reason_codes`, `matched_rules`, `actions`, `balance_after`, `facts`, `explanation`.
- [ ] Money-in (SALARY_CREDIT, REMITTANCE_IN) → APPROVE `["NONE"]`, always credited (even frozen), no rules, no facts needed.
- [ ] Money-out = TRANSFER, MFS_CASHOUT, CARD_TXN, BILL_PAY (every other type that carries an amount).

## Validation errors (PS §8.4): 400 changes no state, is not stored, does not take the seq's turn
- [ ] 400 MALFORMED_JSON: body not JSON or not an object.
- [ ] 400 MISSING_FIELD: required field absent **or null** (memo is optional and may be null; `counterparty.first_seen` key required but may be null).
- [ ] 400 INVALID_FIELD: wrong type, non-integer/non-positive amount (booleans are not integers!), unknown rail/enum, malformed timestamp (`YYYY-MM-DDTHH:MM:SS+06:00`).
- [ ] 400 UNKNOWN_TYPE · 400 UNKNOWN_SESSION (no SESSION_START seen) · 400 UNKNOWN_ACCOUNT (money event account, or INTERNAL counterparty, not in config.accounts).
- [ ] 409 PAYLOAD_MISMATCH: known seq, different payload. Decide (and log) whether `received_at` is part of the comparison: the spec says duplicates have the "same payload" and nothing uses `received_at`.
- [ ] 409 STALE_SEQ: arrives after the night moved past its seq without it (slot given up). Late copies come ≥4 s after the slot was given up.
- [ ] 422 COMPILATION_FAILED only on SESSION_START / RULES_UPDATE; it **takes** the seq's turn; a duplicate gets the same 422. Failed SESSION_START → night exists with no rules (default applies). Failed RULES_UPDATE → previous ruleset stays.
- [ ] Each invalid test event has exactly one problem. Define a fixed check order anyway and log it.

## Ordering, idempotency, concurrency (PS §6, §6.2)
- [ ] seq 1 = SESSION_START (sent alone, waits for ACK), seq N = SESSION_END. `ts` strictly increases with seq.
- [ ] Process strictly in seq order per session. If seq k arrives while k-1… are missing, hold k's HTTP request (buffer) until the gap fills or `gap_timeout_ms` (1500) passes; then give up missing seqs and continue. Out-of-order waves stagger ≤100 ms.
- [ ] Duplicate (same seq, same payload) → replay **exactly** the first stored response (even if rules changed since), including for 422.
- [ ] Duplicate of a buffered-but-not-yet-processed seq → wait and return the same response.
- [ ] Several nights at once; rushes of ~30 simultaneous requests on the same account: no double spending (per-session lock / serial queue).
- [ ] Single process. No multiple uvicorn/gunicorn workers, no autoscaling replicas.

## Ledger and pipeline (PS §10)
- [ ] Available balance = opening + credits − approved debits − open holds.
- [ ] Pipeline for money events, first producing step wins, but 5–7 always follow 4:
  1 money-in → credit, APPROVE ["NONE"] · 2 frozen → DECLINE ["ACCOUNT_FROZEN"] · 3 available < amount → DECLINE ["INSUFFICIENT_FUNDS"] ·
  4 rules · 5 HOLD and hour capacity used up → APPROVE ["HOLD_CAPACITY_EXCEEDED"], matched_rules unchanged ·
  6 final DECLINE and any matched DECLINE rule has freeze → actions [FREEZE], account frozen for the rest of the night ·
  7 apply money, set balance_after, store response.
- [ ] Steps 2/3 responses: matched_rules [], actions [], stored like any other.
- [ ] HOLD reserves (lowers available). DECLINE changes nothing. APPROVE debits.
- [ ] Approved INTERNAL transfer credits the receiving A- account immediately; held one credits only on LEGIT verdict.
- [ ] Hold capacity: at most `hold_capacity_per_hour` final HOLDs per Dhaka-clock hour **of the event's ts**; capacity never comes back within the hour.
- [ ] ANALYST_VERDICT (non-money, ACK): if ref event's stored decision is HOLD and still open: FRAUD → release, LEGIT → capture (+ credit INTERNAL receiver). Otherwise no money effect.
- [ ] FRAUD verdict on a TRANSFER marks its payee `counterparty.confirmed_fraud = true` for every later transfer to that payee, whatever we decided.

## Rules (RL §1)
- [ ] Ruleset: version, default{decision,reason}, rules[{id, priority, enabled, text}]. Order: priority asc, ties by id (codepoint asc). Disabled rules skipped entirely.
- [ ] Compiled rule: when (fact/op/value | all | any | not), then{decision, reason, freeze}, stop. Max nesting 5.
- [ ] stop: if the rule matches, no later rule is evaluated.
- [ ] No match → default decision/reason. `reason_codes` from matched rules, `["NONE"]` when nothing to report.
- [ ] Operators: eq/neq (same JSON type), gt/gte/lt/lte (numbers only, bool is NOT a number), in/not_in (array; type-strict), contains_any (NFC + lowercase both sides, substring; non-string fact → false; "" element matches any present string), is_missing.
- [ ] Missing/null/wrong-type fact → leaf is **false** for every op except is_missing (including neq, not_in); `not` flips it to true.
- [ ] Unknown concepts in a text (not in keyword table) → a fact that is always missing. Never compute it yourself.
- [ ] Integers may exceed 32 bits.
- [ ] Desk conventions (RL §1.7): numbers in digits; quoted open text exact; boundaries: "X or more"/"at least X" = gte, "X or less"/"no more than X" = lte, "more than X" = gt, "less than X" = lt; "is not equal to" = neq; "it is not the case that …" = not; "is missing or null" = is_missing; "contains any of these, ignoring case" = contains_any; outcome words fixed (approve/hold/decline, reason phrases, "freeze the account", "don't check any further rules" / "keep checking the rest").

## Facts and features (RL §1.5, §1.6, §2): 18 marks, the biggest bucket
- [ ] `facts` on every response that reached the rule engine = every built-in fact + feature read by **any enabled rule of the live ruleset** (not just evaluated ones), null when missing. Do **not** echo `event.*`.
- [ ] Built-ins: account.balance (available just before), txn.hour (Dhaka hour of ts), txn.geo_is_home, txn.amount_pct_of_monthly_avg = floor(amount*100/max(1,avg_monthly_out)), counterparty.is_new, counterparty.first_seen_days (Dhaka calendar days), counterparty.confirmed_fraud, counterparty.mins_since_beneficiary_add.
- [ ] History = every valid, non-duplicate event already processed in this night, in seq order, whatever decision it got (includes declined events and non-money events).
- [ ] Window "[t−W, t]" inclusive both ends; "minutes since" = floor.
- [ ] Watch "current event also counts" vs "does not count" per feature (e.g. f.senders_15m and f.senders_to_cp_60m and f.agents_90m and f.card_max_120m and f.out_sum_30m_inc INCLUDE the current event; f.payers_60m does NOT).
- [ ] Parametrized windows only: f.failed_logins_{20,30,45,60}m, f.out_count_{10,15,20,25,30}m, f.out_sum_{15,30,60,90}m. Any other window → missing.
- [ ] "Distinct values" features: values of different JSON types differ.
- [ ] Features only computed for events that reach step 4.
- [ ] A new rule's feature sees history from before the RULES_UPDATE.

## Open questions (decide, justify in log.md, keep each choice in ONE function)
1. **Several matched non-stop rules with different decisions.** The text never states the combination. PS §10.2 step 6 ("any matched DECLINE rule") implies a final decision built from several matches. Most defensible: strictest wins (DECLINE > HOLD > APPROVE); reason_codes = reasons of matched rules in evaluation order (drop NONE, dedupe?), `["NONE"]` if empty. Verify against Night 0 and log the reasoning.
2. Is `received_at` part of the payload comparison for PAYLOAD_MISMATCH?
3. Gap timer start: from when the first later seq arrived (the gap was noticed)? Log the choice.
4. Validation check order when several things could be wrong (tests promise one problem per invalid event).
5. ANALYST_VERDICT referencing a transfer that was never processed: is the payee still marked fraud? (We don't know its payee.)
