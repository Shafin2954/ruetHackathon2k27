"""Builds tests/rules_corpus_wide.json: >= 2 paraphrases per keyword-table row (RL §2), every operator phrasing
of RL §1.7, outcome first / last / in a second sentence. Expected trees are written by hand from the table.

  python -X utf8 tests/make_rules_corpus_wide.py && python -X utf8 tests/test_rules_corpus.py
"""
import json
import os

ITEMS = []


def L(f, op, v=None):
    return {"fact": f, "op": op, "value": v}


def A(*c):
    return {"all": list(c)}


def O(*c):
    return {"any": list(c)}


def N(c):
    return {"not": c}


def R(text, when, decision, reason, freeze=False, stop=False):
    ITEMS.append({"text": text, "when": when, "decision": decision, "reason": reason, "freeze": freeze, "stop": stop})


OUT4 = "(transfers, MFS cash-outs, card payments or bill payments)"

# ---------------------------------------------------------------- features
R("Hold it for the analysts as mule activity, and keep checking the rest, if the number of different MFS agents that "
  "paid out cash-outs from this account in the 90 minutes before this event, counting this one, is 3 or more.",
  L("f.agents_90m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("If at least 4 different agents paid out MFS cash-outs from the same account in the 90 minutes before this one, "
  "including this cash-out, then decline it as mule activity and freeze the account, and don't check any further rules.",
  L("f.agents_90m", "gte", 4), "DECLINE", "MULE_ACTIVITY", True, True)
R("When the account has paid 3 or more bills in the 20 minutes before this one, hold it as mule activity and keep checking the rest.",
  L("f.bills_20m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("Approve it with no fraud reason and keep checking the rest when the number of bill payments made from this account "
  "in the 20 minutes before this event is less than 2.",
  L("f.bills_20m", "lt", 2), "APPROVE", "NONE")
R("If this card was used for 4 or more card payments in the 30 minutes before this one, decline it as card testing, "
  "freeze the account, and don't check any further rules.",
  L("f.card_30m", "gte", 4), "DECLINE", "CARD_TESTING", True, True)
R("Hold it for the analysts as card testing when the same card made more than 5 earlier card payments in the 30 minutes "
  "before this payment. Keep checking the rest.",
  L("f.card_30m", "gt", 5), "HOLD", "CARD_TESTING")
R("If the same card made 3 or more card payments in the 5 minutes before this one, hold it as card testing and keep checking the rest.",
  L("f.card_cnt_5m", "gte", 3), "HOLD", "CARD_TESTING")
R("Decline it as card testing and don't check any further rules if the number of card payments with this card in the "
  "5 minutes before this payment is at least 2.",
  L("f.card_cnt_5m", "gte", 2), "DECLINE", "CARD_TESTING", False, True)
R("If the card was used 5 or more times for card payments in the 10 minutes before this one, then decline it as card "
  "testing and freeze the account, and don't check any further rules.",
  L("f.card_count_10m", "gte", 5), "DECLINE", "CARD_TESTING", True, True)
R("Hold it as card testing when there were at least 3 card payments on this card in the 10 minutes before this one, "
  "and keep checking the rest.",
  L("f.card_count_10m", "gte", 3), "HOLD", "CARD_TESTING")
R("If the largest card payment made with this card in the 120 minutes before this one, counting this payment, is "
  "20000 Taka or more, decline it as card testing and don't check any further rules.",
  L("f.card_max_120m", "gte", 20000), "DECLINE", "CARD_TESTING", False, True)
R("Hold it for the analysts as card testing and keep checking the rest when the biggest amount paid with the same card "
  "in the 120 minutes before this event, including this one, is more than 15000 Taka.",
  L("f.card_max_120m", "gt", 15000), "HOLD", "CARD_TESTING")
R("If the largest amount among the card payments made with this card in the 30 minutes before this one is 5000 Taka "
  "or more, hold it as card testing and keep checking the rest.",
  L("f.card_max_30m", "gte", 5000), "HOLD", "CARD_TESTING")
R("Decline it as card testing, freeze the account and don't check any further rules when the maximum card payment on "
  "the same card in the 30 minutes before this payment is at least 9000 Taka.",
  L("f.card_max_30m", "gte", 9000), "DECLINE", "CARD_TESTING", True, True)
R("When this card made 6 or more card payments in the 15 minutes before this one, decline it as card testing and keep checking the rest.",
  L("f.card_txn_15m", "gte", 6), "DECLINE", "CARD_TESTING")
R("Hold it as card testing and keep checking the rest if the number of earlier card payments on the same card in the "
  "15 minutes before this event is more than 3.",
  L("f.card_txn_15m", "gt", 3), "HOLD", "CARD_TESTING")
R("If the customer made 3 or more MFS cash-outs in the 60 minutes before this one, hold it for the analysts as mule "
  "activity and keep checking the rest.",
  L("f.cash_count_60m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("Hold it as mule activity when the number of MFS cash-outs by this customer in the 60 minutes before this event is at "
  "least 4. Keep checking the rest.",
  L("f.cash_count_60m", "gte", 4), "HOLD", "MULE_ACTIVITY")
R("If the largest MFS cash-out from this account in the 45 minutes before this one is 20000 Taka or more, hold it as "
  "mule activity and keep checking the rest.",
  L("f.cash_max_45m", "gte", 20000), "HOLD", "MULE_ACTIVITY")
R("Decline it as mule activity and don't check any further rules when the biggest amount of the account's MFS "
  "cash-outs in the 45 minutes before this event is more than 30000 Taka.",
  L("f.cash_max_45m", "gt", 30000), "DECLINE", "MULE_ACTIVITY", False, True)
R("If the account made 2 or more MFS cash-outs in the 10 minutes before this one, hold it as mule activity and keep checking the rest.",
  L("f.cashouts_10m", "gte", 2), "HOLD", "MULE_ACTIVITY")
R("When the number of MFS cash-outs from this account in the 10 minutes before this event is at least 3, decline it as "
  "mule activity, freeze the account, and don't check any further rules.",
  L("f.cashouts_10m", "gte", 3), "DECLINE", "MULE_ACTIVITY", True, True)
R("If the number of different accounts that sent transfers to this payee account in the 30 minutes before this one, "
  "counting this transfer, is 3 or more, hold it as mule activity and keep checking the rest.",
  L("f.cp_senders_30m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("Hold it for the analysts as mule activity and keep checking the rest when at least 4 different sending accounts "
  "transferred money to the same payee account in the 30 minutes before this event, including this transfer.",
  L("f.cp_senders_30m", "gte", 4), "HOLD", "MULE_ACTIVITY")
R("If the total amount of this customer's transfers and logins in the 60 minutes before this one is 100000 Taka or "
  "more, hold it as an account takeover and keep checking the rest.",
  L("f.cust_amt_60m", "gte", 100000), "HOLD", "ACCOUNT_TAKEOVER")
R("Hold it as an account takeover when the sum of the amounts of the customer's transfers or logins in the 60 minutes "
  "before this event is more than 50000 Taka, and keep checking the rest.",
  L("f.cust_amt_60m", "gt", 50000), "HOLD", "ACCOUNT_TAKEOVER")
R("If this device was used for 2 or more transfers or MFS cash-outs of at least 10000 Taka each in the 60 minutes "
  "before this one, hold it as mule activity and keep checking the rest.",
  L("f.dev_big_60m", "gte", 2), "HOLD", "MULE_ACTIVITY")
R("Decline it as mule activity and don't check any further rules when the number of transfers or MFS cash-outs of "
  "10000 Taka or more made from the same device in the 60 minutes before this event is at least 3.",
  L("f.dev_big_60m", "gte", 3), "DECLINE", "MULE_ACTIVITY", False, True)
R("If there were 3 or more failed logins on this device in the 30 minutes before this one, hold it as an account "
  "takeover and keep checking the rest.",
  L("f.dev_fail_30m", "gte", 3), "HOLD", "ACCOUNT_TAKEOVER")
R("Decline it as an account takeover, freeze the account and don't check any further rules when the number of failed "
  "logins from the same device in the 30 minutes before this event is more than 4.",
  L("f.dev_fail_30m", "gt", 4), "DECLINE", "ACCOUNT_TAKEOVER", True, True)
R("If 2 or more different customers logged in or made transfers on this device in the 60 minutes before this one, "
  "hold it as an account takeover and keep checking the rest.",
  L("f.dev_people_60m", "gte", 2), "HOLD", "ACCOUNT_TAKEOVER")
R("Hold it as mule activity when the number of different customers who used the same device for logins or transfers "
  "in the 60 minutes before this event is at least 3, and keep checking the rest.",
  L("f.dev_people_60m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("If the customer logged in from 3 or more different devices in the 60 minutes before this one, hold it as an "
  "account takeover and keep checking the rest.",
  L("f.devices_60m", "gte", 3), "HOLD", "ACCOUNT_TAKEOVER")
R("Hold it as an account takeover and keep checking the rest when the number of different devices this customer used "
  "to log in in the 60 minutes before this event is more than 2.",
  L("f.devices_60m", "gt", 2), "HOLD", "ACCOUNT_TAKEOVER")
R("If the customer failed to log in 3 or more times in the 25 minutes before this one, hold it as an account takeover "
  "and keep checking the rest.",
  L("f.failed_25m", "gte", 3), "HOLD", "ACCOUNT_TAKEOVER")
R("Hold it as an account takeover and keep checking the rest when the customer had at least 2 failed logins in the "
  "20 minutes before this event.",
  L("f.failed_logins_20m", "gte", 2), "HOLD", "ACCOUNT_TAKEOVER")
R("When the number of failed logins by this customer in the 30 minutes before this event is more than 4, decline it "
  "as an account takeover, freeze the account, and don't check any further rules.",
  L("f.failed_logins_30m", "gt", 4), "DECLINE", "ACCOUNT_TAKEOVER", True, True)
R("If the customer failed to log in 5 or more times in the 60 minutes before this one, hold it as an account takeover "
  "and keep checking the rest.",
  L("f.failed_logins_60m", "gte", 5), "HOLD", "ACCOUNT_TAKEOVER")
R("Decline it as an account takeover and don't check any further rules when there were 3 or more failed logins for "
  "this customer in the 45 minutes before this one.",
  L("f.failed_logins_45m", "gte", 3), "DECLINE", "ACCOUNT_TAKEOVER", False, True)
R("If the memo of this account's latest earlier transfer contains any of these, ignoring case: \"loan\", \"fee\", hold "
  "it as a social engineering scam and keep checking the rest.",
  L("f.last_memo", "contains_any", ["loan", "fee"]), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it for the analysts as a social engineering scam when the memo on the previous transfer from the same account "
  "is \"gift\". Keep checking the rest.",
  L("f.last_memo", "eq", "gift"), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the memo of the account's latest earlier transfer or MFS cash-out is one of \"loan\", \"fee\", hold it as a "
  "social engineering scam and keep checking the rest.",
  L("f.last_out_memo", "in", ["loan", "fee"]), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Decline it as a social engineering scam and don't check any further rules when the memo of the most recent earlier "
  "transfer or MFS cash-out from this account is missing or null.",
  L("f.last_out_memo", "is_missing"), "DECLINE", "SOCIAL_ENGINEERING_SCAM", False, True)
R("If the customer's latest password reset was done by \"CALL_CENTER\", decline it as an account takeover and don't "
  "check any further rules.",
  L("f.last_reset_method", "eq", "CALL_CENTER"), "DECLINE", "ACCOUNT_TAKEOVER", False, True)
R("Hold it as an account takeover and keep checking the rest when the method of the customer's most recent password "
  "reset is none of these: \"SMS_OTP\".",
  L("f.last_reset_method", "not_in", ["SMS_OTP"]), "HOLD", "ACCOUNT_TAKEOVER")
R("If the customer changed device 30 minutes ago or less, hold it as an account takeover and keep checking the rest.",
  L("f.mins_since_device_change", "lte", 30), "HOLD", "ACCOUNT_TAKEOVER")
R("Decline it as an account takeover and don't check any further rules when less than 15 minutes have passed since "
  "the customer's latest device change.",
  L("f.mins_since_device_change", "lt", 15), "DECLINE", "ACCOUNT_TAKEOVER", False, True)
R("If the customer's last failed login was 10 minutes ago or less, hold it as an account takeover and keep checking the rest.",
  L("f.mins_since_fail", "lte", 10), "HOLD", "ACCOUNT_TAKEOVER")
R("Hold it as an account takeover and keep checking the rest when less than 5 minutes have passed since this "
  "customer's most recent failed login.",
  L("f.mins_since_fail", "lt", 5), "HOLD", "ACCOUNT_TAKEOVER")
R("If the customer's last successful login was 120 minutes ago or more, hold it as an account takeover and keep checking the rest.",
  L("f.mins_since_login", "gte", 120), "HOLD", "ACCOUNT_TAKEOVER")
R("When more than 60 minutes have passed since the customer last logged in successfully, decline it as an account "
  "takeover and keep checking the rest.",
  L("f.mins_since_login", "gt", 60), "DECLINE", "ACCOUNT_TAKEOVER")
R("If the account's latest outgoing payment (a transfer, MFS cash-out, card payment or bill payment) was 1440 minutes "
  "ago or more, hold it as a dormant reactivation and keep checking the rest.",
  L("f.mins_since_out", "gte", 1440), "HOLD", "DORMANT_REACTIVATION")
R("Hold it for the analysts as a dormant reactivation when more than 4320 minutes have passed since this account's "
  "last outgoing payment " + OUT4 + ". Keep checking the rest.",
  L("f.mins_since_out", "gt", 4320), "HOLD", "DORMANT_REACTIVATION")
R("If the customer's password was reset 30 minutes ago or less, hold it as an account takeover and keep checking the rest.",
  L("f.mins_since_reset", "lte", 30), "HOLD", "ACCOUNT_TAKEOVER")
R("Decline it as an account takeover and freeze the account when less than 60 minutes have passed since the "
  "customer's latest password reset, and don't check any further rules.",
  L("f.mins_since_reset", "lt", 60), "DECLINE", "ACCOUNT_TAKEOVER", True, True)
R("If the customer's SIM card was replaced 120 minutes ago or less, hold it as an account takeover and keep checking the rest.",
  L("f.mins_since_sim_swap", "lte", 120), "HOLD", "ACCOUNT_TAKEOVER")
R("Decline it as an account takeover and don't check any further rules if less than 30 minutes have passed since the "
  "customer's latest SIM swap.",
  L("f.mins_since_sim_swap", "lt", 30), "DECLINE", "ACCOUNT_TAKEOVER", False, True)
R("If the new device of the customer's latest device change is missing or null, approve it with no fraud reason and "
  "keep checking the rest.",
  L("f.new_device", "is_missing"), "APPROVE", "NONE")
R("Hold it as an account takeover and keep checking the rest when the device the customer last changed to is \"D-77\".",
  L("f.new_device", "eq", "D-77"), "HOLD", "ACCOUNT_TAKEOVER")
R("If the account made 5 or more outgoing payments " + OUT4 + " in the 60 minutes before this one, hold it as mule "
  "activity and keep checking the rest.",
  L("f.out_cnt_60m", "gte", 5), "HOLD", "MULE_ACTIVITY")
R("Hold it as mule activity and keep checking the rest when the number of outgoing payments " + OUT4 + " from this "
  "account in the 15 minutes before this event is at least 3.",
  L("f.out_count_15m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("Decline it as mule activity and don't check any further rules if the account already sent more than 4 outgoing "
  "payments (a transfer, MFS cash-out, card payment or bill payment) in the 20 minutes before this one.",
  L("f.out_count_20m", "gt", 4), "DECLINE", "MULE_ACTIVITY", False, True)
R("If the number of outgoing payments " + OUT4 + " from the same account in the 25 minutes before this one is 6 or "
  "more, hold it as mule activity and keep checking the rest.",
  L("f.out_count_25m", "gte", 6), "HOLD", "MULE_ACTIVITY")
R("When this account made at least 7 outgoing payments " + OUT4 + " in the 30 minutes before this event, hold it as "
  "mule activity and keep checking the rest.",
  L("f.out_count_30m", "gte", 7), "HOLD", "MULE_ACTIVITY")
R("If the total amount of the transfers this account sent to payees it had never paid before in the 90 minutes before "
  "this one is 50000 Taka or more, hold it as a social engineering scam and keep checking the rest.",
  L("f.out_new_sum_90m", "gte", 50000), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Decline it as a social engineering scam and don't check any further rules when the sum of the account's transfers "
  "to new payees in the 90 minutes before this event is more than 100000 Taka.",
  L("f.out_new_sum_90m", "gt", 100000), "DECLINE", "SOCIAL_ENGINEERING_SCAM", False, True)
R("If the total of the account's outgoing payments " + OUT4 + " in the 30 minutes before this one, counting this "
  "payment, is 50000 Taka or more, hold it as mule activity and keep checking the rest.",
  L("f.out_sum_30m_inc", "gte", 50000), "HOLD", "MULE_ACTIVITY")
R("Hold it as mule activity when the sum of the amounts of this account's outgoing payments " + OUT4 + " in the 30 "
  "minutes before this event, including this one, is more than 80000 Taka. Keep checking the rest.",
  L("f.out_sum_30m_inc", "gt", 80000), "HOLD", "MULE_ACTIVITY")
R("If the total amount of the account's outgoing payments " + OUT4 + " in the 30 minutes before this one is 40000 Taka "
  "or more, hold it as mule activity and keep checking the rest.",
  L("f.out_sum_30m", "gte", 40000), "HOLD", "MULE_ACTIVITY")
R("Decline it as mule activity and don't check any further rules when the sum of outgoing payments " + OUT4 + " from "
  "this account in the 60 minutes before this event is more than 200000 Taka.",
  L("f.out_sum_60m", "gt", 200000), "DECLINE", "MULE_ACTIVITY", False, True)
R("If the account sent outgoing payments " + OUT4 + " adding up to 30000 Taka or more in the 15 minutes before this "
  "one, hold it as mule activity and keep checking the rest.",
  L("f.out_sum_15m", "gte", 30000), "HOLD", "MULE_ACTIVITY")
R("Hold it as mule activity and keep checking the rest if the total of this account's outgoing payments " + OUT4 +
  " in the 90 minutes before this event is at least 500000 Taka.",
  L("f.out_sum_90m", "gte", 500000), "HOLD", "MULE_ACTIVITY")
R("If the number of different accounts that sent transfers to this payee account in the 60 minutes before this one is "
  "5 or more, hold it as mule activity and keep checking the rest.",
  L("f.payers_60m", "gte", 5), "HOLD", "MULE_ACTIVITY")
R("Decline it as mule activity and don't check any further rules when the number of different accounts that "
  "transferred to the same payee account in the 60 minutes before this event, counting this transfer, is at least 6.",
  L("f.senders_to_cp_60m", "gte", 6), "DECLINE", "MULE_ACTIVITY", False, True)
R("If at least 3 different accounts sent transfers to the same payee account in the 15 minutes before this event, "
  "including this transfer, hold it as mule activity and keep checking the rest.",
  L("f.senders_15m", "gte", 3), "HOLD", "MULE_ACTIVITY")
R("Hold it as mule activity when the number of different sending accounts that transferred to this payee account in "
  "the 15 minutes before this one, counting this transfer, is more than 2. Keep checking the rest.",
  L("f.senders_15m", "gt", 2), "HOLD", "MULE_ACTIVITY")
R("If this card made 3 or more card payments of 100 Taka or less in the 10 minutes before this one, decline it as "
  "card testing and don't check any further rules.",
  L("f.small_card_10m", "gte", 3), "DECLINE", "CARD_TESTING", False, True)
R("Hold it as card testing when the number of card payments of no more than 100 Taka on the same card in the 10 "
  "minutes before this event is at least 5. Keep checking the rest.",
  L("f.small_card_10m", "gte", 5), "HOLD", "CARD_TESTING")
R("If the largest transfer this account made in the 60 minutes before this one is 30000 Taka or more, hold it as an "
  "account takeover and keep checking the rest.",
  L("f.tr_max_60m", "gte", 30000), "HOLD", "ACCOUNT_TAKEOVER")
R("Decline it as an account takeover and don't check any further rules when the biggest amount among the account's "
  "transfers in the 60 minutes before this event is more than 40000 Taka.",
  L("f.tr_max_60m", "gt", 40000), "DECLINE", "ACCOUNT_TAKEOVER", False, True)

# ---------------------------------------------------------------- built-ins
R("If the balance the customer could still spend before this payment is less than 1000 Taka, hold it as mule activity "
  "and keep checking the rest.",
  L("account.balance", "lt", 1000), "HOLD", "MULE_ACTIVITY")
R("Approve it with no fraud reason and keep checking the rest when the account's available balance just before this "
  "event is 500 Taka or less.",
  L("account.balance", "lte", 500), "APPROVE", "NONE")
R("If the hour on a clock in Dhaka when this happened is 2 or less, hold it as an account takeover and keep checking the rest.",
  L("txn.hour", "lte", 2), "HOLD", "ACCOUNT_TAKEOVER")
R("Hold it as an account takeover and keep checking the rest when the Dhaka hour of the event is one of 0, 1, 2, 3.",
  L("txn.hour", "in", [0, 1, 2, 3]), "HOLD", "ACCOUNT_TAKEOVER")
R("If the event was made away from the customer's usual place, hold it as an account takeover and keep checking the rest.",
  L("txn.geo_is_home", "eq", False), "HOLD", "ACCOUNT_TAKEOVER")
R("Approve it with no fraud reason and keep checking the rest when whether the event's place is exactly the customer's "
  "home city is true.",
  L("txn.geo_is_home", "eq", True), "APPROVE", "NONE")
R("If the amount is 300 percent or more of the customer's average monthly outgoing amount, hold it as a social "
  "engineering scam and keep checking the rest.",
  L("txn.amount_pct_of_monthly_avg", "gte", 300), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it as a social engineering scam and keep checking the rest when the amount as a percentage of the customer's "
  "average monthly outgoing amount is more than 500.",
  L("txn.amount_pct_of_monthly_avg", "gt", 500), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the payee is one this customer has never paid before, hold it as a social engineering scam and keep checking the rest.",
  L("counterparty.is_new", "eq", True), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Approve it with no fraud reason and keep checking the rest when it is not the case that it's a transfer to a new payee.",
  N(L("counterparty.is_new", "eq", True)), "APPROVE", "NONE")
R("If the customer first paid this payee 30 days ago or less, hold it as a social engineering scam and keep checking the rest.",
  L("counterparty.first_seen_days", "lte", 30), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it as a social engineering scam and keep checking the rest when the number of days, on a calendar in Dhaka, "
  "since the customer first paid this payee is less than 2.",
  L("counterparty.first_seen_days", "lt", 2), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the analysts have confirmed this payee as a fraudster, decline it as mule activity, freeze the account and don't "
  "check any further rules.",
  L("counterparty.confirmed_fraud", "eq", True), "DECLINE", "MULE_ACTIVITY", True, True)
R("Decline it as mule activity and don't check any further rules when whether the bank's analysts have confirmed the "
  "payee as a fraudster is true.",
  L("counterparty.confirmed_fraud", "eq", True), "DECLINE", "MULE_ACTIVITY", False, True)
R("If the customer added this payee as a beneficiary 10 minutes ago or less, hold it as a social engineering scam and "
  "keep checking the rest.",
  L("counterparty.mins_since_beneficiary_add", "lte", 10), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it as a social engineering scam and keep checking the rest when less than 30 minutes have passed since the "
  "customer saved this payee as a beneficiary.",
  L("counterparty.mins_since_beneficiary_add", "lt", 30), "HOLD", "SOCIAL_ENGINEERING_SCAM")

# ---------------------------------------------------------------- event fields
R("If the amount is the string \"7000\", hold it as card testing and keep checking the rest.",
  L("event.amount", "eq", "7000"), "HOLD", "CARD_TESTING")
R("Decline it as card testing and don't check any further rules when the merchant's country is the number 1.",
  L("event.merchant.country", "eq", 1), "DECLINE", "CARD_TESTING", False, True)
R("If the customer's account was opened 30 days ago or less, hold it as mule activity and keep checking the rest.",
  L("event.customer.account_age_days", "lte", 30), "HOLD", "MULE_ACTIVITY")
R("If the customer was last active 180 days or more before tonight, hold it as a dormant reactivation and keep checking the rest.",
  L("event.customer.last_active_days", "gte", 180), "HOLD", "DORMANT_REACTIVATION")
R("Hold it as a social engineering scam and keep checking the rest when the customer's average monthly outgoing "
  "amount is less than 5000 Taka.",
  L("event.customer.avg_monthly_out", "lt", 5000), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the customer's segment is one of: student, elderly, hold it as a social engineering scam and keep checking the rest.",
  L("event.customer.segment", "in", ["STUDENT", "ELDERLY"]), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it as a social engineering scam and keep checking the rest when it is not the case that the customer is elderly.",
  N(L("event.customer.segment", "eq", "ELDERLY")), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the customer is aged 60 or more, hold it as a social engineering scam and keep checking the rest.",
  L("event.customer.age_band", "eq", "60+"), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the transfer was sent by RTGS and the amount is 500000 Taka or more, hold it as a social engineering scam and "
  "keep checking the rest.",
  A(L("event.rail", "eq", "RTGS"), L("event.amount", "gte", 500000)), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Approve it with no fraud reason and keep checking the rest when the rail is something other than \"INTERNAL\".",
  L("event.rail", "neq", "INTERNAL"), "APPROVE", "NONE")
R("If the payee's bank is not equal to \"Sonali Bank\", hold it as mule activity and keep checking the rest.",
  L("event.counterparty.bank", "neq", "Sonali Bank"), "HOLD", "MULE_ACTIVITY")
R("Hold it as mule activity and keep checking the rest when the payee's name contains any of these, ignoring case: "
  "\"traders\", \"enterprise\".",
  L("event.counterparty.name", "contains_any", ["traders", "enterprise"]), "HOLD", "MULE_ACTIVITY")
R("If the merchant sells \"GAMBLING\", decline it as card testing and don't check any further rules.",
  L("event.merchant.category", "eq", "GAMBLING"), "DECLINE", "CARD_TESTING", False, True)
R("If the card was used online and the merchant's country is none of these: \"BD\", hold it as card testing and keep "
  "checking the rest.",
  A(L("event.entry_mode", "eq", "ONLINE"), L("event.merchant.country", "not_in", ["BD"])), "HOLD", "CARD_TESTING")
R("Hold it as card testing and keep checking the rest when the kind of bill is one of an empty list of values, which "
  "is never true.",
  L("event.biller_category", "in", []), "HOLD", "CARD_TESTING")
R("Approve it with no fraud reason and keep checking the rest when the memo is none of an empty list of values, which "
  "is always true.",
  L("event.memo", "not_in", []), "APPROVE", "NONE")
R("If the memo is missing or null, approve it with no fraud reason and keep checking the rest.",
  L("event.memo", "is_missing"), "APPROVE", "NONE")
R("If it's an MFS cash-out and the amount is 25000 Taka or more, hold it as mule activity and keep checking the rest.",
  A(L("event.type", "eq", "MFS_CASHOUT"), L("event.amount", "gte", 25000)), "HOLD", "MULE_ACTIVITY")
R("Decline it as an account takeover and don't check any further rules when the amount is -5 or less.",
  L("event.amount", "lte", -5), "DECLINE", "ACCOUNT_TAKEOVER", False, True)

# ---------------------------------------------------------------- structure
R("Hold it for the analysts as an account takeover and keep checking the rest when either both the customer's SIM "
  "was swapped 60 minutes ago or less and it's a transfer to a payee they have never paid before, or the customer "
  "failed to log in 3 or more times in the 30 minutes before this event.",
  O(A(L("f.mins_since_sim_swap", "lte", 60), L("counterparty.is_new", "eq", True)), L("f.failed_logins_30m", "gte", 3)),
  "HOLD", "ACCOUNT_TAKEOVER")
R("If it is not the case that both the amount is 1000 Taka or more and the transfer was sent by NPSB, approve it with "
  "no fraud reason and keep checking the rest.",
  N(A(L("event.amount", "gte", 1000), L("event.rail", "eq", "NPSB"))), "APPROVE", "NONE")
R("Decline it as mule activity and freeze the account when all of these are true: the account made 3 or more MFS "
  "cash-outs in the 10 minutes before this one; the amount is at least 20000 Taka; the customer's account was opened "
  "30 days ago or less. Don't check any further rules.",
  A(L("f.cashouts_10m", "gte", 3), L("event.amount", "gte", 20000), L("event.customer.account_age_days", "lte", 30)),
  "DECLINE", "MULE_ACTIVITY", True, True)
R("Hold it as card testing if any one of these is true: the same card made 3 or more card payments in the 5 minutes "
  "before this one; the card was used for 10 or more card payments in the 30 minutes before this one. Keep checking the rest.",
  O(L("f.card_cnt_5m", "gte", 3), L("f.card_30m", "gte", 10)), "HOLD", "CARD_TESTING")
R("Approve it with no fraud reason and keep checking the rest when all of an empty list of conditions are met, which "
  "is always true.",
  A(), "APPROVE", "NONE")
R("Hold it as mule activity when the amount is 5000 Taka or more and any of an empty list of conditions is met, which "
  "is never true. Keep checking the rest.",
  A(L("event.amount", "gte", 5000), O()), "HOLD", "MULE_ACTIVITY")
R("If the customer is elderly, the payee is one they have never paid before and the memo contains any of these, "
  "ignoring case: \"prize\", \"lottery\", hold it as a social engineering scam and keep checking the rest.",
  A(L("event.customer.segment", "eq", "ELDERLY"), L("counterparty.is_new", "eq", True),
    L("event.memo", "contains_any", ["prize", "lottery"])), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Decline it as a dormant reactivation and don't check any further rules when two things come together: the customer "
  "was last active 365 days or more before tonight, and the amount is more than 100000 Taka.",
  A(L("event.customer.last_active_days", "gte", 365), L("event.amount", "gt", 100000)),
  "DECLINE", "DORMANT_REACTIVATION", False, True)
R("If the customer is aged 60 or more and it's a transfer to a new payee, hold it for the analysts with no fraud reason "
  "and keep checking the rest.",
  A(L("event.customer.age_band", "eq", "60+"), L("counterparty.is_new", "eq", True)), "HOLD", "NONE")

# ---------------------------------------------------------------- event fields, second batch
R("If the customer's id is \"C-1001\", hold it as an account takeover and keep checking the rest.",
  L("event.customer.id", "eq", "C-1001"), "HOLD", "ACCOUNT_TAKEOVER")
R("Approve it with no fraud reason and keep checking the rest when the customer is one of \"C-1\", \"C-2\".",
  L("event.customer.id", "in", ["C-1", "C-2"]), "APPROVE", "NONE")
R("Hold it as mule activity and keep checking the rest when the customer's own account is \"A-77\".",
  L("event.account_id", "eq", "A-77"), "HOLD", "MULE_ACTIVITY")
R("If the account id of the customer's own account is none of these: \"A-1\", \"A-2\", approve it with no fraud reason "
  "and keep checking the rest.",
  L("event.account_id", "not_in", ["A-1", "A-2"]), "APPROVE", "NONE")
R("If the customer's home city is \"Rajshahi\", hold it as a social engineering scam and keep checking the rest.",
  L("event.customer.home_geo", "eq", "Rajshahi"), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it as an account takeover and keep checking the rest when the customer's usual district is one of \"Dhaka\", "
  "\"Gazipur\".",
  L("event.customer.home_geo", "in", ["Dhaka", "Gazipur"]), "HOLD", "ACCOUNT_TAKEOVER")
R("If the place where this event was made is \"Teknaf\", hold it as mule activity and keep checking the rest.",
  L("event.geo", "eq", "Teknaf"), "HOLD", "MULE_ACTIVITY")
R("Decline it as mule activity and don't check any further rules when the event's place is one of \"Teknaf\", \"Ukhia\".",
  L("event.geo", "in", ["Teknaf", "Ukhia"]), "DECLINE", "MULE_ACTIVITY", False, True)
R("If the device used is \"D-13\", decline it as an account takeover, freeze the account and don't check any further rules.",
  L("event.device_id", "eq", "D-13"), "DECLINE", "ACCOUNT_TAKEOVER", True, True)
R("Hold it as an account takeover and keep checking the rest when the device of this event is missing or null.",
  L("event.device_id", "is_missing"), "HOLD", "ACCOUNT_TAKEOVER")
R("If the payee's account is \"B-555\", decline it as mule activity and don't check any further rules.",
  L("event.counterparty.account_id", "eq", "B-555"), "DECLINE", "MULE_ACTIVITY", False, True)
R("Hold it as mule activity and keep checking the rest when the payee account is one of \"B-1\", \"B-2\", \"B-3\".",
  L("event.counterparty.account_id", "in", ["B-1", "B-2", "B-3"]), "HOLD", "MULE_ACTIVITY")
R("If the payee's bank is one of \"City Bank\", \"Dutch-Bangla Bank\", hold it as mule activity and keep checking the rest.",
  L("event.counterparty.bank", "in", ["City Bank", "Dutch-Bangla Bank"]), "HOLD", "MULE_ACTIVITY")
R("Hold it as a social engineering scam and keep checking the rest when the payee's name is \"Rahim Traders\".",
  L("event.counterparty.name", "eq", "Rahim Traders"), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the date the customer first paid this payee is missing or null, hold it as a social engineering scam and keep "
  "checking the rest.",
  L("event.counterparty.first_seen", "is_missing"), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the MFS agent who paid the cash out is \"AG-9\", hold it as mule activity and keep checking the rest.",
  L("event.agent_id", "eq", "AG-9"), "HOLD", "MULE_ACTIVITY")
R("If the card used is \"CARD-1\", decline it as card testing and don't check any further rules.",
  L("event.card_id", "eq", "CARD-1"), "DECLINE", "CARD_TESTING", False, True)
R("Hold it as card testing and keep checking the rest when the card used is one of \"CARD-1\", \"CARD-2\".",
  L("event.card_id", "in", ["CARD-1", "CARD-2"]), "HOLD", "CARD_TESTING")
R("If the merchant is \"M-42\", hold it as card testing and keep checking the rest.",
  L("event.merchant.id", "eq", "M-42"), "HOLD", "CARD_TESTING")
R("Decline it as card testing and don't check any further rules when the merchant is one of \"M-1\", \"M-2\".",
  L("event.merchant.id", "in", ["M-1", "M-2"]), "DECLINE", "CARD_TESTING", False, True)
R("If what the merchant sells is one of \"CRYPTO\", \"GAMBLING\", hold it as card testing and keep checking the rest.",
  L("event.merchant.category", "in", ["CRYPTO", "GAMBLING"]), "HOLD", "CARD_TESTING")
R("Hold it as card testing and keep checking the rest when the merchant's country is \"NG\".",
  L("event.merchant.country", "eq", "NG"), "HOLD", "CARD_TESTING")
R("If the card was used at a point of sale, approve it with no fraud reason and keep checking the rest.",
  L("event.entry_mode", "eq", "POS"), "APPROVE", "NONE")
R("If the kind of bill is \"ELECTRICITY\", approve it with no fraud reason and keep checking the rest.",
  L("event.biller_category", "eq", "ELECTRICITY"), "APPROVE", "NONE")
R("If the salary was paid by \"ACME Ltd\", approve it with no fraud reason and keep checking the rest.",
  L("event.source", "eq", "ACME Ltd"), "APPROVE", "NONE")
R("Hold it as mule activity and keep checking the rest when who paid the salary is none of these: \"ACME Ltd\".",
  L("event.source", "not_in", ["ACME Ltd"]), "HOLD", "MULE_ACTIVITY")
R("If the remittance came from \"AE\", approve it with no fraud reason and keep checking the rest.",
  L("event.source_country", "eq", "AE"), "APPROVE", "NONE")
R("Hold it as mule activity and keep checking the rest when the country the remittance came from is one of \"NG\", \"KP\".",
  L("event.source_country", "in", ["NG", "KP"]), "HOLD", "MULE_ACTIVITY")
R("If the login worked, approve it with no fraud reason and keep checking the rest.",
  L("event.success", "eq", True), "APPROVE", "NONE")
R("Hold it as an account takeover and keep checking the rest when whether the login worked is false.",
  L("event.success", "eq", False), "HOLD", "ACCOUNT_TAKEOVER")
R("If the old device of this device change is \"D-1\", hold it as an account takeover and keep checking the rest.",
  L("event.old_device_id", "eq", "D-1"), "HOLD", "ACCOUNT_TAKEOVER")
R("If the new device of this device change is \"D-666\", decline it as an account takeover and don't check any further rules.",
  L("event.new_device_id", "eq", "D-666"), "DECLINE", "ACCOUNT_TAKEOVER", False, True)
R("If this password reset was done by \"CALL_CENTER\", hold it as an account takeover and keep checking the rest.",
  L("event.method", "eq", "CALL_CENTER"), "HOLD", "ACCOUNT_TAKEOVER")
R("If the saved payee's bank is \"Unknown Bank\", hold it as a social engineering scam and keep checking the rest.",
  L("event.beneficiary.bank", "eq", "Unknown Bank"), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("Hold it as a social engineering scam and keep checking the rest when the beneficiary's name contains any of these, "
  "ignoring case: \"crypto\".",
  L("event.beneficiary.name", "contains_any", ["crypto"]), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the account saved as a beneficiary is \"B-9\", hold it as mule activity and keep checking the rest.",
  L("event.beneficiary.account_id", "eq", "B-9"), "HOLD", "MULE_ACTIVITY")
R("If the analysts' verdict is FRAUD, approve it with no fraud reason and keep checking the rest.",
  L("event.verdict", "eq", "FRAUD"), "APPROVE", "NONE")
R("If it's a salary credit and the amount is more than 200000 Taka, hold it as mule activity and keep checking the rest.",
  A(L("event.type", "eq", "SALARY_CREDIT"), L("event.amount", "gt", 200000)), "HOLD", "MULE_ACTIVITY")
R("Hold it as an account takeover and keep checking the rest when the customer's age band is one of 18-25, 26-35.",
  L("event.customer.age_band", "in", ["18-25", "26-35"]), "HOLD", "ACCOUNT_TAKEOVER")
R("If the customer's account was opened less than 7 days ago and the amount is at least 10000 Taka, hold it as mule "
  "activity and keep checking the rest.",
  A(L("event.customer.account_age_days", "lt", 7), L("event.amount", "gte", 10000)), "HOLD", "MULE_ACTIVITY")
R("Hold it as a dormant reactivation and keep checking the rest when the number of days since the customer was last "
  "active before tonight is more than 90.",
  L("event.customer.last_active_days", "gt", 90), "HOLD", "DORMANT_REACTIVATION")
R("If the customer's average monthly outgoing amount is 0, hold it as a dormant reactivation and keep checking the rest.",
  L("event.customer.avg_monthly_out", "eq", 0), "HOLD", "DORMANT_REACTIVATION")
R("If the rail is one of NPSB, BEFTN and the amount is 100000 Taka or more, hold it as mule activity and keep checking the rest.",
  A(L("event.rail", "in", ["NPSB", "BEFTN"]), L("event.amount", "gte", 100000)), "HOLD", "MULE_ACTIVITY")
R("Hold it as a social engineering scam and keep checking the rest when the memo contains any of these, ignoring "
  "case: \"OTP\", \"পুরস্কার\", \"bKash agent\".",
  L("event.memo", "contains_any", ["OTP", "পুরস্কার", "bKash agent"]), "HOLD", "SOCIAL_ENGINEERING_SCAM")
R("If the customer's segment is something other than \"STUDENT\", approve it with no fraud reason and keep checking the rest.",
  L("event.customer.segment", "neq", "STUDENT"), "APPROVE", "NONE")
R("Hold it as an account takeover and keep checking the rest when it's a transfer, the customer's SIM was swapped 60 "
  "minutes ago or less and the payee's name is null.",
  A(L("event.type", "eq", "TRANSFER"), L("f.mins_since_sim_swap", "lte", 60), L("event.counterparty.name", "eq", None)),
  "HOLD", "ACCOUNT_TAKEOVER")
R("If the amount is 0 or more and 999 or less, and the merchant's country is not equal to \"BD\", hold it as card "
  "testing and keep checking the rest.",
  A(A(L("event.amount", "gte", 0), L("event.amount", "lte", 999)), L("event.merchant.country", "neq", "BD")),
  "HOLD", "CARD_TESTING")

if __name__ == "__main__":
    p = os.path.join(os.path.dirname(__file__), "rules_corpus_wide.json")
    json.dump(ITEMS, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("wrote %d items to %s" % (len(ITEMS), p))
