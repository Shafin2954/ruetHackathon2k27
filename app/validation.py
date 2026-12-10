"""Shape validation of one incoming event (PS §7, §8.4).

Returns None when the event is well-formed, otherwise the 400 error code. Session/account checks
(UNKNOWN_SESSION, UNKNOWN_ACCOUNT) need night state and live in app/engine.py.

Fixed check order (each test event has exactly one problem, but the order is still deterministic):
  1. MALFORMED_JSON (done by the HTTP layer)
  2. envelope fields present and non-null -> MISSING_FIELD
  3. type is a string (else INVALID_FIELD) and a known event type (else UNKNOWN_TYPE)
  4. envelope values: session_id string, seq integer >= 1, ts/received_at timestamps, received_at >= ts -> INVALID_FIELD
  5. the type's own fields, in the order PS §7.3 lists them: absent/null -> MISSING_FIELD, bad -> INVALID_FIELD
"""
from .timeutil import parse_date, parse_ts

MONEY_IN = {"SALARY_CREDIT", "REMITTANCE_IN"}
MONEY_OUT = {"TRANSFER", "MFS_CASHOUT", "CARD_TXN", "BILL_PAY"}
MONEY = MONEY_IN | MONEY_OUT

SEGMENTS = {"STUDENT", "SALARIED", "BUSINESS", "ELDERLY", "EXPAT_FAMILY", "GENERAL"}
AGE_BANDS = {"18-25", "26-35", "36-45", "46-59", "60+"}
RAILS = {"NPSB", "BEFTN", "RTGS", "INTERNAL"}
ENTRY_MODES = {"ONLINE", "POS"}
VERDICTS = {"FRAUD", "LEGIT"}


class Invalid(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _str(v):
    return isinstance(v, str)


def _nonneg(v):
    return is_int(v) and v >= 0


def _pos(v):
    return is_int(v) and v > 0


def _bool(v):
    return isinstance(v, bool)


def _ts(v):
    return parse_ts(v) is not None


def _enum(values):
    return lambda v: isinstance(v, str) and v in values


def _block(fields):
    """A nested object whose listed fields are all required (and non-null)."""
    def check(v):
        if not isinstance(v, dict):
            raise Invalid("INVALID_FIELD")
        _check_fields(v, fields)
        return True
    return check


def _first_seen(v):
    return parse_date(v) is not None


CUSTOMER = [
    ("id", _str), ("segment", _enum(SEGMENTS)), ("age_band", _enum(AGE_BANDS)),
    ("account_age_days", _nonneg), ("last_active_days", _nonneg), ("avg_monthly_out", _nonneg),
    ("home_geo", _str),
]
COUNTERPARTY = [("account_id", _str), ("bank", _str), ("name", _str), ("first_seen?", _first_seen)]
MERCHANT = [("id", _str), ("category", _str), ("country", _str)]
BENEFICIARY = [("account_id", _str), ("bank", _str), ("name", _str)]


def _accounts(v):
    if not isinstance(v, list):
        return False
    for a in v:
        if not isinstance(a, dict):
            raise Invalid("INVALID_FIELD")
        _check_fields(a, [("account_id", _str), ("customer_id", _str), ("balance", _nonneg)])
    return True


def _ruleset(v):
    if not isinstance(v, dict):
        return False
    rules = v.get("rules")
    if rules is None or "default" not in v or v.get("default") is None:
        raise Invalid("MISSING_FIELD")
    if not isinstance(rules, list) or not isinstance(v["default"], dict):
        return False
    for r in rules:
        if not isinstance(r, dict):
            return False
        _check_fields(r, [("id", _str), ("priority", is_int), ("enabled", _bool), ("text", _str)])
    return True


CONFIG = [
    ("night_start", _ts), ("night_end", _ts), ("hold_capacity_per_hour", _nonneg),
    ("gap_timeout_ms", _nonneg), ("accounts", _accounts), ("rules", _ruleset),
]

CUST = ("customer", _block(CUSTOMER))
ACCT = ("account_id", _str)
AMT = ("amount", _pos)

# Fields besides the envelope, per type (PS §7.3). "name?" = key required, value may be null.
# "memo" is optional: absent or null is fine, otherwise it must be a string.
TYPE_FIELDS = {
    "ANALYST_VERDICT": [("ref_seq", _pos), ("verdict", _enum(VERDICTS))],
    "BENEFICIARY_ADD": [CUST, ("beneficiary", _block(BENEFICIARY))],
    "BILL_PAY": [CUST, ACCT, AMT, ("biller_category", _str)],
    "CARD_TXN": [CUST, ACCT, AMT, ("card_id", _str), ("merchant", _block(MERCHANT)),
                 ("entry_mode", _enum(ENTRY_MODES))],
    "DEVICE_CHANGE": [CUST, ("old_device_id", _str), ("new_device_id", _str)],
    "LOGIN": [CUST, ("device_id", _str), ("geo", _str), ("success", _bool)],
    "MFS_CASHOUT": [CUST, ACCT, AMT, ("agent_id", _str), ("geo", _str), ("memo*", _str)],
    "PASSWORD_RESET": [CUST, ("device_id", _str), ("method", _str)],
    "REMITTANCE_IN": [CUST, ACCT, AMT, ("source_country", _str)],
    "RULES_UPDATE": [("rules", _ruleset)],
    "SALARY_CREDIT": [CUST, ACCT, AMT, ("source", _str)],
    "SESSION_END": [],
    "SESSION_START": [("config", _block(CONFIG))],
    "SIM_SWAP": [CUST],
    "TRANSFER": [CUST, ACCT, AMT, ("rail", _enum(RAILS)), ("device_id", _str), ("geo", _str),
                 ("counterparty", _block(COUNTERPARTY)), ("memo*", _str)],
}
EVENT_TYPES = set(TYPE_FIELDS)


def _check_fields(obj, fields):
    for name, check in fields:
        if name.endswith("*"):          # optional: absent or null allowed
            key = name[:-1]
            v = obj.get(key)
            if v is None:
                continue
        elif name.endswith("?"):        # key required, null allowed
            key = name[:-1]
            if key not in obj:
                raise Invalid("MISSING_FIELD")
            v = obj[key]
            if v is None:
                continue
        else:
            if obj.get(name) is None:
                raise Invalid("MISSING_FIELD")
            v = obj[name]
        if not check(v):
            raise Invalid("INVALID_FIELD")


def validate(ev):
    """Return None if valid, else a 400 error code string."""
    try:
        for f in ("session_id", "seq", "type", "ts", "received_at"):
            if ev.get(f) is None:
                raise Invalid("MISSING_FIELD")
        t = ev["type"]
        if not isinstance(t, str):
            raise Invalid("INVALID_FIELD")
        if t not in EVENT_TYPES:
            raise Invalid("UNKNOWN_TYPE")
        if not isinstance(ev["session_id"], str) or not _pos(ev["seq"]):
            raise Invalid("INVALID_FIELD")
        ts, rcv = parse_ts(ev["ts"]), parse_ts(ev["received_at"])
        if ts is None or rcv is None or rcv < ts:
            raise Invalid("INVALID_FIELD")
        _check_fields(ev, TYPE_FIELDS[t])
    except Invalid as e:
        return e.code
    return None
