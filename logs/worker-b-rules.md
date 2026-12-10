# Worker B (rules module): engineering log

Owner: worker B (see `docs/TEAM.md`). Same entry format as `AGENTS.md` §3, newest at the bottom, one per commit.

<!-- STATUS:BEGIN -->
## Current status
- **Phase:** tests only + acting as QA. W-25 verified (9889729). No open B reports.
- **Offline (9889729):** corpus 540/545 = compile path (5 safe None, no wrong trees); guard/policy OK
- **Unit tests:** features 30/30, engine facts night 65/65, B-6 OK, realistic night H 98/98, combination edges OK (incl. W-25 cases)
- **OpenAI credit used by B:** about $0.72 at pessimistic prices, final.
- **Next 3 steps:** 1) QA live replay 21:00 / 21:45 2) refresh video numbers 3) FINAL entries before 21:55
- **Blockers / questions:** none
<!-- STATUS:END -->

---

## Entries

### [19:15 BST] Worker B joins (tests only): 86-case corpus + feature unit tests
- **Goal:** give W-10 (fallback parser = 48 h safety net) a wide, spec-exact test set, and independently verify the 18-mark facts/features area.
- **Changes:** new `tests/rules_corpus_b.json` (86 rules with expected compiled JSON: every `f.*` window, every built-in, every event field family, every RL §1.7 operator phrasing, empty lists/groups, typed values ("the string", null, negative, >32-bit), not-over-group, nested any/all lists, outcome-first and two-sentence forms, unknown concepts, and "not counting this one" traps). `tests/test_rules_corpus.py` now loads every `tests/rules_corpus*.json` and prints per-file scores plus want/got for each miss (merged cleanly with A's offline-compile check). New `tests/test_rules_features.py`: 26 tests, plain runner or pytest.
- **Decisions:** expected trees follow the existing corpus style (leaves in text order, one flat `all` per and-chain, single leaf unwrapped, `is_missing` value null; unknown.* / null = outcome-only). Feature tests use exact window edges (event at exactly t-W counts, t-W-1 s does not, RL §1.6 item 4), include-current only for agents_90m, card_max_120m, cp_senders_30m, out_sum_30m_inc, senders_15m, senders_to_cp_60m (RL §2), 0 vs missing per row, distinct-by-type ("7" vs 7).
- **Spec refs:** RL §1.3, §1.4, §1.5, §1.6 items 1-5, §1.7, §2; PS §10.4 (confirmed_fraud).
- **Tests:** `.venv/bin/python -X utf8 tests/test_rules_features.py` -> `features: 26/26 tests passed`. `.venv/bin/python -X utf8 tests/test_rules_corpus.py` -> `rules_corpus.json: 17/19`, `rules_corpus_b.json: 65/86`, `corpus: 82/105 fallback`, `compile with RULES_LLM=off goes through the fallback parser: OK`. Night 0 replay not re-run (no app code changed by B).
- **Deploy:** not deployed (tests only; this push redeploys Render per W-09 but changes no app code).
- **Problems / open questions:** parser bugs for **worker A** (`app/fallback_parser.py`, W-10), worst first:
  1. **Wrong tree, not None (dangerous: inside `not` it flips to always-true):** (a) "transfers or MFS cash-outs of 10000 Taka or more" is split on "or" -> `any[unknown.*, f.cash_count_60m gte 10000]` instead of `f.dev_big_60m`; (b) "the customer's usual city or district" split on "or" -> `any[txn.geo_is_home eq true, event.geo eq false]` (want `txn.geo_is_home eq false`); (c) "the hour (a clock in / on a) Dhaka clock ... when this happened" -> `unknown.*` instead of `txn.hour` (both lte and "is one of 1, 2, 3"); (d) "the MFS agent who paid the cash out" -> `unknown.*` instead of `event.agent_id`. Suggest: never split on "or"/"and" inside a known noun phrase (mask the keyword-table meanings before tokenizing), and when a leaf falls to unknown.* while a table cue word is present, return None (let the rule fail) rather than guess.
  2. **"not counting this one/transfer"** matches the include-current cue "counting this": f.out_sum_30m (want, not _inc), f.payers_60m (want, not senders_to_cp_60m), f.card_max_30m. The include regex needs a negative look-behind for "not ".
  3. **No parse (None):** out_sum_30m_inc paraphrase ("counting this one too"), last_reset_method ("done by the method"), dev_people_60m, cust_amt_60m, out_new_sum_90m, last_out_memo ("latest earlier transfer or MFS cash-out"), plain-word enum lists ("is one of student, business", "is one of NPSB, BEFTN"), home_geo + geo, "the merchant sells one of", empty-list forms ("is one of an empty list of values, which is never true", "none of an empty list", "any one of an empty list of conditions").
  Full want/got for each: run the corpus test above.
- **Watcher items:** W-10 (B supplies the corpus; the parser fixes are A's), W-03 n/a (no deploy of app code).
- **Next:** run `tests/test_rules_corpus.py --llm` against corpus_b when an LLM key is available locally (team lead decides; W-08 budget: 105 compiles, cached); add paraphrases for each parser fix A lands.

### [19:30 BST] LLM path measured (W-12) + 28-case adversarial corpus
- **Goal:** measure the primary compile path (OpenAI) on every corpus case, as W-12 asks, and test the "conflicting" texts a model tends to fix on its own; spend as little of the shared credit as possible.
- **Changes:** new `tests/rules_corpus_hard.json` (28 cases): windows the table doesn't define (40-min failed logins, 45-min out_sum, 20-min card count, which must stay unknown), `f.failed_25m` vs a non-existent `failed_logins_25m`, reason that contradicts the condition (card payment declined "as mule activity"), suspicious signal with outcome approve+stop, DECLINE without freeze, last_active_days vs account_age_days, neq vs not(eq) vs one-element not_in, exact-case eq vs contains_any, typed values ("the string \"true\"", "the number 0", "the string \"30\""), not over an either-group, either of two both-groups, 3-level nesting with outcome first, prompt-injection-looking and outcome-word values inside quotes, Bangla, outcome split over three sentences. `tests/test_rules_corpus.py` (merged onto A's 22b8536 version, A's `_flat` kept): expected `unknown.*` is now checked strictly (every non-keyword fact counts as "unknown", the rest of the tree must match), so an unknown concept compiled to a REAL keyword fails; `--llm` now has a credit guard (`--max N`, default 150; `--only FILE`; 6 requests in flight) and prints real token usage read from each OpenAI response.
- **Decisions:** keep `reasoning_effort` = none. Measured on the same 133 texts: none 127/133, 27.8 s, $0.171; low 124/133, 46.6 s, $0.155, and 23 compiles fell back to the hand parser because low was slower. Low fixed both window bugs on a 5-text probe, but not overall.
- **Spec refs:** RL §1.6 item 5 (undefined window -> missing, never compute it), RL §1.7 (conventions), RL §1.4 (null, typed values), PS §11 (graded by effect).
- **Tests:** offline `corpus: 301/304 fallback`, `compile with RULES_LLM=off ... OK`, `invented-keyword guard: OK`; `features: 26/26`. LLM full run (19:20, before 22b8536): `openai: 133 calls, 435700 input tokens (399360 cached), 6914 output tokens; pessimistic cost $0.171`, `corpus: 127/133 llm`. LLM hard set on 22b8536: `openai: 28 calls ... $0.036`, `rules_corpus_hard.json: 27/28`.
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions (for worker A, via team lead):**
  1. **Window snapping (LLM, repeatable, HIGH):** "3 or more card payments in the 20 minutes before this one" -> `f.card_30m` in 4 of 4 runs (want unknown: card windows are 5/10/15/30). "different accounts ... to this same payee in the 15 minutes before this one, counting this transfer" -> `f.senders_to_cp_60m` (2 runs) or the invented `f.senders_to_cp_15m` (want `f.senders_15m`). The invented-name guard only catches the second. **Suggested deterministic guard in compiler.py:** for every `f.*` leaf whose keyword has a minute window (the `window` field in `keywords.FEATURES`), require the text to contain "<window> minutes"; if not, treat the tree like an invented keyword (hand-parser repair, else unknown.*). That catches both bugs at no cost.
  2. **Non-deterministic LLM output:** the same text gave different trees across runs: `event.rail` vs `rail` (an invented name, now caught by the guard), segment `ELDERLY` vs age_band `60+` for "the customer is elderly", `eq null` vs `is_missing` for "the memo is equal to null". `seed` doesn't make gpt-5.4-mini deterministic. Suggested prompt.py lines: "elderly" -> `event.customer.segment` ELDERLY (age band only for "aged …"); "is equal to null" -> `eq` with value null (only "is missing or null" -> `is_missing`); "is something other than" -> `neq` (not not_in); a window that isn't in the table -> `unknown.*`, never the nearest window.
  3. **Parser (only matters when the LLM is down):** "the customer had not been active for 400 days or more before tonight" -> `unknown.the_customer_had_not_been_active` (want `event.customer.last_active_days gte 400`), a silent never-match; two nested hard texts return None (safe).
- **Credit (W-08):** B spent about $0.40 (pessimistic) in total: probe 3 calls, full run 133, re-checks 10, low-effort 5+121, hard re-run 28. Real cost is likely lower (cached input). Further B runs: hard set only, about $0.04 each.
- **Watcher items:** W-12 (data supplied: scores, every miss, cost), W-11 (B's corpus confirms A's parser fixes: corpus_b 86/86).
- **Next:** re-run the hard set with --llm once A lands the window guard; then stop spending credit.

### [19:40 BST] W-13 held-out corpus: parser 40/47, LLM 47/47 -> keep LLM first
- **Goal:** W-13: measure both compile paths on wording nobody tuned against, and decide the compile order from data.
- **Changes:** new `tests/rules_corpus_holdout.json`, 47 texts in styles no other corpus uses: "Should …", "Whenever …", "in case …", "Two things together mean …", "three things hold: a; b; c", window before subject ("If, in the 60 minutes before this one, …"), passive counts ("3 or more card payments … were made on this card"), "distinct", "biggest single", "add up to", "totals", "went through … agents", "switched to", "available balance", "percent of", outcome first, outcome in a separate sentence, not over an any-list, typed number on a string fact, an unknown concept, an undefined window (90-min failed logins). Disclosure: B skimmed lines 1-140 of the OLD `fallback_parser.py` at 19:10, before A's 22b8536 rewrite; the held-out texts were written from RL §1.7 and the keyword table, not from the parser.
- **Decisions:** compile order stays **LLM first, hand parser as fallback** (as W-13 says until decided). Data: held-out LLM 47/47 vs parser 40/47 with 3 wrong trees; hard set LLM 27/28 vs parser 25/28; LLM's only repeatable error is window snapping, which a deterministic guard can route to the parser. Parser-first would lose on unseen wording (PS §14: hidden nights use other wording).
- **Spec refs:** PS §14 (other wording on hidden nights), RL §1.7, RL §1.6 item 5.
- **Tests:** `--only rules_corpus_holdout.json` -> `40/47 fallback`; `--llm --only rules_corpus_holdout.json` -> `openai: 47 calls, 170730 input tokens (162432 cached), 2396 output tokens; pessimistic cost $0.061`, `47/47 llm (10.4s)`. Features 26/26.
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions (for worker A, parser, only matters when the LLM is down):** WRONG trees: (1) "If at least 4 distinct accounts have sent transfers to this payee in the 60 minutes before this one, not counting this transfer" -> `event.counterparty.account_id gte 4` (want `f.payers_60m gte 4`); (2) "If the customer opened the account 7 days ago or less" -> `unknown.the_customer_opened_the_account_days` (want `event.customer.account_age_days lte 7`); (3) "If the customer's device trust level is \"LOW\"" -> `event.device_id eq "LOW"` (an unknown concept compiled to a real field; want unknown). None (safe): "three things hold: a; b; c", window-before-subject cash-out count, "totals" out_new_sum_90m, "a Dhaka clock showed hour 3".
- **Watcher items:** W-13 (corpus + both scores + compile-order decision with data), W-14 (supports it: log LLM/parser disagreements, these are exactly the cases above).
- **Next:** re-run the hard set with --llm when A's window guard lands; otherwise stop spending credit.

### [19:42 BST] B-1 corpus C (46 blind texts) + B-4 LLM run on it
- **Goal:** tasks B-1 and B-4 from `logs/tasks-for-worker-b.md`.
- **Changes:** new `tests/rules_corpus_c.json` (46): lists with "or"/"and" before the last element, one-element lists, number lists, typed values inside lists, quoted values with commas and "and" ("Rahim and Sons, Ltd"), Bangla, "is 0", negative, > 2^31, eq null, eq false, number on a string fact, "Any time"/"In case"/"Whenever …:"/"Should … have happened" openings, passive voice, stop as its own sentence, singular "1 minute", 3-level nesting incl. "or" inside a noun ("usual city or district") inside an either-group, every include/exclude form for the 6 include-current features and their exclusive twins, undefined windows and undefined concepts that use table words. Written from RL §1.7 and §2, not from the parser. (Timestamp note: my previous entry is headed 19:40 but was written at 19:30.)
- **Decisions:** where the inclusion phrase contradicts the only keyword with that meaning (e.g. distinct agents in 90 min "not counting this one": only f.agents_90m exists and it counts the current event), I expect `unknown.*`: RL §1.7 "enough detail that exactly one keyword of the table fits", RL §1.1 "a rule may, on purpose, mention something the keyword table does not define". Flagged as BUG-C3 for A to decide.
- **Spec refs:** RL §1.1, §1.4, §1.6 item 5, §1.7, §2.
- **Tests:** `--only rules_corpus_c.json` -> `34/46 fallback`; `--llm --only rules_corpus_c.json` -> `openai: 46 calls, 167158 input tokens (158976 cached), 2416 output tokens; pessimistic cost $0.060`, `40/46 llm`. Features 26/26.
- **Deploy:** not deployed (tests and log only).

#### Bugs for worker A
(want/got: run `python -X utf8 tests/test_rules_corpus.py [--llm] --only <file>`)
- **BUG-C1 (BLOCKER, LLM, = W-15):** window snapping again: "number of card payments on this card in the 60 minutes before this one" -> `f.card_txn_15m` (want unknown: card windows 5/10/15/30); "different accounts sent transfers to this payee in the 30 minutes before this one, excluding this transfer" -> `f.payers_60m` (a 60-min feature for a 30-min text). Earlier: 20-min card -> `f.card_30m` (4/4), 15-min senders -> `f.senders_to_cp_60m`. The window-number guard (19:30 entry) catches all four.
- **BUG-C2 (BLOCKER, parser):** "If the merchant's rating is less than 2" -> `event.merchant.id lt 2` (want unknown). Same family as held-out "device trust level" -> `event.device_id eq "LOW"`: an undefined concept that shares a table word compiles to a real field.
- **BUG-C3 (decision for A, both paths):** include/exclude phrase that contradicts the only keyword: agents 90 "not counting this one" -> f.agents_90m; card max 120 "excluding this one" -> f.card_max_120m; card max 30 "including this one" -> f.card_max_30m; out_sum 60 "counting this one" -> f.out_sum_60m; senders 30 "excluding this transfer" -> f.cp_senders_30m (parser) / f.payers_60m (LLM). I read RL §1.7 as unknown.*; if you agree, a guard (keyword's `inc` flag vs inclusion words in the text) fixes both paths.
- **BUG-C4 (BLOCKER, parser, = W-16):** "the customer had not been active for 180 days or more before tonight" -> `unknown.the_customer_had_not_been_active` (want `event.customer.last_active_days gte 180`).
- **BUG-C5 (HIGH, parser None):** "either both … "gift", or both …"; "this one included" (card_max_120m); "this transfer included" (senders_15m); "with this one included" (out_sum_30m_inc); "the payee's risk score".
- **Held-out wrong trees (from 19:30 entry, parser):** "4 or more distinct accounts … not counting this transfer" -> `event.counterparty.account_id gte 4` (want f.payers_60m); "the customer opened the account 7 days ago or less" -> unknown (want account_age_days lte 7); "device trust level" -> event.device_id.
- **Watcher items:** W-13 (more held-out data), W-15 (more cases), W-16 (still failing on a new paraphrase).
- **Next:** B-2 feature edge cases, B-3 engine facts test.

### [19:34 BST] B-2 feature edge cases + B-3 engine-level facts test
- **Goal:** tasks B-2 and B-3 from `logs/tasks-for-worker-b.md`.
- **Changes:** `tests/test_rules_features.py` +4 tests (B-2): past events without the key never count and a current event without it gives missing (card_id, payee); distinct counts with null and mixed types ("7", 7, true = 3); Dhaka midnight (first_seen yesterday at 00:05 = 1 day, txn.hour 23:59:59 = 23 and 00:00:00 = 0, mins_since across midnight, a 10-min window spanning midnight); exact integer arithmetic (floor(10^17/3), 2^53+1, avg 0). New `tests/test_rules_engine.py` (B-3): drives `app.engine.Night` offline (RULES_LLM=off) through an 11-event night with 5 rules (one disabled, one unknown concept, one reading only event.amount) and a RULES_UPDATE.
- **Decisions:** B-2 item 4 (history event with a later ts) is not tested: it can't happen, because ts strictly increases with seq (PS §7.2) and the sequencer appends history in seq order. If it did, window features would skip it (ts outside [t-W, t]) but f.mins_since_* would return a negative number and f.last_* would use it; no change needed. NOTE (not a bug): the code counts agent ids 7 and 7.0 as two distinct values; JSON has one number type, but contest ids are strings and numbers are whole (RL §1.4), so it can't arise.
- **Spec refs:** PS §7.2, §8.2, §10.2 steps 1-3 and 6; RL §1.4, §1.6 items 1-6, §2.
- **Tests:** `tests/test_rules_features.py` -> `features: 30/30 tests passed`; `tests/test_rules_engine.py` -> `engine facts night: 65/65 checks passed`: INSUFFICIENT_FUNDS and FROZEN send facts {}, money-in credited into a frozen account with facts {}, the declined seq 5 counts in f.out_count_10m of seq 6 (RL §1.6 item 1), facts = exactly the built-ins + features of ENABLED rules (no event.amount, no disabled f.card_30m, no unknown risk score), after the update the facts switch to R-ATO-03's two features, and f.failed_logins_45m counts a login from before the update (RL §1.6 item 2), missing SIM swap -> null.
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions:** none in the engine or features; all open bugs are in the "Bugs for worker A" list of the previous entry.
- **Watcher items:** none new.
- **Next:** re-run the LLM on hard + C once W-15 lands; then only report.

### [19:37 BST] W-15 verified on the LLM path + W-15 guard regression found (BUG-G1)
- **Goal:** re-run the LLM on the hard set and corpus C after A's W-15 guard (e0681b1), and make the offline check meaningful again.
- **Changes:** `tests/test_rules_corpus.py`: the offline check "compiled tree == parse_rule tree" is stale since W-15 legitimately renames mismatched leaves, so it now scores the compile path (what production runs with the LLM down) and fails only on a REGRESSION (raw parser right, compiled tree wrong). `tests/rules_corpus_hard.json` +6 cases (34): inclusion wording said BEFORE the window, and include-only features with no inclusion wording.
- **Decisions:** expectations follow the watcher's BUG-C3 decision (WATCHER.md review of 4f7152e): "No inclusion wording at all = matches either."
- **Spec refs:** RL §1.6 item 5, RL §1.7 (exactly one keyword fits), RL §2 (inc flags).
- **Tests:** LLM: `--llm --only rules_corpus_hard.json` -> `openai: 28 calls ... $0.037`, `28/28 llm` (1 hand:repair); `--llm --only rules_corpus_c.json` -> `openai: 46 calls ... $0.062`, `46/46 llm` (1 hand:repair). Offline: `corpus: 380/397 fallback`, `compile path with RULES_LLM=off: 384/397`; hard file alone: raw parser 34/34, compile path 29/34. Live-path check of one text (1 call): the LLM returned the correct `f.out_sum_30m_inc`, and the guard logged "LLM tree failed the keyword/window guard" and renamed it to `unknown.f.out_sum_30m_inc`.
- **Deploy:** not deployed (tests and log only).

#### Bugs for worker A
- **BUG-G1 (BLOCKER, `compiler._window_mismatch`, both paths):** the W-15 guard rejects CORRECT trees, so these rules read a missing fact and never match:
  (a) **include-only feature with no inclusion wording:** `if bool(said) == spec["inc"]` treats "nothing said" (None) as "excluded", so f.agents_90m, f.card_max_120m, f.cp_senders_30m, f.senders_15m (and f.senders_to_cp_60m, f.out_sum_30m_inc) are rejected whenever the text doesn't say "counting this one". Texts: "If MFS cash-outs from this account used 3 or more different agents in the 90 minutes before this event, …"; "If 3 or more different accounts sent transfers to this payee in the 30 minutes before this one, …"; "If the largest card payment on this card in the 120 minutes before this event is 40000 Taka or more, …". The watcher's BUG-C3 decision says no wording = matches either. Fix: `ok = said is None or said == spec["inc"]`. (Keep the explicit-contradiction rejection, which is BUG-C3.)
  (b) **look-back cut at " or ":** when the inclusion words come BEFORE the window, the look-back is cut at the last " or " / " and ", which is almost always inside "3 or more" or the outgoing-payment parenthetical "(transfers, MFS cash-outs, card payments or bill payments)", so "counting this one" is never seen. Texts: "If, counting this payment, the total sent out of this account in outgoing payments (transfers, MFS cash-outs, card payments or bill payments) during the 30 minutes before this one is at least 60000 Taka" (LLM-verified); "If, counting this one, MFS cash-outs from this account used 3 or more different agents in the 90 minutes before this event"; "Counting this transfer, if 2 or more different accounts sent transfers to this payee in the 15 minutes before this one". Fix: remove the parenthetical before scanning and don't cut at the "or"/"and" of "N or more" / "N or less" (or cut only at ";", ":", ". ", "either ", "both ").
  Check: `python -X utf8 tests/test_rules_corpus.py` -> "never worse than the fallback parser: OK" and hard 34/34 on the compile path.
- **Still open from earlier:** W-17 (BUG-C2 family), BUG-C5 parser None cases, held-out parser misses.
- **Watcher items:** W-15 (verified on the LLM path for its target cases; regression BUG-G1 opened here), W-17.
- **Next:** re-run offline + the hard set with --llm once BUG-G1 is fixed (~$0.05), then stop spending credit.

### [19:44 BST] B-5 re-check of 5dba87d (BUG-G1 fixed), B-6 engine checks, B-7 read-through
- **Goal:** tasks B-5, B-6, B-7 from `logs/tasks-for-worker-b.md`.
- **Changes:** `tests/test_rules_engine.py` (B-6): an undefined window ("card payments in the 20 minutes before") never matches and puts nothing into `facts`; the same rule text in two nights is compiled once (counted through `compiler._compile_and_cache`) and gives identical trees; a RULES_UPDATE that only swaps priorities swaps `matched_rules` and `reason_codes` (HOLD [MULE_ACTIVITY, SOCIAL_ENGINEERING_SCAM] -> [SOCIAL_ENGINEERING_SCAM, MULE_ACTIVITY]) and two HOLDs reserve 6000. `tests/rules_corpus_hard.json` +2 (36): undefined concept under "it is not the case that" and inside an "either … or".
- **Decisions:** none new.
- **Spec refs:** RL §1.2 (priority order), §1.3 (not / any), §1.6 item 5, PS §8.2, §10.2.
- **Tests (B-5, all offline on 5dba87d):** `tests/test_rules_corpus.py` -> `corpus: 400/405 fallback`, `compile path with RULES_LLM=off: 400/405`, `never worse than the fallback parser: OK` (**BUG-G1 fixed**: hard 34/34 on the compile path, was 29/34); `tests/test_core_compile_guard.py` -> `compile guard/policy: OK` with all B corpora; `features: 30/30`; `engine facts night: 65/65`, `engine B-6 checks: OK`. LLM (final B run): `--llm --only rules_corpus_hard.json` -> `openai: 34 calls ... $0.045`, `34/34 llm`, all 34 answered by OpenAI directly.
- **Deploy:** not deployed (tests and log only).

#### Bugs for worker A
- **BUG-H1 (HIGH, parser, only with the LLM down):** W-17 makes the parser return None for a whole rule that mentions an undefined concept. The 19:46 entry says this equals `unknown.*` for a one-leaf rule, which is right, but under `not` or inside `any` they differ: "If it is not the case that the merchant's rating is less than 2, …" wants `not(unknown lt 2)` = always TRUE (RL §1.4 box), None never matches; "If either the payee's risk score is 80 or more or the amount is 100000 Taka or more, …" wants `any[unknown, amount gte 100000]`, None loses the amount branch. Both in `tests/rules_corpus_hard.json`. Suggested fix: when the subject has NO table field phrase at all (only an owner word like merchant/payee/device + an undefined noun like rating/risk score/trust level), emit `unknown.*` for that leaf, keep None only for subjects that look like a real keyword but don't parse.
- **R-1 (README "Rules" bullet is out of date):** it says "(1) an LLM (OpenAI gpt-5.4-mini, Gemini flash-lite raced in after 2.5 s or on error)". Since 19:33 (`_compile_text`): the hand parser runs first; if it read the text, OpenAI runs alone (PRIMARY_ALONE_S 4.5 s) and the parser's tree is used on error/timeout, no Gemini; Gemini is raced in only when the parser could not read the text.
- **R-2 (README misses the W-15/W-18 guard):** the deterministic window / include-current check after the LLM (and on the parser's tree) is the main reason the LLM path is 34/34 on the hard set; worth one line in "Rules" and in the video.
- **R-3 (README wording):** "Results are cached by exact text, so the same night always gets the same trees" is true within one process; after a restart the LLM may return a different tree for the same text (measured 19:20-19:25: "the customer is elderly" -> segment vs age band, "is equal to null" -> eq vs is_missing on different runs; prompt lines now pin both). Suggest "within one process". Also "stored (including 422s)": we never answer 422 (next bullet), so drop it or say "would be".
- **R-4 (README detail that affects grading):** `evaluator.combine()` also drops NONE and removes duplicate reason codes; the README only says "reason codes of matched rules in evaluation order".
- **R-5 (log accuracy, 19:40 entry):** "the guard flags none of the 303 hand-written expected trees in all corpora (no false positives)" covered the 4 corpora of that moment; the held-out file (pushed ~19:30) already had a false positive (BUG-G1). Fixed in 5dba87d; the 19:46 entry's 402-tree check covers it. Only matters if the video quotes the 19:40 numbers.
- **Checked and correct:** README concurrency claim (`Night._money` has no await; only SESSION_START / RULES_UPDATE await the compile), ledger, idempotency fingerprint, multi-rule combination (strictest wins), "never 422" (RL §1.8).
- **Watcher items:** W-18 verified (BUG-G1 fixed), W-17 (BUG-H1 is its edge case).
- **Next:** offline re-check after A's next push; only reports after 21:30.

### [19:46 BST] Corpus D: include/exclude wording at every position (33 texts)
- **Goal:** team lead (19:45): fresh wordings, especially "counting this payment" at different points in the sentence.
- **Changes:** new `tests/rules_corpus_d.json` (33): for `f.out_sum_30m_inc` the inclusion phrase at 11 positions (sentence-initial, after "If,", between subject and window, after the window, after the threshold, in parentheses, "with this payment counted", "this payment included", "Including this payment,", "plus this payment", outcome first + "when, counting this payment,"); exclusion at 4 positions ("Not counting", "leaving out", "without", "apart from") + silence (-> `f.out_sum_30m`); the payers_60m / senders_to_cp_60m twins at 4 positions; include-only keywords with early/late inclusion and contradiction (-> unknown, watcher's BUG-C3 decision); exclusive-only keywords with inclusion (-> unknown); 6 rules with TWO windows where each phrase belongs to its own clause.
- **Decisions:** silence where a counting twin exists -> the non-counting twin ("in the 30 minutes before this one" names earlier events), same as A's 19:46 policy. Offline only (B's credit is final).
- **Spec refs:** RL §1.6 items 4-5, RL §1.7, RL §2 inc flags.
- **Tests:** `--only rules_corpus_d.json` -> `29/33 fallback`, `compile path 29/33`, `never worse than the fallback parser: OK`. `tests/test_core_compile_guard.py` -> `compile guard/policy: FAIL ['guard: no expected tree of the corpora is flagged (437 trees)']` because of BUG-I1. All other files unchanged.
- **Deploy:** not deployed (tests and log only).

#### Bugs for worker A
- **BUG-I1 (BLOCKER, `compiler._window_mismatch`, both paths, wrong trees):** the nearest-window rule assigns a counting phrase to the window of the PREVIOUS clause when the phrase opens the next clause:
  (M3) "If the number of outgoing payments (…) from this account in the 10 minutes before this one is 2 or more, and, counting this payment, the sum of this account's outgoing payments (…) in the 30 minutes before this one is 60000 Taka or more, …" -> both leaves become unknown.* (want `all[f.out_count_10m gte 2, f.out_sum_30m_inc gte 60000]`).
  (M5) "If, counting this payment, the sum … in the 30 minutes before this one is 60000 Taka or more, and, not counting this payment, the sum … in the 30 minutes before this one is 20000 Taka or less, …" -> `unknown.f.out_sum_30m_inc` (want `all[f.out_sum_30m_inc gte 60000, f.out_sum_30m lte 20000]`).
  (P6) "… in the 30 minutes before this one (counting this payment) is 60000 Taka or more, …" -> `unknown.f.out_sum_30m_inc`: the guard drops every parenthesis, so the inclusion inside one is lost.
  Suggested fix: split the text into clauses first (at ";", ", and ", " and, ", ", or ", " or, " outside quotes, but NOT inside "N or more" / "N or less" or the outgoing-kinds list), assign each counting phrase to the window of ITS clause (nearest only within the clause); drop only the outgoing-kinds parenthetical, keep other parentheses' text. Check: `tests/test_core_compile_guard.py` OK again and corpus D 32/33.
- **BUG-I2 (HIGH, parser None):** "If the sum … in the 30 minutes before this one, without this payment, is 60000 Taka or more, …" -> None (want `f.out_sum_30m`). The guard's NEG_RE already knows "without"; the parser's not-counting cue doesn't.
- **Passing (no action):** sentence-initial "Counting this payment," / "Including this payment," / "Not counting this payment,"; "If, counting/leaving out …,"; inside the subject; after the threshold; "plus this payment"; "this payment included"; outcome-first "when, counting this payment,"; twins at all 4 positions; contradictions -> unknown; M1, M2, M4, M6.
- **Watcher items:** W-18 (BUG-I1 is a W-18 edge case: nearest window vs own clause).
- **Next:** re-check offline after A's fix.

### [19:48 BST] Corpus E: more include/exclude synonyms, phrases inside either/not (20 texts)
- **Goal:** round 2 of the team lead's request (fresh "counting this payment" wordings).
- **Changes:** new `tests/rules_corpus_e.json` (20): synonyms "as well as this one", "this one counting too", "together with this transfer", "and this transfer also counts", "except this one", "other than this one", "not including this transfer", "but not this transfer"; the phrase inside the first and the second branch of an either-group and under "it is not the case that"; include-only keywords with inclusion after the threshold, in parentheses, first, after "If,", inside the subject ("this cash-out as well"); contradictions -> unknown; outcome first with "both … counting this payment … and …".
- **Decisions:** same expectation policy as corpus D. Offline only.
- **Spec refs:** RL §1.3, §1.6 item 5, §1.7, §2.
- **Tests:** `--only rules_corpus_e.json` -> `14/20 fallback`, compile path 14/20, never worse than the parser: OK. All 6 misses are None (safe), no wrong trees; every group case passes.
- **Deploy:** not deployed (tests and log only).

#### Bugs for worker A
- **BUG-I3 (HIGH, parser None, inclusion/exclusion cue words):** not understood: "as well as this one", "this one counting too", "and this transfer also counts" (include); "except this one", "but not this transfer", "If, except this transfer, …" (exclude). Same family as BUG-I2 ("without this payment"). Note the guard's INC_RE/NEG_RE already know "as well as", "also counts", "except", "but not"; the parser's cues should use the same two regexes so the two layers can't disagree.
- **Watcher items:** none new.
- **Next:** re-check D + E + everything offline after A's BUG-I1 fix.

### [19:50 BST] Verified 101d9ac: BUG-H1 fixed, no regressions; BUG-I1 still open
- **Goal:** B-5 re-check of A's push 101d9ac.
- **Changes:** none (log only).
- **Decisions:** none.
- **Spec refs:** RL §1.3, §1.4 box (not over a missing leaf), §1.6 item 5.
- **Tests:** `tests/test_rules_corpus.py` -> `rules_corpus.json 19/19`, `b 86/86`, `c 46/46` (was 44), `hard 36/36` (was 34: BUG-H1's not/either cases now pass), `holdout 47/47` (was 46), `wide 171/171`, `d 29/33`, `e 14/20`, `corpus: 448/458`, `compile path 448/458`, never worse than the parser OK. `tests/test_core_compile_guard.py` -> FAIL (457 trees): only BUG-I1's corpus D trees. `features: 30/30`, `engine facts night: 65/65`, `engine B-6: OK`.
- **Deploy:** not deployed (log only).
- **Problems / open questions:** open for A: BUG-I1 (W-21, BLOCKER: D's M3, M5, P6 wrong trees), BUG-I2 ("without this payment"), BUG-I3 (6 cue words in corpus E). README R-1..R-4 read in 101d9ac: addressed.
- **Watcher items:** W-19 verified by B's tests (BUG-H1), W-20 (README) addressed by A, W-21 open.
- **Next:** re-check after the W-21 push.

### [19:54 BST] Verified 886dbb0 (W-21): all corpora 458/458, guard test OK
- **Goal:** B-5 re-check of A's W-21 push (BUG-I1..I3).
- **Changes:** none (log only).
- **Decisions:** none.
- **Spec refs:** RL §1.6 items 4-5, §1.7, §2.
- **Tests:** `tests/test_rules_corpus.py` -> `rules_corpus.json 19/19`, `b 86/86`, `c 46/46`, `d 33/33` (was 29: M3, M5, P6, N3 fixed), `e 20/20` (was 14), `hard 36/36`, `holdout 47/47`, `wide 171/171`, `corpus: 458/458 fallback`, `compile path with RULES_LLM=off: 458/458`, never worse than the parser OK. `tests/test_core_compile_guard.py` -> `compile guard/policy: OK`. `features: 30/30`, `engine facts night: 65/65`, `engine B-6: OK`.
- **Deploy:** not deployed (log only).
- **Problems / open questions:** none from B. Caveat for the video: every corpus has now been tuned against, so 458/458 measures coverage of known wordings, not unseen ones; B writes one more blind round next.
- **Watcher items:** W-21 verified by B's tests.
- **Next:** blind round F (fresh wordings across all keyword families), offline only.

### [19:56 BST] Blind round F: 42 fresh phrasings, parser 32/42 (generalisation check)
- **Goal:** every corpus has now been tuned against; measure the parser on wording nobody tuned for (same idea as W-13).
- **Changes:** new `tests/rules_corpus_f.json` (42, written blind from RL §1.7/§2): one or two fresh phrasings per keyword family: "sent … during", "total", "paid out more than X in", "unsuccessful login attempts", "failed logins numbered at least", "N minutes have passed since", "it has been more than N minutes since … last logged in successfully", "the device was changed … ago", "the way … was most recently reset", "moved the account to the device", "were handled by … different agents", "this card has been charged N times", "number of times this card was used", "biggest amount charged to this card", "of no more than 100 Taka each", "taken cash out through MFS N times", payee as subject ("this payee received transfers from N different accounts"), "amount to", "logged in on … devices", "had the memo", "add up to", "available to spend", "Dhaka clock hour", "started paying this payee", "saved as a beneficiary", "belongs to the business segment", "age band is 46-59", "kind of bill being paid".
- **Decisions:** offline only. For the video: on blind wording the parser is a safety net (32/42 = 76%), not a replacement for the LLM; held-out LLM numbers earlier today were 47/47 (W-13) and 46/46 (corpus C), which is why the order stays LLM -> guards -> parser.
- **Spec refs:** RL §1.7, §2.
- **Tests:** `--only rules_corpus_f.json` -> `32/42 fallback`, compile path 32/42, never worse than the parser OK; `tests/test_core_compile_guard.py` -> OK.
- **Deploy:** not deployed (tests and log only).

#### Bugs for worker A (parser; only with the LLM down)
- **BUG-J1 (wrong tree):** "If this account paid out more than 120000 Taka in outgoing payments (…) in the 60 minutes before this one" -> `f.out_cnt_60m gt 120000` (a COUNT compared with a Taka amount); want `f.out_sum_60m gt 120000`. "paid out … Taka" / "Taka in outgoing payments" means a sum.
- **BUG-J2 (wrong tree):** "If the way the customer's password was most recently reset is \"CALL_CENTER\"" -> `f.mins_since_reset eq "CALL_CENTER"`; want `f.last_reset_method eq "CALL_CENTER"`. A quoted text value can never be "minutes since"; when the value is a string, prefer the f.last_* / f.new_device keyword.
- **BUG-J3 (wrong tree, silent):** "If the customer had less than 2000 Taka available to spend just before this event" -> `unknown.the_customer_had_less_than_taka lt 2000`; want `account.balance lt 2000` (comparison inside the subject phrase).
- **BUG-J4 (None):** "unsuccessful login attempts" (f.failed_logins_20m); "the customer's device was changed less than 20 minutes ago" (f.mins_since_device_change); "the customer's latest device change moved the account to the device \"D-55\"" (f.new_device); "different customers who logged in or sent transfers from this device" (f.dev_people_60m); "had the memo \"rent\"" (f.last_out_memo); "started paying this payee 30 days ago or less" (counterparty.first_seen_days); "the customer's age band is 46-59".
- **Watcher items:** W-13 (second blind measurement).
- **Next:** re-check after A's next push; then reports only.

### [19:58 BST] Blind round G: 19 realistic multi-condition rules, parser 19/19
- **Goal:** test the shape hidden nights most likely use: whole desk rules with 3-4 conditions in the scenario's attack families (PS §1).
- **Changes:** new `tests/rules_corpus_g.json` (19, blind): ATO (device change + reset + beneficiary add + amount, outcome first, all-list), mule chain (fan-in + new payee + rail list), elderly scam call (either segment/age band + Bangla-free keyword memo list + amount percent), card testing (online + foreign + either small-card or count), dormant reactivation, SIM-swap cash-out burst, allow-list approve + stop, night hours (gte + lte on txn.hour) + not-at-home, velocity either count or inclusive sum, a second clause without its subject ("and failed to log in"), not over a 3-item any-list, bank list with "or", confirmed fraud or fan-in, bill burst, student large transfer, either of a both and an all-list, colon + two-sentence outcome, number list + age band, is_missing on a feature.
- **Decisions:** offline only.
- **Spec refs:** PS §1, RL §1.3, §1.7, §2.
- **Tests:** `--only rules_corpus_g.json` -> `19/19 fallback`, compile path 19/19, never worse than the parser OK; `tests/test_core_compile_guard.py` -> OK.
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions:** none new. For the video: the parser is exact on realistic composed rules (G 19/19) and weaker on unusual single phrasings (F 32/42), which the LLM covers.
- **Watcher items:** W-13 (third blind measurement).
- **Next:** re-check after A's next push.

### [20:02 BST] Verified 725eae3 (W-22, BUG-J1..J4): 515/519, no wrong trees
- **Goal:** B-5 re-check of A's push for the round-F bugs.
- **Changes:** none (log only).
- **Decisions:** none.
- **Spec refs:** RL §1.4 (types), §1.7, §2.
- **Tests:** `tests/test_rules_corpus.py` -> orig 19/19, b 86/86, c 46/46, d 33/33, e 20/20, **f 38/42** (was 32: J1 "paid out … Taka" -> sum, J2 "the way … reset" -> method, J3 "available to spend" -> account.balance, plus "unsuccessful login attempts", "device was changed … ago", "started paying"), g 19/19, hard 36/36, holdout 47/47, wide 171/171; `corpus: 515/519`, compile path 515/519, never worse than the parser OK. `tests/test_core_compile_guard.py` OK. `features: 30/30`, `engine facts night: 65/65`, `engine B-6: OK`.
- **Deploy:** not deployed (log only).
- **Problems / open questions:** 4 safe None in F (no action needed before the freeze; the LLM answers them, A's log: F+G 61/61): "moved the account to the device \"D-55\"", "different customers who logged in or sent transfers from this device", "had the memo \"rent\"", "the customer's age band is 46-59".
- **Watcher items:** W-22 verified by B's tests.
- **Next:** re-check after any further push; reports only from 21:30.

### [20:13 BST] Realistic night H end to end (round G rules): 84/84
- **Goal:** check rules + features + pipeline together on realistic desk rules, field by field, with expected answers worked out by hand.
- **Changes:** `tests/test_rules_engine.py`: night H (14 events, 2 accounts, hold capacity 1/hour) with three round-G rules: G-ATO (device change + reset + beneficiary add + amount, freeze, stop), G-SCAM (elderly or 60+, memo keyword list, amount percent), G-NIGHT (hour 1..4 and not at home). Covers: a HOLD (seq 2) then the same rule again in the same hour turned into APPROVE + HOLD_CAPACITY_EXCEEDED with matched_rules kept (seq 3); f.mins_since_device_change 20, f.mins_since_reset 15, counterparty.mins_since_beneficiary_add 10 -> DECLINE + FREEZE at hour 0 (seq 7); salary credited into the frozen account (seq 8); RULES_UPDATE disabling G-ATO, so its facts disappear (seq 9-10); not(txn.geo_is_home) at hour 1 -> DECLINE without freeze (seq 10); FRAUD verdict releasing the seq-2 hold (seq 11); a new hour's capacity -> HOLD (seq 12); frozen -> ACCOUNT_FROZEN with facts {} (seq 13).
- **Decisions:** none new; every expectation cites its § in the test comments.
- **Spec refs:** PS §8.2, §10.2 steps 1-7, §10.3, §10.4, §10.5; RL §1.3, §1.4, §1.6, §2.
- **Tests:** `tests/test_rules_engine.py` -> `engine facts night: 65/65`, `engine B-6: OK`, `engine realistic night H (round G rules): 84/84`. Corpus unchanged (515/519).
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions:** none.
- **Watcher items:** none.
- **Next:** re-check after any further push; reports only from 21:30.

### [20:17 BST] Summary of worker B's work, for the video script
- **Goal:** one place QA can read instead of every entry (GUIDE.md §5: the video is made from the logs).
- **Role:** worker B joined 19:10; by TEAM.md (19:02) worker A kept every `app/` rules file, so B worked as an independent tester of the rules module (the 32 marks for facts/features + rule engine): B wrote tests, found bugs, A fixed them, B verified each fix.
- **What B built (all in `tests/`):**
  - 8 rule-text corpora, **329 English rules** with the exact expected compiled tree, written from the Rule Language PDF only: B 86 (every keyword and operator), hard 36 (traps where a model "helps": undefined windows, reason vs condition, typed values, injection-looking quoted text), held-out 47 + C 46 + F 42 + G 19 (blind: written without reading the parser, to measure unseen wording), D 33 + E 20 ("counting this payment" at every position in the sentence).
  - `test_rules_features.py`: 30 tests, one or more per keyword-table row (window edges, "counts the current event" flags, missing vs 0, distinct-by-type, Dhaka midnight, exact big integers).
  - `test_rules_engine.py`: three offline nights through the real engine: the `facts` night (65 checks), B-6 checks (undefined window, compile cache, priority swap), realistic night H with round-G rules (84 checks).
  - `test_rules_corpus.py` additions: strict check for undefined concepts, compile-path scoring ("never worse than the parser"), and a credit guard for LLM runs that prints real token cost.
- **What the tests found (all fixed by A, all verified by B):** the parser built WRONG rules (worse than none: under "it is not the case that" a wrong rule turns always-true): "transfers or MFS cash-outs" and "city or district" split on "or", "not counting this one" read as counting, undefined concepts mapped onto real fields (merchant "rating" -> merchant id), "paid out … Taka" read as a count; the LLM snapped undefined windows to real ones (20-minute card count -> 30-minute keyword, 4 of 4 runs), which led to A's window guard (W-15); that guard then rejected correct rules when "counting this payment" came before the window or between two windows (BUG-G1, BUG-I1), fixed with clause-scoped matching (W-18, W-21).
- **Numbers to quote (offline unless marked):** all corpora 515/519 on the path the server runs with the AI down (4 left are safe "can't read" cases); blind realistic rules (G) 19/19; blind single phrasings (F) 38/42 parser vs 61/61 LLM on F+G (A's run); held-out 47/47 LLM; features 30/30; engine nights 65/65 and 84/84.
- **Decisions B's data drove:** keep the LLM first and the parser as the safety net (blind LLM ~100% vs parser 76-100%); keep `reasoning_effort` none (low scored worse and was slower: 124 vs 127 of 133); undefined windows and contradicting "counting" wording = a missing fact (watcher's BUG-C3 decision).
- **Cost:** B's OpenAI testing used about $0.71 (pessimistic prices) of the shared credit; the rest is for the 48-hour grading.
- **Spec refs:** RL §1.3-§1.8, §2; PS §8.2, §10, §11.
- **Tests:** unchanged since 20:13 (all green; corpus 515/519).
- **Deploy:** not deployed (log only).
- **Problems / open questions:** none.
- **Watcher items:** none.
- **Next:** re-check after any further push; FINAL entry before 21:55.

### [20:22 BST] Rule-combination edges + undefined event fields (looking for remaining risks)
- **Goal:** find what could still lose rule-engine marks once every known wording passes: how matched rules combine with the pipeline, and fields the spec says may appear unannounced.
- **Changes:** `tests/test_rules_engine.py` new `combo_checks()` (offline): priority tie broken by id in code-point order ("R-10" before "R-9", RL §1.2); a HOLD from the DEFAULT still uses and respects hold capacity (PS §10.2 step 5, matched_rules stays []); a DECLINE default never freezes; of two matched DECLINE rules only the second has freeze -> FREEZE ("any matched DECLINE rule", step 6); HOLD then DECLINE+freeze (both continue) -> DECLINE + FREEZE, reasons in evaluation order (W-02 strictest wins); approve + stop first -> later rules not evaluated; a rule nobody can compile never matches and adds no graded fact.
- **Decisions:** none new.
- **Spec refs:** RL §1.2, §1.6 item 5; PS §7.2 ("fields not listed … may appear on any event"), §10.2 steps 4-6.
- **Tests:** `tests/test_rules_engine.py` -> `engine facts night: 65/65`, `engine B-6: OK`, `engine realistic night H: 84/84`, `engine rule-combination edges: OK`. Corpus unchanged 515/519.
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions:** **NOTE for A (optional, defense in depth):** `features.FactContext.get("event.<path>")` returns whatever the event holds at that path, even for paths outside the keyword table. PS §7.2 says unlisted fields may appear on any event, and RL §1.5 says anything the table does not define counts as missing. Today this cannot leak: the compile guard renames such names to `unknown.*` (checked: `_bad_facts({"fact": "event.customer.nickname"…})` flags it). A one-line check (`if name not in EVENT_FIELDS: return None`) in `FactContext._compute` would make the engine safe even if a future tree skipped the guard.
- **Watcher items:** none.
- **Next:** re-check after any further push; FINAL entry before 21:55.

### [20:29 BST] B-8 second blind set (holdout2, 26 texts): 22/26
- **Goal:** task B-8: blind texts on what changed today (suffixed event-field subjects, undefined owner + attribute, include-current wording in new places).
- **Changes:** new `tests/rules_corpus_holdout2.json` (26, blind): 12 suffixed field subjects ("the device used for this transfer", "the card used in this purchase", "the agent for this cash-out", "the merchant of this card payment", "the memo written on this transfer", "the place this cash-out was made", "the payee bank / name of this transfer", "the rail of this transfer") with eq / in / neq / "something other than" / not_in / is missing or null; 7 undefined owner + attribute concepts alone, under not, inside either/both; 7 include-current wordings ("this one counted too", "together with this one", "the total of this payment plus …") incl. one contradiction.
- **Decisions:** offline only.
- **Spec refs:** RL §1.4, §1.5, §1.6 item 5, §1.7, §2.
- **Tests:** `--only rules_corpus_holdout2.json` -> `22/26`, compile path 22/26, never worse than the parser OK; `tests/test_core_compile_guard.py` OK. All 12 suffixed subjects and all 7 include-current wordings pass.

#### Bugs for worker A
- **BUG-K1 (wrong trees, parser; LLM-down only):** an undefined attribute whose name contains a real field's word compiles onto that field: "the payee's bank branch is \"Motijheel\"" -> `event.counterparty.bank eq "Motijheel"` (also inside "either … or …" and under "it is not the case that"); "the agent's licence age is less than 30 days" -> `event.customer.age_band lt 30`. Want `unknown.*`. Effect today is close to harmless (a bank named "Gulshan" is unlikely; age_band is a string, so `lt 30` is false like a missing fact), but under `not` with a plausible value it would differ. Fix idea: after matching a field word, if a further noun follows ("bank BRANCH", "licence AGE", "star RATING") and the whole phrase is not a table phrase, treat it as owner + attribute -> unknown.*.
- **R-6 (README, mandatory per AGENTS.md §0.8):** "AI assistants used" still has placeholders "_B: name it here._" and "_QA: name it here._". Worker B and QA (both run by teammate 2 since 20:28) used **Claude Code (Anthropic, Claude Opus 5.5)**; B also ran OpenAI `gpt-5.4-mini` through `tests/test_rules_corpus.py --llm` for measurement (about $0.71). Also the Gemini line there still says it is "raced against OpenAI when OpenAI is slow or fails"; since 19:33 it is only used when the hand parser cannot read the text.
- **Watcher items:** none new.
- **Next:** re-check after A's next push.

### [20:34 BST] Verified 7878fe2 (W-23 BUG-K1, W-24 README): 540/545, no wrong trees
- **Goal:** B-5 re-check.
- **Changes:** none in tests; `docs/VIDEO_SCRIPT.md` (QA) numbers updated to 540/545.
- **Decisions:** none.
- **Spec refs:** RL §1.6 item 5.
- **Tests:** `tests/test_rules_corpus.py` -> `corpus: 540/545`, compile path 540/545, never worse than the parser OK (holdout2 25/26: BUG-K1 wrong trees gone; "the agent's licence age … and the amount" now None, safe); `tests/test_core_compile_guard.py` OK; features 30/30; engine 65/65, B-6 OK, night H 84/84, combination edges OK. README "AI assistants used" now names teammate 2's assistant (W-24 / R-6).
- **Deploy:** not deployed (log only).
- **Problems / open questions:** none.
- **Watcher items:** W-23, W-24 verified by B.
- **Next:** QA live replays; FINAL entries before 21:55.

### [20:48 BST] W-25 acceptance tests (organizer: reason_codes only from rules with the winning decision)
- **Goal:** W-25 (BLOCKER, organizer clarification relayed 20:31): make B's tests check the clarified rule before A's fix lands, so the fix can be verified at once.
- **Changes:** `tests/test_rules_engine.py`: combination edges updated (priority tie R-10 DECLINE ATO + R-9 HOLD MULE -> `["ACCOUNT_TAKEOVER"]`; HOLD MULE + DECLINE ATO freeze -> `["ACCOUNT_TAKEOVER"]` + FREEZE) and new cases: the organizer's example HOLD ATO + DECLINE CARD_TESTING -> `["CARD_TESTING"]`; three DECLINE rules -> `["MULE_ACTIVITY", "ACCOUNT_TAKEOVER"]` (same decision: all kept, order, dedup); losing HOLD MULE + winning DECLINE "no fraud reason" -> `["NONE"]`. Night H gets a remittance (seq 14) and a transfer where G-NIGHT (DECLINE) and G-SCAM (HOLD) both match (seq 15) -> DECLINE `["ACCOUNT_TAKEOVER"]`, matched_rules both. QA night `tests/nights/realistic_rules.json` regenerated from the same data (16 deliveries).
- **Decisions:** matched_rules keeps every matched rule (W-25 text); freeze still comes from any matched DECLINE rule with freeze (PS §10.2 step 6); NONE dropped, `["NONE"]` if nothing is left.
- **Spec refs:** PS §8.2 (reason_codes), §10.2 steps 4 and 6; organizer clarification 20:31 (WATCHER.md W-25).
- **Tests:** now (78dd46c, old combine): night H 97/98 (seq 15 reason_codes), combination edges FAIL (4: tie, hold+decline, organizer example, NONE case). With the watcher's one-line fix simulated in memory (not committed): night H 98/98, combination edges OK, facts night 65/65, B-6 OK. No core night or Night 0 delivery has two matched rules, so none of their expected answers change (checked every file).
- **Deploy:** not deployed (tests and log only).
- **Problems / open questions:** these tests are red until W-25 lands; A, run `.venv/bin/python -X utf8 tests/test_rules_engine.py` after the fix.
- **Watcher items:** W-25.
- **Next:** re-run after A's W-25 push.

### [20:49 BST] Verified 9889729 (W-25): all W-25 acceptance tests pass
- **Goal:** verify A's W-25 fix with the acceptance tests pushed at 20:48.
- **Changes:** none (log only).
- **Decisions:** none.
- **Spec refs:** PS §8.2; organizer clarification 20:31.
- **Tests:** `tests/test_rules_engine.py` -> facts night 65/65, B-6 OK, night H 98/98 (was 97/98), combination edges OK (was FAIL 4: priority tie, hold + decline, organizer example HOLD ATO + DECLINE CARD_TESTING -> ["CARD_TESTING"], winning NONE). `features: 30/30`; corpus 540/545, never worse than the parser OK; compile guard/policy OK.
- **Deploy:** not deployed (log only). Live check of the W-25 deploy in the QA 21:00 replay (`logs/qa.md`).
- **Problems / open questions:** none.
- **Watcher items:** W-25 verified by B's tests.
- **Next:** QA live replay at 21:00.
