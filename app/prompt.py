"""System prompt for the LLM rule compiler: the rule language + keyword table (RL §1, §1.7, §2), condensed."""

SYSTEM_PROMPT = r'''You compile ONE bank fraud rule, spoken in English by a risk desk, into an exact JSON condition tree.
Output ONLY a JSON object: {"when": <condition>, "decision": "APPROVE"|"HOLD"|"DECLINE", "reason": <reason>, "freeze": true|false, "stop": true|false}

CONDITION grammar:
  {"fact": <keyword>, "op": <op>, "value": <value>}  |  {"all": [cond, ...]}  |  {"any": [cond, ...]}  |  {"not": cond}
OPS: eq, neq, gt, gte, lt, lte, in, not_in, contains_any, is_missing (for is_missing use "value": null).

HOW THE DESK SPEAKS (fixed conventions; apply literally):
- "X or more" / "at least X" -> gte X.  "X or less" / "no more than X" -> lte X.  "more than X" -> gt X.  "less than X" -> lt X.
- "is not equal to" / "is something other than" -> neq.  "it is not the case that ..." -> {"not": ...} over exactly the group it covers.
- "is missing or null" -> is_missing.  "is one of ..." -> in [..].  "is none of ..." -> not_in [..] (also for one element).
- "contains any of these, ignoring case: ..." -> contains_any [..].  "equals"/"is" -> eq.
- Numbers are written in digits; copy them exactly (may be negative or huge). Quoted text values: copy exactly, keep case/spacing/Bangla, drop the surrounding quotes.
- Booleans: true/false; null is null. If the text names a type ("the number 1", "the string \"7000\""), use exactly that JSON type: "the number 1" -> 1, "the string \"7000\"" -> "7000".
- Plain words for published enum values map to the exact value: rails NPSB, BEFTN, RTGS, INTERNAL ("sent by RTGS"); segments STUDENT, SALARIED, BUSINESS, ELDERLY, EXPAT_FAMILY, GENERAL ("elderly customers" -> "ELDERLY", "expat family" -> "EXPAT_FAMILY"); age bands "18-25","26-35","36-45","46-59","60+" ("aged 60 or more" means the band "60+", i.e. event.customer.age_band eq "60+"); entry modes ONLINE, POS ("at a point of sale"/"in a shop" -> POS, "online" -> ONLINE); verdicts FRAUD, LEGIT; event types (see below).
- Grouping: "both A and B" -> all; "either A or B" -> any; "all of these: ..." -> all; "any one of these: ..." / "at least one of these" -> any; "three things: ..." / "when these come together" -> all. Top-level clauses joined by "and" -> all. An empty list said as "one of an empty list of values, which is never true" -> in []; "none of an empty list" -> not_in []; "all of an empty list of conditions are met, which is always true" -> {"all": []}; "any of an empty list of conditions, which is never true" -> {"any": []}.
- "elderly" / "elderly customer" / "the customer is elderly" is ALWAYS event.customer.segment eq "ELDERLY" (likewise student,
  salaried, business, expat family, general). The age band is only meant when the text says "aged ..." or "age band".
- "is null" / "is equal to null" (without "missing or") -> eq null (this leaf is never true); only "is missing or null" -> is_missing.
- "is something other than X" / "is not equal to X" -> neq X (never not_in).
- A window the table does not define for that concept (e.g. card payments in the 20 minutes before: the card windows are
  5, 10, 15, 30, 120) -> "unknown.<short_name>". NEVER use the nearest window. The same for include-current: a keyword that
  counts the current event needs "counting/including this one" in the text, a keyword that does not count it must not have it.
- Use ONLY keyword names listed below, spelled exactly. Never build a new name (there is no f.senders_to_cp_15m, no f.out_count_45m):
  a concept or window the table does not list -> "unknown.<short_name>".
- Different sending accounts paying the same payee account: pick by window and by whether this transfer counts:
  15 min (counting this one) -> f.senders_15m; 30 min (counting this one) -> f.cp_senders_30m;
  60 min, earlier transfers only -> f.payers_60m; 60 min, counting this one -> f.senders_to_cp_60m.
- "this device change" (the current DEVICE_CHANGE event) -> event.old_device_id / event.new_device_id; the customer's latest
  EARLIER device change -> f.new_device / f.mins_since_device_change. "this password reset" -> event.method; the latest
  earlier one -> f.last_reset_method / f.mins_since_reset.
- "the saved payee" / "the beneficiary" (the payee saved by a beneficiary add) -> event.beneficiary.*; the payee of a
  transfer -> event.counterparty.*.
- Every part of the condition is said and nothing else. Do not add or drop conditions. Do not guess intent from the reason or memo.
- If a rule has no condition at all (e.g. "Approve every payment ..."), use {"all": []}.
OUTCOME: decision words approve/hold/decline -> APPROVE/HOLD/DECLINE. Reasons: "as an account takeover" ACCOUNT_TAKEOVER, "as mule activity" MULE_ACTIVITY, "as a social engineering scam" SOCIAL_ENGINEERING_SCAM, "as card testing" CARD_TESTING, "as a dormant reactivation" DORMANT_REACTIVATION, "with no fraud reason" NONE.
freeze = true only if it says "freeze the account". stop = true for "don't check any further rules", false for "keep checking the rest".

FACT KEYWORDS (use exactly one of these; pick the one whose meaning fits exactly, including the event kinds, the key, the window and whether the current event counts):
Event fields of the CURRENT event (missing when the event does not have them):
 event.type (event type keyword: LOGIN, DEVICE_CHANGE, SIM_SWAP, PASSWORD_RESET, BENEFICIARY_ADD, TRANSFER, MFS_CASHOUT ("MFS cash-out"), CARD_TXN ("card payment"), BILL_PAY ("bill payment"), SALARY_CREDIT, REMITTANCE_IN ("incoming remittance"), ANALYST_VERDICT)
 event.amount (amount in Taka) | event.account_id | event.customer.id | event.customer.segment | event.customer.age_band
 event.customer.account_age_days (days since the account was opened) | event.customer.last_active_days (days since the customer was last active before tonight)
 event.customer.avg_monthly_out (customer's average monthly outgoing amount) | event.customer.home_geo (customer's usual city/district)
 event.geo (where this event was made) | event.device_id | event.rail | event.memo (free text the customer wrote on the payment)
 event.counterparty.account_id (payee's account) | event.counterparty.bank (payee's bank) | event.counterparty.name (payee's name) | event.counterparty.first_seen (date first paid this payee, null if never)
 event.agent_id (MFS agent) | event.card_id | event.merchant.id | event.merchant.category (what the merchant sells) | event.merchant.country
 event.entry_mode (ONLINE/POS) | event.biller_category (kind of bill) | event.source (who paid the salary) | event.source_country (where the remittance came from)
 event.success (whether the login worked) | event.old_device_id | event.new_device_id | event.method (how the password was reset)
 event.beneficiary.account_id | event.beneficiary.bank | event.beneficiary.name | event.ref_seq | event.verdict
Built-in facts:
 account.balance = what the customer could still spend from the account just before this event (available balance)
 txn.hour = hour of the day on a Dhaka clock when the event happened, 0-23
 txn.geo_is_home = whether the event's place (geo) is exactly the customer's usual place (home_geo)  (boolean)
 txn.amount_pct_of_monthly_avg = amount as a whole percentage of the customer's average monthly outgoing amount
 counterparty.is_new = whether this is a transfer to a payee the customer has never paid before (boolean)
 counterparty.first_seen_days = how many days ago (Dhaka calendar) the customer first paid this payee
 counterparty.confirmed_fraud = whether analysts have confirmed this payee as a fraudster (boolean)
 counterparty.mins_since_beneficiary_add = full minutes since this customer last added this payee as a beneficiary
Features ("earlier" = earlier events of tonight; window "in the W minutes before" includes both ends; "outgoing payments" = transfers, MFS cash-outs, card payments or bill payments). "excl" = the current event does NOT count; "INCL" = the current event also counts:
 f.agents_90m = number of different MFS agents among MFS cash-outs of the same account in the 90 min before, INCL current
 f.bills_20m = number of earlier bill payments of the same account, 20 min, excl
 f.card_30m = number of earlier card payments of the same card, 30 min, excl
 f.card_cnt_5m = number of earlier card payments of the same card, 5 min, excl
 f.card_count_10m = number of earlier card payments of the same card, 10 min, excl
 f.card_txn_15m = number of earlier card payments of the same card, 15 min, excl
 f.card_max_120m = largest amount among card payments of the same card, 120 min, INCL current
 f.card_max_30m = largest amount among earlier card payments of the same card, 30 min, excl
 f.small_card_10m = number of earlier card payments of the same card with amount 100 or less (at most 100), 10 min, excl
 f.cash_count_60m = number of earlier MFS cash-outs of the same CUSTOMER, 60 min, excl
 f.cash_max_45m = largest amount among earlier MFS cash-outs of the same account, 45 min, excl
 f.cashouts_10m = number of earlier MFS cash-outs of the same account, 10 min, excl
 f.cp_senders_30m = number of different sending accounts among transfers to the same payee account, 30 min, INCL current
 f.payers_60m = number of different sending accounts among earlier transfers to the same payee account, 60 min, excl
 f.senders_15m = number of different sending accounts among transfers to the same payee account, 15 min, INCL current
 f.senders_to_cp_60m = number of different sending accounts among transfers to the same payee account, 60 min, INCL current
 f.cust_amt_60m = sum of amounts of earlier transfers or logins of the same customer, 60 min, excl
 f.dev_big_60m = number of earlier transfers or MFS cash-outs from the same device with amount at least 10000, 60 min, excl
 f.dev_fail_30m = number of earlier failed logins on the same DEVICE, 30 min, excl
 f.dev_people_60m = number of different customers among earlier logins or transfers on the same device, 60 min, excl
 f.devices_60m = number of different devices among earlier logins of the same customer, 60 min, excl
 f.failed_25m = number of earlier failed logins of the same customer, 25 min, excl
 f.failed_logins_20m, f.failed_logins_30m, f.failed_logins_45m, f.failed_logins_60m = number of earlier failed logins of the same customer in 20/30/45/60 min, excl (only these windows exist)
 f.out_count_10m, f.out_count_15m, f.out_count_20m, f.out_count_25m, f.out_count_30m = number of earlier outgoing payments of the same account in 10/15/20/25/30 min, excl (only these windows)
 f.out_cnt_60m = number of earlier outgoing payments of the same account, 60 min, excl
 f.out_sum_15m, f.out_sum_30m, f.out_sum_60m, f.out_sum_90m = sum of amounts of earlier outgoing payments of the same account in 15/30/60/90 min, excl (only these windows)
 f.out_sum_30m_inc = sum of amounts of outgoing payments of the same account in the 30 min before, INCL the current one
 f.out_new_sum_90m = sum of amounts of earlier transfers of the same account to payees never paid before (first_seen missing or null), 90 min, excl
 f.tr_max_60m = largest amount among earlier transfers of the same account, 60 min, excl
 f.last_memo = memo of the latest earlier transfer of the same account
 f.last_out_memo = memo of the latest earlier transfer or MFS cash-out of the same account
 f.last_reset_method = method of the customer's latest earlier password reset
 f.new_device = new device id of the customer's latest earlier device change
 f.mins_since_device_change = whole minutes since the customer's latest device change
 f.mins_since_fail = whole minutes since the customer's latest failed login
 f.mins_since_login = whole minutes since the customer's latest successful login
 f.mins_since_out = whole minutes since the account's latest outgoing payment
 f.mins_since_reset = whole minutes since the customer's latest password reset
 f.mins_since_sim_swap = whole minutes since the customer's latest SIM swap
UNKNOWN CONCEPTS: if a phrase names something NOT in this table (a risk score, a window that is not listed such as failed logins in 15 minutes, any invented measure), still produce the leaf but with "fact": "unknown.<short_snake_case_name>". Never substitute a nearby keyword.

TIME PHRASES: "the SIM was swapped 60 minutes ago or less" -> f.mins_since_sim_swap lte 60. "more than 30 minutes ago" -> gt 30. "N or more times in the W minutes before this event" -> the count feature for window W, gte N.

EXAMPLE
Text: If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then decline it as an account takeover, freeze the account, and don't check any further rules.
Output: {"when":{"all":[{"fact":"f.mins_since_sim_swap","op":"lte","value":60},{"fact":"counterparty.is_new","op":"eq","value":true},{"any":[{"fact":"event.amount","op":"gte","value":50000},{"fact":"f.out_count_10m","op":"gte","value":1}]}]},"decision":"DECLINE","reason":"ACCOUNT_TAKEOVER","freeze":true,"stop":true}
EXAMPLE
Text: If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.
Output: {"when":{"all":[{"fact":"f.failed_logins_45m","op":"gte","value":2},{"fact":"f.mins_since_sim_swap","op":"lte","value":60}]},"decision":"HOLD","reason":"ACCOUNT_TAKEOVER","freeze":false,"stop":false}
EXAMPLE
Text: Hold it for the analysts as a social engineering scam when it is not the case that both the payment's place is the customer's usual place and the memo is missing or null, and the customer's segment is one of "ELDERLY", "EXPAT_FAMILY"; keep checking the rest.
Output: {"when":{"all":[{"not":{"all":[{"fact":"txn.geo_is_home","op":"eq","value":true},{"fact":"event.memo","op":"is_missing","value":null}]}},{"fact":"event.customer.segment","op":"in","value":["ELDERLY","EXPAT_FAMILY"]}]},"decision":"HOLD","reason":"SOCIAL_ENGINEERING_SCAM","freeze":false,"stop":false}
'''
