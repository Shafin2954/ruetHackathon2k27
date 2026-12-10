"""Facts and features for one event that reaches the rule engine (RL §1.5, §1.6, §2).

FactContext resolves any fact keyword lazily and caches it, so only the facts the live rules read are computed.
History = every valid, non-duplicate event already processed in this night, in seq order (RL §1.6 item 1).
"""
from .keywords import BUILTINS, FEATURES, MISSING, amount, path


class HistItem:
    __slots__ = ("seq", "type", "t", "ev")

    def __init__(self, seq, type_, t, ev):
        self.seq, self.type, self.t, self.ev = seq, type_, t, ev


def _same(a, b):
    return type(a) is type(b) and a == b


def compute_feature(name, ev, t, history):
    spec = FEATURES[name]
    key = path(ev, spec["key"])
    if key is None:                       # current event has no value at the key -> missing
        return None
    types, filt, window = spec["types"], spec["filt"], spec["window"]
    lo = t - window * 60 if window is not None else None
    cands = []
    for h in history:
        if h.type not in types:
            continue
        if not _same(path(h.ev, spec["key"]), key):
            continue
        if filt is not None and not filt(h.ev):
            continue
        if lo is not None and not (lo <= h.t <= t):
            continue
        cands.append(h.ev)
    if spec["inc"] and ev.get("type") in types and (filt is None or filt(ev)):
        cands.append(ev)

    agg = spec["agg"]
    if agg == "count":
        return len(cands)
    if agg.startswith("distinct:"):
        p = agg.split(":", 1)[1]
        vals = set()
        for e in cands:
            v = path(e, p)
            if v is not None:
                vals.add((type(v).__name__, v if not isinstance(v, (dict, list)) else repr(v)))
        return len(vals)
    if agg == "sum":
        return sum(a for a in (amount(e) for e in cands) if a is not None)
    if agg == "max":
        amts = [a for a in (amount(e) for e in cands) if a is not None]
        return max(amts) if amts else None
    if agg.startswith("latest:"):
        if not cands:
            return None
        return path(cands[-1], agg.split(":", 1)[1])
    if agg == "mins_since":
        last_t = None
        for h in history:      # need the timestamp, so scan history again (latest qualifying)
            if h.type in types and _same(path(h.ev, spec["key"]), key) and (filt is None or filt(h.ev)):
                last_t = h.t
        if last_t is None:
            return None
        return (t - last_t) // 60
    raise ValueError(agg)


class FactContext:
    """Resolves fact keywords for the current event. Missing values are returned as None."""

    def __init__(self, ev, t, dt, history, avail_before, fraud_payees):
        self.ev, self.t, self.dt, self.history = ev, t, dt, history
        self.avail_before = avail_before
        self.fraud_payees = fraud_payees
        self.cache = {}

    def get(self, name):
        if name in self.cache:
            return self.cache[name]
        v = self._compute(name)
        self.cache[name] = v
        return v

    def _compute(self, name):
        ev = self.ev
        if name.startswith("event."):
            return path(ev, name[6:])
        if name in FEATURES:
            return compute_feature(name, ev, self.t, self.history)
        if name not in BUILTINS:
            return None                                      # unknown concept -> always missing
        is_transfer = ev.get("type") == "TRANSFER"
        if name == "account.balance":
            return self.avail_before
        if name == "txn.hour":
            return self.dt.hour
        if name == "txn.geo_is_home":
            geo = ev.get("geo")
            if geo is None:
                return None
            home = path(ev, "customer.home_geo")
            return isinstance(geo, str) and isinstance(home, str) and geo == home
        if name == "txn.amount_pct_of_monthly_avg":
            avg = path(ev, "customer.avg_monthly_out")
            avg = avg if isinstance(avg, int) and not isinstance(avg, bool) else 0
            return (ev["amount"] * 100) // max(1, avg)
        if not is_transfer:
            return None
        cp = ev.get("counterparty") or {}
        if name == "counterparty.is_new":
            return cp.get("first_seen") is None
        if name == "counterparty.first_seen_days":
            from .timeutil import parse_date
            d = parse_date(cp.get("first_seen"))
            if d is None:
                return None
            return (self.dt.date() - d).days
        if name == "counterparty.confirmed_fraud":
            return cp.get("account_id") in self.fraud_payees
        if name == "counterparty.mins_since_beneficiary_add":
            cid, acc = path(ev, "customer.id"), cp.get("account_id")
            last_t = None
            for h in self.history:
                if h.type == "BENEFICIARY_ADD" and _same(path(h.ev, "customer.id"), cid) \
                        and _same(path(h.ev, "beneficiary.account_id"), acc):
                    last_t = h.t
            if last_t is None:
                return None
            return (self.t - last_t) // 60
        return None


_ = MISSING
