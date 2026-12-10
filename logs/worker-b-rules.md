# Worker B (rules module): engineering log

Owner: worker B (see `docs/TEAM.md`). Same entry format as `AGENTS.md` §3, newest at the bottom, one per commit.

<!-- STATUS:BEGIN -->
## Current status
- **Phase:** B joined 19:10, **tests only** (TEAM.md 19:02: A keeps every rules file; this log commit is NOT the handover)
- **Unit tests:** `tests/test_rules_features.py` 26/26 pass (every keyword-table row + operator semantics + stop/default)
- **Corpus (fallback, RULES_LLM=off):** `rules_corpus.json` 17/19, new `rules_corpus_b.json` 65/86, total 82/105; offline compile path OK
- **Working:** feature calculator, built-ins and evaluator match the spec on every case B wrote (no bugs found there)
- **Broken (A's file `app/fallback_parser.py`):** 21 corpus_b misses, 4 of them compile a WRONG tree (see entry 19:15, list for A)
- **Next 3 steps:** 1) run corpus_b with `--llm` once a key is available 2) more paraphrases for the parser fixes A lands 3) scenario checks of facts on full nights
- **Blockers / questions:** team lead: please pass the parser-bug list below to worker A (W-10)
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
