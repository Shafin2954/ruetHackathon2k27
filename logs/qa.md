# QA / ops log (teammate 3)

Owner: teammate 3 (see `docs/TEAM.md`). One entry per commit: what scenario night you added, which spec § it tests, and how you computed the expected answers.

## Scenario nights to write in `tests/nights/` (same format as `problem/Night_Watch_Night_0.json`)
- [ ] `ooo_and_gap.json`: out-of-order wave + a dropped seq (later seqs must still be answered after the 1500 ms gap timeout)
- [ ] `late_copy.json`: a dropped seq sent again later (`delay_ms` ≥ 4000) → 409 STALE_SEQ
- [ ] `duplicates.json`: same seq twice → identical answer; same seq, different payload → 409 PAYLOAD_MISMATCH
- [ ] `validation.json`: one per error code (MALFORMED_JSON via `"raw"`, MISSING_FIELD, INVALID_FIELD, UNKNOWN_TYPE, UNKNOWN_SESSION, UNKNOWN_ACCOUNT)
- [ ] `ledger.json`: credits, INSUFFICIENT_FUNDS, HOLD reserves, LEGIT capture / FRAUD release, INTERNAL transfer credits the receiver
- [ ] `freeze_capacity.json`: DECLINE+freeze then ACCOUNT_FROZEN; hold_capacity_per_hour exhausted → HOLD_CAPACITY_EXCEEDED
- [ ] `rules_update.json`: mid-night RULES_UPDATE whose new feature counts events from before the update

## Entries
