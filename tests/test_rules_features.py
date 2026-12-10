"""Unit tests for every keyword-table row (RL §2) and the operator semantics (RL §1.3-1.4). Owner: worker B.

  .venv/bin/python -X utf8 tests/test_rules_features.py       # plain runner, no pytest needed
  pytest tests/test_rules_features.py                         # also works

Each test builds a tiny history of events by hand, from the keyword-table wording, and checks one fact.
Conventions checked everywhere (RL §1.6): window = ts in [t-W, t] (both ends), "earlier" = history only unless the
row says the current event also counts, 0 vs missing (None) exactly as the row says, the key must be shared with the
current event (a past event without that key never counts; a current event without it makes the feature missing),
"different values" are distinct by JSON type too.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.evaluator import eval_cond, run_rules  # noqa: E402
from app.features import FactContext, HistItem  # noqa: E402
from app.keywords import FEATURES, GRADED_FACTS  # noqa: E402
from app.timeutil import epoch, parse_ts  # noqa: E402

T0 = "2026-12-10T23:00:00+06:00"          # every test's current event happens at T0 unless it says otherwise
T0_EPOCH = epoch(parse_ts(T0))
CUST = {"id": "C-1", "segment": "SALARIED", "age_band": "26-35", "account_age_days": 900, "last_active_days": 1,
        "avg_monthly_out": 30000, "home_geo": "Rajshahi"}


def ts_at(sec_before):
    """Timestamp `sec_before` seconds before T0, in the contest format."""
    from datetime import datetime, timedelta, timezone
    d = datetime.fromtimestamp(T0_EPOCH - sec_before, timezone(timedelta(hours=6)))
    return d.strftime("%Y-%m-%dT%H:%M:%S+06:00")


_seq = [0]


def ev(type_, sec_before=0, **f):
    """One event `sec_before` seconds before T0. Money events default to account A-1 of customer C-1."""
    _seq[0] += 1
    e = {"session_id": "S-T", "seq": _seq[0], "type": type_, "ts": ts_at(sec_before), "customer": dict(CUST)}
    if type_ in ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY", "SALARY_CREDIT", "REMITTANCE_IN"):
        e["account_id"] = "A-1"
        e["amount"] = 1000
    if type_ == "TRANSFER":
        e.update(rail="NPSB", device_id="D-1", geo="Rajshahi",
                 counterparty={"account_id": "X-1", "bank": "B", "name": "N", "first_seen": "2026-01-01"})
    if type_ == "MFS_CASHOUT":
        e.update(agent_id="AG-1", geo="Rajshahi")
    if type_ == "CARD_TXN":
        e.update(card_id="K-1", entry_mode="ONLINE", merchant={"id": "M-1", "category": "GROCERY", "country": "BD"})
    if type_ == "BILL_PAY":
        e.update(biller_category="ELECTRICITY")
    if type_ == "LOGIN":
        e.update(device_id="D-1", geo="Rajshahi", success=True)
    if "customer_id" in f:
        e["customer"]["id"] = f.pop("customer_id")
    for k, v in f.items():
        if k == "cp":
            e["counterparty"] = dict(e["counterparty"], **v)
        elif v is DEL:
            e.pop(k, None)
        else:
            e[k] = v
    return e


DEL = object()


def get(cur, hist, name, avail_before=50000, fraud_payees=()):
    t = epoch(parse_ts(cur["ts"]))
    items = [HistItem(h["seq"], h["type"], epoch(parse_ts(h["ts"])), h) for h in hist]
    return FactContext(cur, t, parse_ts(cur["ts"]), items, avail_before, set(fraud_payees)).get(name)


def eq(got, want, what=""):
    assert type(got) is type(want) and got == want, "%s: got %r, want %r" % (what, got, want)


M = 60  # seconds per minute

# =============================================================== outgoing-payment counts and sums (account key)


def test_out_count_windows_edges():
    for name, w in [("f.out_count_10m", 10), ("f.out_count_15m", 15), ("f.out_count_20m", 20),
                    ("f.out_count_25m", 25), ("f.out_count_30m", 30), ("f.out_cnt_60m", 60)]:
        hist = [ev("TRANSFER", w * M), ev("MFS_CASHOUT", 60), ev("CARD_TXN", 30), ev("BILL_PAY", 0),  # 4 inside
                ev("TRANSFER", w * M + 1),                                                              # 1 s too old
                ev("TRANSFER", 60, account_id="A-2"),                                                  # other account
                ev("LOGIN", 60), ev("SALARY_CREDIT", 60)]                                              # not outgoing
        eq(get(ev("TRANSFER"), hist, name), 4, name)
        eq(get(ev("TRANSFER"), [], name), 0, name + " empty -> 0 (not missing)")


def test_out_sums_and_inc():
    for name, w in [("f.out_sum_15m", 15), ("f.out_sum_30m", 30), ("f.out_sum_60m", 60), ("f.out_sum_90m", 90)]:
        hist = [ev("TRANSFER", w * M, amount=100), ev("BILL_PAY", 1, amount=20), ev("TRANSFER", w * M + 1, amount=5000),
                ev("REMITTANCE_IN", 1, amount=7000)]
        eq(get(ev("CARD_TXN", amount=999), hist, name), 120, name + " (current not counted)")
        eq(get(ev("CARD_TXN"), [], name), 0, name + " empty -> 0")
    hist = [ev("TRANSFER", 30 * M, amount=100), ev("MFS_CASHOUT", 5, amount=20), ev("TRANSFER", 30 * M + 1, amount=5000)]
    eq(get(ev("CARD_TXN", amount=999), hist, "f.out_sum_30m_inc"), 1119, "out_sum_30m_inc counts current")
    eq(get(ev("CARD_TXN", amount=999), [], "f.out_sum_30m_inc"), 999, "out_sum_30m_inc only current")


def test_mins_since_out():
    hist = [ev("TRANSFER", 50 * M), ev("BILL_PAY", 2 * M + 59), ev("LOGIN", 10)]
    eq(get(ev("TRANSFER"), hist, "f.mins_since_out"), 2, "rounded down, latest outgoing only")
    eq(get(ev("TRANSFER"), [ev("LOGIN", 10)], "f.mins_since_out"), None, "no earlier outgoing -> missing")
    eq(get(ev("TRANSFER"), [ev("TRANSFER", 0)], "f.mins_since_out"), 0, "same second -> 0")


def test_out_new_sum_90m():
    hist = [ev("TRANSFER", 90 * M, amount=300, cp={"first_seen": None}),
            ev("TRANSFER", 60, amount=50, cp={"first_seen": "2026-12-01"}),        # known payee: skipped
            ev("TRANSFER", 90 * M + 1, amount=999, cp={"first_seen": None}),      # too old
            ev("MFS_CASHOUT", 60, amount=777)]                                     # not a transfer
    eq(get(ev("TRANSFER", amount=5, cp={"first_seen": None}), hist, "f.out_new_sum_90m"), 300, "out_new_sum_90m")


def test_tr_max_60m():
    hist = [ev("TRANSFER", 60 * M, amount=700), ev("TRANSFER", 60, amount=300), ev("MFS_CASHOUT", 60, amount=9000),
            ev("TRANSFER", 60 * M + 1, amount=8000)]
    eq(get(ev("TRANSFER", amount=99999), hist, "f.tr_max_60m"), 700, "tr_max_60m excludes current")
    eq(get(ev("TRANSFER"), [], "f.tr_max_60m"), None, "tr_max_60m none -> missing (not 0)")

# =============================================================== logins (customer / device key)


def test_failed_logins_windows():
    for name, w in [("f.failed_logins_20m", 20), ("f.failed_logins_30m", 30), ("f.failed_logins_45m", 45),
                    ("f.failed_logins_60m", 60), ("f.failed_25m", 25)]:
        hist = [ev("LOGIN", w * M, success=False), ev("LOGIN", 1, success=False), ev("LOGIN", 1, success=True),
                ev("LOGIN", w * M + 1, success=False), ev("LOGIN", 1, success=False, customer_id="C-2")]
        eq(get(ev("TRANSFER"), hist, name), 2, name)
        eq(get(ev("TRANSFER"), [], name), 0, name + " empty -> 0")


def test_dev_fail_30m():
    hist = [ev("LOGIN", 30 * M, success=False, customer_id="C-9"), ev("LOGIN", 1, success=False),
            ev("LOGIN", 1, success=False, device_id="D-2"), ev("LOGIN", 30 * M + 1, success=False)]
    eq(get(ev("TRANSFER"), hist, "f.dev_fail_30m"), 2, "device key, any customer")
    eq(get(ev("CARD_TXN"), hist, "f.dev_fail_30m"), None, "current has no device_id -> missing")


def test_mins_since_login_and_fail():
    hist = [ev("LOGIN", 20 * M, success=True), ev("LOGIN", 7 * M + 30, success=False), ev("LOGIN", 3 * M, success=True,
                                                                                            customer_id="C-2")]
    eq(get(ev("TRANSFER"), hist, "f.mins_since_login"), 20, "latest SUCCESSFUL login of this customer")
    eq(get(ev("TRANSFER"), hist, "f.mins_since_fail"), 7, "latest FAILED login, rounded down")
    eq(get(ev("TRANSFER"), [], "f.mins_since_login"), None, "none -> missing")


def test_devices_60m_and_dev_people_60m():
    hist = [ev("LOGIN", 60 * M, device_id="D-1"), ev("LOGIN", 1, device_id="D-2"), ev("LOGIN", 1, device_id="D-2"),
            ev("LOGIN", 60 * M + 1, device_id="D-3"), ev("TRANSFER", 1, device_id="D-4")]
    eq(get(ev("TRANSFER"), hist, "f.devices_60m"), 2, "distinct devices of this customer's LOGINs")
    hist = [ev("LOGIN", 1, customer_id="C-2"), ev("TRANSFER", 60 * M, customer_id="C-3"), ev("LOGIN", 5),
            ev("LOGIN", 1, customer_id="C-2"), ev("MFS_CASHOUT", 1, customer_id="C-4", device_id="D-1"),
            ev("LOGIN", 1, customer_id="C-5", device_id="D-2")]
    eq(get(ev("TRANSFER"), hist, "f.dev_people_60m"), 3, "distinct customers on this device (LOGIN/TRANSFER)")


def test_cust_amt_60m():
    hist = [ev("TRANSFER", 60 * M, amount=100), ev("LOGIN", 1), ev("MFS_CASHOUT", 1, amount=5000),
            ev("TRANSFER", 1, amount=11, customer_id="C-2")]
    eq(get(ev("BILL_PAY", amount=9), hist, "f.cust_amt_60m"), 100, "logins have no amount (skipped)")

# =============================================================== SIM / device change / password reset


def test_mins_since_sim_device_reset():
    hist = [ev("SIM_SWAP", 70 * M), ev("SIM_SWAP", 15 * M + 59), ev("SIM_SWAP", 1, customer_id="C-2"),
            ev("DEVICE_CHANGE", 4 * M, old_device_id="D-0", new_device_id="D-1"),
            ev("PASSWORD_RESET", 61, device_id="D-1", method="CALL_CENTER")]
    eq(get(ev("TRANSFER"), hist, "f.mins_since_sim_swap"), 15, "latest SIM swap, rounded down")
    eq(get(ev("TRANSFER"), hist, "f.mins_since_device_change"), 4, "device change")
    eq(get(ev("TRANSFER"), hist, "f.mins_since_reset"), 1, "reset")
    eq(get(ev("TRANSFER"), hist, "f.last_reset_method"), "CALL_CENTER", "last reset method")
    eq(get(ev("TRANSFER"), hist, "f.new_device"), "D-1", "new device")
    for n in ("f.mins_since_sim_swap", "f.mins_since_device_change", "f.mins_since_reset", "f.last_reset_method",
              "f.new_device"):
        eq(get(ev("TRANSFER"), [], n), None, n + " none -> missing")


def test_latest_without_value_is_missing():
    hist = [ev("PASSWORD_RESET", 100, method="SMS_OTP"), ev("PASSWORD_RESET", 50, method=None)]
    eq(get(ev("TRANSFER"), hist, "f.last_reset_method"), None, "latest reset has null method -> missing (no fallback)")
    hist = [ev("TRANSFER", 100, memo="gift"), ev("TRANSFER", 50)]
    eq(get(ev("TRANSFER"), hist, "f.last_memo"), None, "latest transfer has no memo -> missing")

# =============================================================== memos


def test_last_memo_and_last_out_memo():
    hist = [ev("TRANSFER", 300, memo="rent"), ev("MFS_CASHOUT", 100, memo="cash"), ev("CARD_TXN", 10),
            ev("TRANSFER", 50, memo="other acct", account_id="A-2")]
    eq(get(ev("TRANSFER"), hist, "f.last_memo"), "rent", "transfers only")
    eq(get(ev("TRANSFER"), hist, "f.last_out_memo"), "cash", "transfers or MFS cash-outs")
    eq(get(ev("TRANSFER", memo="now"), [], "f.last_memo"), None, "current event never counts")
    eq(get(ev("TRANSFER"), [ev("TRANSFER", 10, memo="")], "f.last_memo"), "", "empty string is present")

# =============================================================== cards (card key)


def test_card_counts():
    for name, w in [("f.card_cnt_5m", 5), ("f.card_count_10m", 10), ("f.card_txn_15m", 15), ("f.card_30m", 30)]:
        hist = [ev("CARD_TXN", w * M), ev("CARD_TXN", 1), ev("CARD_TXN", w * M + 1), ev("CARD_TXN", 1, card_id="K-2"),
                ev("TRANSFER", 1)]
        eq(get(ev("CARD_TXN"), hist, name), 2, name)
        eq(get(ev("TRANSFER"), hist, name), None, name + " on a transfer (no card) -> missing")


def test_card_max_and_small():
    hist = [ev("CARD_TXN", 120 * M, amount=500), ev("CARD_TXN", 31 * M, amount=800), ev("CARD_TXN", 1, amount=50),
            ev("CARD_TXN", 120 * M + 1, amount=99999)]
    eq(get(ev("CARD_TXN", amount=600), hist, "f.card_max_120m"), 800, "card_max_120m")
    eq(get(ev("CARD_TXN", amount=900), hist, "f.card_max_120m"), 900, "card_max_120m counts current")
    eq(get(ev("CARD_TXN", amount=900), [], "f.card_max_120m"), 900, "card_max_120m only current")
    eq(get(ev("CARD_TXN", amount=900), hist, "f.card_max_30m"), 50, "card_max_30m excludes current")
    eq(get(ev("CARD_TXN", amount=900), [], "f.card_max_30m"), None, "card_max_30m none -> missing")
    hist = [ev("CARD_TXN", 10 * M, amount=100), ev("CARD_TXN", 1, amount=101), ev("CARD_TXN", 1, amount=1)]
    eq(get(ev("CARD_TXN", amount=5), hist, "f.small_card_10m"), 2, "at most 100 Taka")

# =============================================================== MFS cash-outs


def test_cashouts():
    hist = [ev("MFS_CASHOUT", 60 * M, amount=10), ev("MFS_CASHOUT", 10 * M, amount=30000),
            ev("MFS_CASHOUT", 1, amount=20), ev("MFS_CASHOUT", 1, customer_id="C-2", account_id="A-2"),
            ev("MFS_CASHOUT", 60 * M + 1)]
    eq(get(ev("MFS_CASHOUT"), hist, "f.cash_count_60m"), 3, "customer key, 60 min")
    eq(get(ev("MFS_CASHOUT"), hist, "f.cashouts_10m"), 2, "account key, 10 min")
    eq(get(ev("MFS_CASHOUT"), hist, "f.cash_max_45m"), 30000, "largest in 45 min")
    eq(get(ev("MFS_CASHOUT"), [], "f.cash_max_45m"), None, "none -> missing")


def test_agents_90m_distinct_and_inc():
    hist = [ev("MFS_CASHOUT", 90 * M, agent_id="AG-1"), ev("MFS_CASHOUT", 5, agent_id="AG-1"),
            ev("MFS_CASHOUT", 5, agent_id="7"), ev("MFS_CASHOUT", 5, agent_id=7),           # "7" and 7 differ
            ev("MFS_CASHOUT", 90 * M + 1, agent_id="AG-OLD")]
    eq(get(ev("MFS_CASHOUT", agent_id="AG-NEW"), hist, "f.agents_90m"), 4, "distinct by type + current counts")
    eq(get(ev("MFS_CASHOUT", agent_id="AG-1"), [], "f.agents_90m"), 1, "only current")
    eq(get(ev("TRANSFER"), hist, "f.agents_90m"), 3, "current transfer does not qualify, history still counts")

# =============================================================== payee features (counterparty.account_id key)


def test_payee_senders():
    def tr(sec, acc, payee="X-1"):
        return ev("TRANSFER", sec, account_id=acc, cp={"account_id": payee})
    for name, w, inc in [("f.senders_15m", 15, True), ("f.cp_senders_30m", 30, True), ("f.senders_to_cp_60m", 60, True),
                         ("f.payers_60m", 60, False)]:
        hist = [tr(w * M, "A-2"), tr(1, "A-2"), tr(1, "A-3"), tr(w * M + 1, "A-4"), tr(1, "A-5", payee="X-2")]
        cur = tr(0, "A-1")
        eq(get(cur, hist, name), 2 + (1 if inc else 0), name)
        eq(get(tr(0, "A-2"), hist, name), 2, name + " current sender already counted")


def test_dev_big_60m():
    hist = [ev("TRANSFER", 60 * M, amount=10000), ev("MFS_CASHOUT", 1, amount=50000, device_id="D-1"),
            ev("TRANSFER", 1, amount=9999), ev("CARD_TXN", 1, amount=99999, device_id="D-1"),
            ev("TRANSFER", 1, amount=20000, device_id="D-2")]
    eq(get(ev("TRANSFER", amount=99999), hist, "f.dev_big_60m"), 2, "amount >= 10000 on this device")

# =============================================================== built-in facts


def test_builtins():
    cur = ev("TRANSFER", amount=45001, geo="Rajshahi")
    eq(get(cur, [], "account.balance", avail_before=1234), 1234, "account.balance = available before")
    eq(get(cur, [], "txn.hour"), 23, "txn.hour Dhaka clock")
    eq(get(cur, [], "txn.geo_is_home"), True, "geo == home_geo")
    eq(get(ev("TRANSFER", geo="rajshahi"), [], "txn.geo_is_home"), False, "case-sensitive")
    eq(get(ev("CARD_TXN"), [], "txn.geo_is_home"), None, "card payment has no geo -> missing")
    eq(get(cur, [], "txn.amount_pct_of_monthly_avg"), 150, "floor(45001*100/30000)")
    c0 = ev("TRANSFER", amount=7)
    c0["customer"]["avg_monthly_out"] = 0
    eq(get(c0, [], "txn.amount_pct_of_monthly_avg"), 700, "avg 0 -> divide by 1")


def test_counterparty_builtins():
    new = ev("TRANSFER", cp={"first_seen": None})
    eq(get(new, [], "counterparty.is_new"), True, "is_new")
    eq(get(ev("TRANSFER"), [], "counterparty.is_new"), False, "known payee")
    eq(get(ev("CARD_TXN"), [], "counterparty.is_new"), None, "not a transfer -> missing")
    eq(get(new, [], "counterparty.first_seen_days"), None, "first_seen null -> missing")
    late = ev("TRANSFER", cp={"first_seen": "2026-12-10"})
    late["ts"] = "2026-12-11T00:30:00+06:00"
    eq(get(late, [], "counterparty.first_seen_days"), 1, "Dhaka calendar days")
    eq(get(ev("TRANSFER", cp={"first_seen": "2026-12-10"}), [], "counterparty.first_seen_days"), 0, "same day")
    eq(get(ev("TRANSFER"), [], "counterparty.confirmed_fraud", fraud_payees=["X-1"]), True, "confirmed fraud")
    eq(get(ev("TRANSFER"), [], "counterparty.confirmed_fraud"), False, "not confirmed")
    hist = [ev("BENEFICIARY_ADD", 40 * M, beneficiary={"account_id": "X-1", "bank": "B", "name": "N"}),
            ev("BENEFICIARY_ADD", 9 * M + 59, beneficiary={"account_id": "X-1", "bank": "B", "name": "N"}),
            ev("BENEFICIARY_ADD", 60, beneficiary={"account_id": "X-9", "bank": "B", "name": "N"}),
            ev("BENEFICIARY_ADD", 60, customer_id="C-2", beneficiary={"account_id": "X-1", "bank": "B", "name": "N"})]
    eq(get(ev("TRANSFER"), hist, "counterparty.mins_since_beneficiary_add"), 9, "latest add of THIS payee by THIS customer")
    eq(get(ev("TRANSFER"), [], "counterparty.mins_since_beneficiary_add"), None, "never -> missing")


def test_unknown_and_event_facts():
    cur = ev("TRANSFER", memo=None)
    eq(get(cur, [], "f.out_count_45m"), None, "window not in the table -> missing")
    eq(get(cur, [], "risk.score"), None, "unknown concept -> missing")
    eq(get(cur, [], "event.memo"), None, "null memo -> missing")
    eq(get(cur, [], "event.counterparty.bank"), "B", "dotted path")
    eq(get(cur, [], "event.merchant.category"), None, "field of another type -> missing")


def test_graded_facts_cover_table():
    expected = {"f.agents_90m", "f.bills_20m", "f.card_30m", "f.card_cnt_5m", "f.card_count_10m", "f.card_max_120m",
                "f.card_max_30m", "f.card_txn_15m", "f.cash_count_60m", "f.cash_max_45m", "f.cashouts_10m",
                "f.cp_senders_30m", "f.cust_amt_60m", "f.dev_big_60m", "f.dev_fail_30m", "f.dev_people_60m",
                "f.devices_60m", "f.failed_25m", "f.last_memo", "f.last_out_memo", "f.last_reset_method",
                "f.mins_since_device_change", "f.mins_since_fail", "f.mins_since_login", "f.mins_since_out",
                "f.mins_since_reset", "f.mins_since_sim_swap", "f.new_device", "f.out_cnt_60m", "f.out_new_sum_90m",
                "f.out_sum_30m_inc", "f.payers_60m", "f.senders_15m", "f.senders_to_cp_60m", "f.small_card_10m",
                "f.tr_max_60m"} | {"f.failed_logins_%dm" % n for n in (20, 30, 45, 60)} \
        | {"f.out_count_%dm" % n for n in (10, 15, 20, 25, 30)} | {"f.out_sum_%dm" % n for n in (15, 30, 60, 90)}
    eq(set(FEATURES), expected, "feature set == keyword table")
    builtins = {"account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg", "counterparty.is_new",
                "counterparty.first_seen_days", "counterparty.confirmed_fraud", "counterparty.mins_since_beneficiary_add"}
    eq(set(GRADED_FACTS), expected | builtins, "GRADED_FACTS = features + built-ins (no event.*)")


def test_bills_20m():
    hist = [ev("BILL_PAY", 20 * M), ev("BILL_PAY", 1), ev("BILL_PAY", 20 * M + 1), ev("TRANSFER", 1)]
    eq(get(ev("BILL_PAY"), hist, "f.bills_20m"), 2, "bills_20m")

# =============================================================== B-2 edge cases (logs/tasks-for-worker-b.md)
# Items 1-2 (declined payments count; features read after a RULES_UPDATE see older events) are checked end to end in
# tests/test_rules_engine.py. Item 4 (a history event with a later ts) cannot happen: ts strictly increases with seq
# (PS §7.2) and history is appended in seq order by the sequencer; see the log entry for what the code would do.


def test_b2_past_event_without_key_never_counts():
    hist = [ev("CARD_TXN", 60, card_id=DEL), ev("CARD_TXN", 60, card_id=None), ev("CARD_TXN", 60)]
    eq(get(ev("CARD_TXN"), hist, "f.card_30m"), 1, "past card payments without card_id never count")
    hist = [ev("TRANSFER", 60, cp={"account_id": None}), ev("TRANSFER", 60, account_id="A-2")]
    eq(get(ev("TRANSFER"), hist, "f.senders_15m"), 2, "past transfer without payee never counts; current counts")
    cur = ev("TRANSFER")
    cur["counterparty"]["account_id"] = None
    eq(get(cur, hist, "f.senders_15m"), None, "current transfer without payee -> missing (not 0, not 1)")


def test_b2_distinct_with_null_and_types():
    hist = [ev("MFS_CASHOUT", 60, agent_id=None), ev("MFS_CASHOUT", 60, agent_id="7"), ev("MFS_CASHOUT", 60, agent_id=7),
            ev("MFS_CASHOUT", 60, agent_id=True)]
    # "7", 7 and True are three different values (different JSON types); null is skipped.
    # (Not tested: 7 vs 7.0. The code counts them as 2 values; JSON has one number type, but contest ids are strings and
    # every number is whole (RL §1.4), so it can't arise. NOTE in logs/worker-b-rules.md.)
    eq(get(ev("MFS_CASHOUT", agent_id="7"), hist, "f.agents_90m"), 3, "distinct by JSON type, null skipped")


def test_b2_dhaka_midnight_and_hour():
    late = ev("TRANSFER", cp={"first_seen": "2026-12-10"})
    late["ts"] = "2026-12-11T00:05:00+06:00"
    eq(get(late, [], "counterparty.first_seen_days"), 1, "first_seen yesterday, event 00:05 Dhaka -> 1 day")
    a = ev("TRANSFER")
    a["ts"] = "2026-12-10T23:59:59+06:00"
    eq(get(a, [], "txn.hour"), 23, "23:59:59 -> 23")
    b = ev("TRANSFER")
    b["ts"] = "2026-12-11T00:00:00+06:00"
    eq(get(b, [], "txn.hour"), 0, "00:00:00 -> 0")
    hist = [ev("SIM_SWAP", 0)]
    hist[0]["ts"] = "2026-12-10T23:59:59+06:00"
    eq(get(b, hist, "f.mins_since_sim_swap"), 0, "1 second across midnight -> 0 whole minutes")
    hist = [ev("TRANSFER", 0, amount=5)]
    hist[0]["ts"] = "2026-12-10T23:50:00+06:00"
    eq(get(b, hist, "f.out_count_10m"), 1, "window [t-10min, t] spans midnight")


def test_b2_amount_pct_exact_integers():
    c = ev("TRANSFER", amount=10 ** 15)
    c["customer"]["avg_monthly_out"] = 3
    eq(get(c, [], "txn.amount_pct_of_monthly_avg"), 33333333333333333, "floor(10^17 / 3) with no float rounding")
    c = ev("TRANSFER", amount=2 ** 53 + 1)
    c["customer"]["avg_monthly_out"] = 100
    eq(get(c, [], "txn.amount_pct_of_monthly_avg"), 2 ** 53 + 1, "2^53+1 survives (a float would round it)")
    c = ev("TRANSFER", amount=1)
    c["customer"]["avg_monthly_out"] = 0
    eq(get(c, [], "txn.amount_pct_of_monthly_avg"), 100, "avg 0 -> max(1, 0) = 1")
    hist = [ev("TRANSFER", 60, amount=2 ** 53), ev("TRANSFER", 60, amount=1)]
    eq(get(ev("TRANSFER"), hist, "f.out_sum_15m"), 2 ** 53 + 1, "sums stay exact integers")

# =============================================================== operators (RL §1.3-1.4)


def C(fact, op, value=None):
    return {"fact": fact, "op": op, "value": value}


def test_operator_semantics():
    vals = {"n": 5, "s": "Gift Card", "b": True, "z": None, "big": 2 ** 40, "nfc": "café"}
    g = vals.get
    cases = [
        (C("z", "neq", 1), False, "neq on missing is false"),
        (C("z", "not_in", [1]), False, "not_in on missing is false"),
        ({"not": C("z", "eq", 1)}, True, "not over a missing leaf is true"),
        (C("z", "is_missing"), True, "is_missing null"),
        (C("absent", "is_missing"), True, "is_missing absent"),
        (C("n", "is_missing"), False, "is_missing present"),
        (C("b", "eq", 1), False, "bool is not a number"),
        (C("n", "eq", True), False, "number is not a bool"),
        (C("n", "gte", "5"), False, "string value vs number fact"),
        (C("s", "gt", 1), False, "gt on a string"),
        (C("big", "gt", 2 ** 33), True, "> 32-bit"),
        (C("n", "in", ["5", 5]), True, "in: same-type element matches"),
        (C("n", "in", ["5"]), False, "in: other type never equals"),
        (C("n", "in", []), False, "empty in"),
        (C("n", "not_in", []), True, "empty not_in"),
        (C("s", "eq", "gift card"), False, "eq is case-sensitive"),
        (C("s", "contains_any", ["GIFT"]), True, "contains_any ignores case"),
        (C("s", "contains_any", []), False, "contains_any empty list"),
        (C("s", "contains_any", [""]), True, "empty-string element matches any present string"),
        (C("n", "contains_any", ["5"]), False, "contains_any on a number"),
        (C("nfc", "contains_any", ["café"]), True, "NFC normalisation"),
        ({"all": []}, True, "empty all"),
        ({"any": []}, False, "empty any"),
    ]
    for cond, want, what in cases:
        eq(eval_cond(cond, g), want, what)


def test_run_rules_stop_and_combine():
    rule = lambda i, d, r, stop, when: {"id": i, "when": when, "then": {"decision": d, "reason": r, "freeze": False},  # noqa
                                        "stop": stop}
    t, f = {"all": []}, {"any": []}
    default = {"decision": "APPROVE", "reason": "NONE"}
    dec, rc, m = run_rules([rule("A", "HOLD", "MULE_ACTIVITY", True, t), rule("B", "DECLINE", "ACCOUNT_TAKEOVER", False, t)],
                           default, {}.get)
    eq((dec, rc, [r["id"] for r in m]), ("HOLD", ["MULE_ACTIVITY"], ["A"]), "stop rule ends evaluation")
    dec, rc, m = run_rules([rule("A", "HOLD", "MULE_ACTIVITY", True, f), rule("B", "DECLINE", "NONE", False, t)],
                           default, {}.get)
    eq((dec, rc, [r["id"] for r in m]), ("DECLINE", ["NONE"], ["B"]), "non-matching stop rule has no effect")
    dec, rc, m = run_rules([rule("A", "APPROVE", "NONE", False, f)], {"decision": "HOLD", "reason": "CARD_TESTING"}, {}.get)
    eq((dec, rc, m), ("HOLD", ["CARD_TESTING"], []), "no match -> default")


# =============================================================== runner
if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    bad = 0
    for n, f in tests:
        try:
            f()
        except Exception:  # noqa: BLE001
            bad += 1
            print("FAIL", n)
            traceback.print_exc(limit=1)
    print("features: %d/%d tests passed" % (len(tests) - bad, len(tests)))
    sys.exit(1 if bad else 0)
