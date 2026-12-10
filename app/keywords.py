"""The keyword table (RL §2): every fact a compiled rule may read.

Features are declared as data (FEATURES) so app/features.py computes all of them with one generic routine.
Anything not in this table is "missing" (RL §1.5, §1.6 item 5).
"""

OUT_TYPES = ("TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY")

EVENT_FIELDS = {
    "event.type", "event.amount", "event.account_id", "event.customer.id", "event.customer.segment",
    "event.customer.age_band", "event.customer.account_age_days", "event.customer.last_active_days",
    "event.customer.avg_monthly_out", "event.customer.home_geo", "event.geo", "event.device_id", "event.rail",
    "event.memo", "event.counterparty.account_id", "event.counterparty.bank", "event.counterparty.name",
    "event.counterparty.first_seen", "event.agent_id", "event.card_id", "event.merchant.id",
    "event.merchant.category", "event.merchant.country", "event.entry_mode", "event.biller_category",
    "event.source", "event.source_country", "event.success", "event.old_device_id", "event.new_device_id",
    "event.method", "event.beneficiary.account_id", "event.beneficiary.bank", "event.beneficiary.name",
    "event.ref_seq", "event.verdict",
}

BUILTINS = {
    "account.balance", "txn.hour", "txn.geo_is_home", "txn.amount_pct_of_monthly_avg",
    "counterparty.is_new", "counterparty.first_seen_days", "counterparty.confirmed_fraud",
    "counterparty.mins_since_beneficiary_add",
}

# Feature spec fields:
#   types   event types that count
#   key     dotted path shared with the current event (account_id, customer.id, card_id, device_id,
#           counterparty.account_id)
#   agg     count | distinct:<path> | sum | max | latest:<path> | mins_since
#   window  minutes W -> ts in [t-W, t]; None = no window (latest earlier event)
#   inc     True if the current event also counts when it qualifies
#   filt    optional predicate on a past event dict
_failed = lambda e: e.get("success") is False          # noqa: E731
_succeeded = lambda e: e.get("success") is True        # noqa: E731


def F(types, key, agg, window=None, inc=False, filt=None):
    return {"types": tuple(types), "key": key, "agg": agg, "window": window, "inc": inc, "filt": filt}


FEATURES = {
    "f.agents_90m": F(["MFS_CASHOUT"], "account_id", "distinct:agent_id", 90, inc=True),
    "f.bills_20m": F(["BILL_PAY"], "account_id", "count", 20),
    "f.card_30m": F(["CARD_TXN"], "card_id", "count", 30),
    "f.card_cnt_5m": F(["CARD_TXN"], "card_id", "count", 5),
    "f.card_count_10m": F(["CARD_TXN"], "card_id", "count", 10),
    "f.card_max_120m": F(["CARD_TXN"], "card_id", "max", 120, inc=True),
    "f.card_max_30m": F(["CARD_TXN"], "card_id", "max", 30),
    "f.card_txn_15m": F(["CARD_TXN"], "card_id", "count", 15),
    "f.cash_count_60m": F(["MFS_CASHOUT"], "customer.id", "count", 60),
    "f.cash_max_45m": F(["MFS_CASHOUT"], "account_id", "max", 45),
    "f.cashouts_10m": F(["MFS_CASHOUT"], "account_id", "count", 10),
    "f.cp_senders_30m": F(["TRANSFER"], "counterparty.account_id", "distinct:account_id", 30, inc=True),
    "f.cust_amt_60m": F(["TRANSFER", "LOGIN"], "customer.id", "sum", 60),
    "f.dev_big_60m": F(["TRANSFER", "MFS_CASHOUT"], "device_id", "count", 60,
                       filt=lambda e: _amount(e) is not None and _amount(e) >= 10000),
    "f.dev_fail_30m": F(["LOGIN"], "device_id", "count", 30, filt=_failed),
    "f.dev_people_60m": F(["LOGIN", "TRANSFER"], "device_id", "distinct:customer.id", 60),
    "f.devices_60m": F(["LOGIN"], "customer.id", "distinct:device_id", 60),
    "f.failed_25m": F(["LOGIN"], "customer.id", "count", 25, filt=_failed),
    "f.last_memo": F(["TRANSFER"], "account_id", "latest:memo"),
    "f.last_out_memo": F(["TRANSFER", "MFS_CASHOUT"], "account_id", "latest:memo"),
    "f.last_reset_method": F(["PASSWORD_RESET"], "customer.id", "latest:method"),
    "f.mins_since_device_change": F(["DEVICE_CHANGE"], "customer.id", "mins_since"),
    "f.mins_since_fail": F(["LOGIN"], "customer.id", "mins_since", filt=_failed),
    "f.mins_since_login": F(["LOGIN"], "customer.id", "mins_since", filt=_succeeded),
    "f.mins_since_out": F(OUT_TYPES, "account_id", "mins_since"),
    "f.mins_since_reset": F(["PASSWORD_RESET"], "customer.id", "mins_since"),
    "f.mins_since_sim_swap": F(["SIM_SWAP"], "customer.id", "mins_since"),
    "f.new_device": F(["DEVICE_CHANGE"], "customer.id", "latest:new_device_id"),
    "f.out_cnt_60m": F(OUT_TYPES, "account_id", "count", 60),
    "f.out_new_sum_90m": F(["TRANSFER"], "account_id", "sum", 90,
                           filt=lambda e: _path(e, "counterparty.first_seen") is None),
    "f.out_sum_30m_inc": F(OUT_TYPES, "account_id", "sum", 30, inc=True),
    "f.payers_60m": F(["TRANSFER"], "counterparty.account_id", "distinct:account_id", 60),
    "f.senders_15m": F(["TRANSFER"], "counterparty.account_id", "distinct:account_id", 15, inc=True),
    "f.senders_to_cp_60m": F(["TRANSFER"], "counterparty.account_id", "distinct:account_id", 60, inc=True),
    "f.small_card_10m": F(["CARD_TXN"], "card_id", "count", 10,
                          filt=lambda e: _amount(e) is not None and _amount(e) <= 100),
    "f.tr_max_60m": F(["TRANSFER"], "account_id", "max", 60),
}
for _n in (20, 30, 45, 60):
    FEATURES["f.failed_logins_%dm" % _n] = F(["LOGIN"], "customer.id", "count", _n, filt=_failed)
for _n in (10, 15, 20, 25, 30):
    FEATURES["f.out_count_%dm" % _n] = F(OUT_TYPES, "account_id", "count", _n)
for _n in (15, 30, 60, 90):
    FEATURES["f.out_sum_%dm" % _n] = F(OUT_TYPES, "account_id", "sum", _n)

ALL_KEYWORDS = EVENT_FIELDS | BUILTINS | set(FEATURES)
GRADED_FACTS = BUILTINS | set(FEATURES)       # what goes into "facts" (never event.*)

MISSING = object()


def _path(ev, dotted):
    """Value at a dotted path, or None when absent/null."""
    cur = ev
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def _amount(ev):
    a = ev.get("amount")
    if isinstance(a, bool) or not isinstance(a, (int, float)):
        return None
    return a


path = _path
amount = _amount
