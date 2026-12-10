"""Hand-written fallback compiler for rule texts (RL §1.7 conventions), used only when both LLMs fail.

Strict by design: parse_rule() returns None unless the whole condition is understood, so it can never be
worse than "the rule never matches". Pipeline:
  1. mask quoted strings (values kept exactly), drop the outgoing-payment parenthetical, lower-case;
  2. read the outcome with compiler.extract_outcome() and cut the outcome phrases out of the text;
  3. tokenize the remaining condition into connectors (both / either / and / or / it is not the case that /
     "all of these:" / "any one of these:" / "N things:") and leaf phrases;
  4. recursive descent builds all/any/not; each leaf is classified into (fact, op, value) by keyword cues.
"""
import re

from .compiler import extract_outcome
from .keywords import FEATURES
from .phrases import PHRASE_RE, said

KIND_WORDS = r"(?:transfers?|mfs cash-?outs?|card payments?|bill payments?|logins?|log-ins?)"
REASON_RE = (r"(?:as (?:an? )?)?(?:account takeover|mule activity|social engineering scam|card testing|dormant reactivation)"
             r"|with no fraud reason")


class Fail(Exception):
    pass


# ------------------------------------------------------------------ masking
def _mask(text):
    vals = []

    def q(m):
        vals.append(m.group(1) if m.group(1) is not None else m.group(2))
        return " ⟦q%d⟧ " % (len(vals) - 1)
    t = re.sub(r'"([^"]*)"|“([^”]*)”', q, text)
    t = t.replace("’", "'")
    t = re.sub(r"\((?:an? |the )?(?:transfers?|transfer), [^)]*\)", " ", t, flags=re.I)  # outgoing-payment kinds
    t = re.sub(r"(?:an? )?transfers?,\s*(?:an? )?mfs cash-?outs?,\s*(?:an? )?card payments?,?\s*(?:or|and)\s*(?:an? )?bill payments?",
               " outgoing payments ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip()
    return t, vals


def _strip_outcome(t):
    pats = [
        r"(?:,\s*)?(?:and\s+)?(?:then\s+)?(?:approve|hold|decline)\s+it(?:\s+for\s+the\s+analysts)?(?:,?\s+(?:" + REASON_RE + r"))?",
        r"(?:,\s*)?(?:and\s+)?(?:" + REASON_RE + r")",
        r"(?:,\s*)?(?:and\s+)?(?:then\s+)?freeze\s+the\s+account",
        r"(?:[,;.]\s*)?(?:and\s+)?(?:then\s+)?(?:once\s+(?:that|it|this)\s+matches,?\s*)?(?:don't|do not|dont)\s+check\s+any\s+further\s+rules",
        r"(?:[,;.]\s*)?(?:and\s+)?(?:then\s+)?keep\s+checking\s+the\s+rest",
        r"once\s+(?:that|it|this)\s+matches,?",
    ]
    for p in pats:
        t = re.sub(p, " ", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,.;:")
    t = re.sub(r"^(?:if|when|whenever)\b[\s,]*", "", t, flags=re.I)
    t = re.sub(r",?\s*then$", "", t, flags=re.I).strip(" ,.;:")
    return t


# ------------------------------------------------------------------ values
ENUMS = [
    (r"\bsent by rtgs\b|\brtgs\b", "RTGS"), (r"\bnpsb\b", "NPSB"), (r"\bbeftn\b", "BEFTN"), (r"\binternal\b", "INTERNAL"),
    (r"\belderly\b", "ELDERLY"), (r"\bstudents?\b", "STUDENT"), (r"\bsalaried\b", "SALARIED"),
    (r"\bbusiness\b", "BUSINESS"), (r"\bexpat[_ ]famil(?:y|ies)\b", "EXPAT_FAMILY"), (r"\bgeneral\b", "GENERAL"),
    (r"\bonline\b", "ONLINE"), (r"\bpoint of sale\b|\bpos\b|\bin a shop\b", "POS"),
    (r"\bfraud\b", "FRAUD"), (r"\blegit\b", "LEGIT"),
]
AGE = [(r"60 or more|60 ~or~more|60\+|60 and over", "60+"), (r"18-25|18 to 25", "18-25"), (r"26-35|26 to 35", "26-35"),
       (r"36-45|36 to 45", "36-45"), (r"46-59|46 to 59", "46-59")]
TYPES = [(r"transfer", "TRANSFER"), (r"mfs cash-?out", "MFS_CASHOUT"), (r"card payment", "CARD_TXN"),
         (r"bill payment", "BILL_PAY"), (r"salary credit", "SALARY_CREDIT"), (r"incoming remittance", "REMITTANCE_IN")]


def _value(s, vals):
    s = s.strip(" ,.;:")
    m = re.match(r"^(?:the number\s+)?(-?\d+)(?:\s+(?:taka|minutes?|days?|percent|%|times?))?$", s)
    if m:
        return int(m.group(1))
    m = re.match(r"^(?:the string\s+)?⟦q(\d+)⟧$", s)
    if m:
        return vals[int(m.group(1))]
    if s in ("true", "false"):
        return s == "true"
    if s == "null":
        return None
    for p, v in AGE:
        if re.fullmatch(p.replace(" or more", " ~or~more"), s):
            return v
    for p, v in ENUMS:
        if re.fullmatch(r"(?:" + p + r")", s):
            return v
    raise Fail("value %r" % s)


def _list(s, vals):
    s = re.sub(r"^(?:these|the following)\s*:?\s*", "", s.strip())
    if re.search(r"empty list", s):
        return []
    parts = [p for p in re.split(r"\s*,\s*(?:or\s+|and\s+)?|\s+or\s+|\s+and\s+", s) if p.strip()]
    return [_value(p, vals) for p in parts]


# ------------------------------------------------------------------ leaf classification
def _window(s):
    m = re.search(r"(?:in|within|during|over) the (?:last |past )?(\d+) minutes before", s)
    return int(m.group(1)) if m else None


FILLER = (r"\b(?:the|this|that|a|an|of|for|on|in|at|by|is|was|are|were|be|been|used|its|it|event|event's|payment|"
          r"payment's|transfer|transfer's|cash-?outs?|cash|customer's|customer|account's|current|one|id|identifier|number|"
          r"code|who|which|paid|made|out|with|to|from|own|account|mfs|"
          r"or|less|than|more|greater|fewer|least|most|equal|equals|exactly|over|under|above|below|not|no|does|something|"
          r"other)\b")


def _tight(s, core, fact):
    """A generic event field only if the subject is just that noun plus filler words ("the card used", "the merchant").
    "The merchant's rating" / "the device trust level" (owner noun + a short attribute with no table word) is a concept
    the table does not define: an always-missing unknown.* leaf, so it still works under "not" and inside "either ... or"
    (BUG-H1). Anything else that is not just the noun fails the whole rule (W-17), and the LLM decides."""
    rest = re.sub(r"\b(?:for|in|on|during|of|with|at) (?:this|the current|the) (?:card payment|bill payment|"
                  r"log-?in(?: attempt)?|transaction|purchase|withdrawal|(?:mfs )?cash-?out|transfer|payment|event|one)\b", " ", s)
    rest = re.sub(core, " ", rest)
    rest = re.sub(r"⟦q\d+⟧|-?\d+", " ", rest)
    rest = re.sub(FILLER, " ", rest)
    words = re.findall(r"[a-z]+", rest)
    if not words and fact:
        return fact
    # an undefined attribute is said right after its owner noun: "merchant's rating", "device trust level"
    m = re.search(core, s)
    if words and len(words) <= 3 and not re.search(CUE_WORDS, " ".join(words)) and m \
            and re.match(r"\s+" + r"\s+".join(words) + r"\b", s[m.end():]):
        owner = re.findall(r"[a-z]+", m.group(0).replace("'s", ""))
        return "unknown." + "_".join(owner + words)
    raise Fail("not just %s: %r" % (fact or "a table field", s))


CUE_WORDS = (r"\b(?:transfers?|cash-?outs?|cards?|bills?|log(?:in|ins|ged)?|devices?|sim|password|payees?|memo|amount|"
             r"balance|hour|merchant|agents?|segment|rail|age|geo|place|city|district|verdict|beneficiary|salary|"
             r"remittance|outgoing|minutes|days|active|opened|tonight)\b")


def _fact(s):
    """Map the leaf's subject words to one keyword (or an unknown.* fact)."""
    s = re.sub(r"\bdistinct\b", "different", s)
    s = re.sub(r"\bcash outs?\b|\bcash withdrawals?\b", "cash-outs", s)
    w = _window(s)
    inc = said(s) is True                       # same wording table as the compile guard (app/phrases.py)
    out_kinds = "outgoing payment" in s
    if re.search(r"\bsim\b", s) and re.search(r"swap|replac", s):
        return "f.mins_since_sim_swap"
    if "password" in s and "reset" in s:
        if re.search(r"\bthis (?:password )?reset\b", s) and not re.search(r"latest|last|previous|earlier|most recent", s):
            return "event.method" if re.search(r"method|how|\bway\b|done by|made (?:by|through|via)|was (?:done |made )?(?:by|through|via)", s) else "unknown.reset"
        if re.search(r"method|how|\bway\b|done by|made (?:by|through|via)|was (?:done |made )?(?:by|through|via)", s):
            return "f.last_reset_method"
        return "f.mins_since_reset"
    if re.search(r"\bold device\b", s):
        return "event.old_device_id"
    if re.search(r"(?:latest|last|previous|earlier|most recent)\b.*\bdevice change|new device|device (?:the customer |they |he |she )?"
                 r"(?:last |most recently )?(?:changed|switched|moved) to|changed (?:their |the |his |her )?device to", s) \
            and not re.search(r"minutes|\bago\b|since", s):
        if re.search(r"\bthis (?:device )?change\b", s) and not re.search(r"latest|last|previous|earlier|most recent", s):
            return "event.new_device_id"
        return "f.new_device"
    if re.search(r"changed (?:their |the |his |her )?device|device change|device (?:was |has been )?(?:changed|switched)", s):
        return "f.mins_since_device_change"
    if re.search(r"fail(?:ed)? (?:to )?log|unsuccessful log", s) or "failed login" in s:
        if w is None:
            return "f.mins_since_fail"
        if "device" in s:
            return "f.dev_fail_30m" if w == 30 else "unknown.dev_fail_%dm" % w
        if w == 25:
            return "f.failed_25m"
        return "f.failed_logins_%dm" % w if w in (20, 30, 45, 60) else "unknown.failed_logins_%dm" % w
    if re.search(r"success\w* log|logged in successfully|last (?:successful )?login", s) and w is None:
        return "f.mins_since_login"
    biggest = bool(re.search(r"\b(?:largest|biggest|highest|maximum|max)\b", s))
    if "⟨big⟩" in s and "device" in s:
        return "f.dev_big_60m" if w == 60 else "unknown.dev_big"
    if "⟨small⟩" in s and "card" in s:
        return "f.small_card_10m" if w == 10 else "unknown.small_card"
    if re.search(r"different (?:mfs )?agents", s):
        return "f.agents_90m" if w == 90 else "unknown.agents"
    if re.search(r"different (?:sending )?accounts|different senders|different accounts", s) and "payee" in s:
        if w == 15:
            return "f.senders_15m"
        if w == 30:
            return "f.cp_senders_30m"
        if w == 60:
            return "f.senders_to_cp_60m" if inc else "f.payers_60m"
        return "unknown.senders"
    if re.search(r"different customers|different people", s) and "device" in s:
        return "f.dev_people_60m" if w == 60 else "unknown.dev_people"
    if re.search(r"different devices", s):
        return "f.devices_60m" if w == 60 else "unknown.devices"
    if re.search(r"cash-?outs?", s) and w is not None and not out_kinds:
        if re.search(r"10000", s) and "device" in s:
            return "f.dev_big_60m" if w == 60 else "unknown.dev_big"
        if biggest:
            return "f.cash_max_45m" if w == 45 else "unknown.cash_max"
        if "customer" in s and "account" not in s:
            return "f.cash_count_60m" if w == 60 else "unknown.cash_count"
        return "f.cashouts_10m" if w == 10 else ("f.cash_count_60m" if w == 60 else "unknown.cashouts")
    if re.search(r"card payments?|\bcard\b", s) and w is not None and not out_kinds:
        if biggest:
            return {30: "f.card_max_30m", 120: "f.card_max_120m"}.get(w, "unknown.card_max")
        if re.search(r"100 taka ~or~less|at most 100|no more than 100|small", s):
            return "f.small_card_10m" if w == 10 else "unknown.small_card"
        return {5: "f.card_cnt_5m", 10: "f.card_count_10m", 15: "f.card_txn_15m", 30: "f.card_30m"}.get(w, "unknown.card_count")
    if re.search(r"bill payments?|\bbills\b", s) and w is not None and not out_kinds:
        return "f.bills_20m" if w == 20 else "unknown.bills"
    if re.search(r"transfers?", s) and w is not None and not out_kinds:
        if biggest:
            return "f.tr_max_60m" if w == 60 else "unknown.tr_max"
        if re.search(r"never paid|new payees?", s):
            return "f.out_new_sum_90m" if w == 90 else "unknown.out_new_sum"
        if re.search(r"log", s):
            return "f.cust_amt_60m" if w == 60 else "unknown.cust_amt"
    if out_kinds:
        if w is None:
            if re.search(r"ago|since", s):
                return "f.mins_since_out"
            raise Fail("outgoing without window")
        if re.search(r"\b(?:sum|total|add\w* up|amounts?|taka)\b", s):
            if inc and w == 30:
                return "f.out_sum_30m_inc"
            return "f.out_sum_%dm" % w if w in (15, 30, 60, 90) else "unknown.out_sum_%dm" % w
        if w == 60:
            return "f.out_cnt_60m"
        return "f.out_count_%dm" % w if w in (10, 15, 20, 25, 30) else "unknown.out_count_%dm" % w
    if w is not None:
        raise Fail("windowed subject matched no feature: %r" % s)
    if re.search(r"never paid|not paid .* before|new payee|paid before|payee is new", s):
        return "counterparty.is_new"
    if re.search(r"first paid|started paying|first sent money", s):
        return "event.counterparty.first_seen" if re.search(r"\bdate\b", s) else "counterparty.first_seen_days"
    if "confirmed" in s and "fraud" in s:
        return "counterparty.confirmed_fraud"
    if "beneficiary" in s and re.search(r"minutes|ago", s):
        return "counterparty.mins_since_beneficiary_add"
    if re.search(r"percent|percentage", s) and "average" in s:
        return "txn.amount_pct_of_monthly_avg"
    if re.search(r"usual (?:place|city|district|location)|home (?:place|city|district|geo)", s):
        return "txn.geo_is_home"
    if re.search(r"\bhour\b", s):
        return "txn.hour"
    if re.search(r"available balance|available to spend|could still spend|can still spend|\bbalance\b", s):
        return "account.balance"
    if "average monthly" in s:
        return "event.customer.avg_monthly_out"
    if re.search(r"\bmemo\b", s):
        if re.search(r"(?:latest|last|previous|most recent) (?:earlier )?(?:transfer|outgoing)", s):
            return "f.last_out_memo" if re.search(r"cash-?out", s) else "f.last_memo"
        return "event.memo"
    if re.search(r"segment|elderly|students?|salaried|expat", s):
        return "event.customer.segment"
    if re.search(r"age band|aged|\bage\b", s) and "account" not in s \
            and not re.search(r"\b(?:agent|merchant|payee|device|card|beneficiary|biller)\b", s):   # W-23
        return "event.customer.age_band"
    if re.search(r"\brail\b|sent by|sent over|sent via", s):
        return "event.rail"
    if "merchant" in s:
        if re.search(r"countr", s):
            return "event.merchant.country"
        if re.search(r"categor|sells", s):
            return "event.merchant.category"
        return _tight(s, r"\bmerchant(?:'s)?\b", "event.merchant.id")
    if re.search(r"entry mode|online|point of sale", s):
        return "event.entry_mode"
    if re.search(r"biller|kind of bill|bill categor", s):
        return "event.biller_category"
    if re.search(r"beneficiary|saved payee|payee (?:being )?(?:saved|added)", s):
        if "bank" in s:
            return "event.beneficiary.bank"
        if "name" in s:
            return "event.beneficiary.name"
        return "event.beneficiary.account_id"
    if "payee" in s:
        if "bank" in s:      # W-23: "the payee's bank branch" is not the bank
            return _tight(s, r"\bpayee(?:'s)? bank\b|\bpayee(?:'s)?\b|\bbank\b", "event.counterparty.bank")
        if "name" in s:
            return _tight(s, r"\bpayee(?:'s)? name\b|\bpayee(?:'s)?\b|\bname\b", "event.counterparty.name")
        if "account" in s:
            return _tight(s, r"\bpayee(?:'s)?(?: account)?\b|\baccount\b", "event.counterparty.account_id")
        return _tight(s, r"\bpayee(?:'s)?\b", None)
    if re.search(r"login (?:worked|succeeded|was successful)|whether the login", s):
        return "event.success"
    if re.fullmatch(r"(?:the |this )?customer(?:'s)?(?: is| is not equal to| is something other than| does not equal)?",
                    s.strip()):
        return "event.customer.id"
    if re.search(r"\bverdict\b", s):
        return "event.ref_seq" if re.search(r"\bseq\b|which event|earlier event", s) else "event.verdict"
    if re.search(r"remittance", s):
        return "event.source_country" if re.search(r"countr|came from|comes from|sent from|where", s) else "unknown.remittance"
    if re.search(r"salary", s) and re.search(r"paid (?:by|the salary)|who paid|employer|payer|source|came from|comes from", s):
        return "event.source"
    if re.search(r"\b(?:mfs )?agent\b", s):
        return _tight(s, r"\b(?:mfs )?agent(?:'s)?\b", "event.agent_id")
    if re.search(r"\bcustomer(?:'s)? (?:id|identifier)\b|\bcustomer is ⟦", s):
        return _tight(s, r"\bcustomer(?:'s)?\b", "event.customer.id")
    if re.search(r"\b(?:own account|account id|customer's account|account number)\b", s) and "payee" not in s \
            and not re.search(r"opened|account age|days old|active", s):
        return _tight(s, r"\b(?:own account|account id|customer's account|account number)\b", "event.account_id")
    if re.search(r"entry mode|\bonline\b|point of sale", s):
        return "event.entry_mode"
    if re.search(r"\bcard (?:used|id|number)\b|\bthe card\b", s):
        return _tight(s, r"\bcard(?:'s)?\b", "event.card_id")
    if re.search(r"\bdevice\b", s):
        return _tight(s, r"\bdevice(?:'s)?\b", "event.device_id")
    if re.search(r"account was opened|account age|days old|opened (?:the|their|his|her|this) account", s):
        return "event.customer.account_age_days"
    if re.search(r"last active|inactive|dormant|been active|active for|was active", s):
        return "event.customer.last_active_days"
    if re.search(r"\b(?:place|geo|city|district)\b", s):
        return "event.geo"
    if re.search(r"\bamount\b", s):
        return "event.amount"
    if re.search(CUE_WORDS, s):
        raise Fail("subject names a table concept but matched no keyword: %r" % s)
    words = re.findall(r"[a-z]+", s)
    return "unknown." + "_".join(words[:6])          # concept not in the keyword table -> always missing


COMPARATORS = [
    (r"\b(?:is|are) missing ~or~null\b", "is_missing"),
    (r"\bcontains any of (?:these|the following)?,?\s*(?:ignoring case)?\s*:?\s*(?P<v>.+)$", "contains_any"),
    (r"\b(?:is|are|sells|was|were) none of:?\s*(?P<v>.+)$", "not_in"),
    (r"\bnone of an empty list.*$", "not_in_empty"),
    (r"\b(?:is|are|sells|was|were) one of:?\s*(?P<v>.+)$", "in"),
    (r"\bone of an empty list.*$", "in_empty"),
    (r"\b(?:is not equal to|is something other than|does not equal)\s+(?P<v>.+)$", "neq"),
    (r"(?P<v>-?\d+)(?:\s+[a-z'-]+){0,3}\s+~or~more\b", "gte"),
    (r"\bat least\s+(?P<v>-?\d+)", "gte"),
    (r"(?P<v>-?\d+)(?:\s+[a-z'-]+){0,3}\s+~or~less\b", "lte"),
    (r"\bno more than\s+(?P<v>-?\d+)", "lte"),
    (r"\bmore than\s+(?P<v>-?\d+)", "gt"),
    (r"\bless than\s+(?P<v>-?\d+)", "lt"),
    (r"\b(?:is equal to|equals|is exactly|is|was|were|was (?:done|made|paid|sent) (?:by|through|via|with|over)|"
     r"is (?:done|made|paid|sent) (?:by|through|via|with|over)|sells|came from|comes from|showed(?: hour)?|"
     r"shows(?: hour)?|(?:was|is) at hour)(?: the method| the value)?"
     r"\s+(?P<v>(?:the number |the string )?(?:-?\d+|⟦q\d+⟧|true|false|null))(?=\s|$|[,.;])", "eq"),
]


def _home(leaf):
    v = leaf["value"]
    if leaf["fact"] == "txn.geo_is_home" and (isinstance(v, str) or (isinstance(v, list) and any(isinstance(x, str) for x in v))):
        leaf["fact"] = "event.customer.home_geo"
    return leaf


# fixed filters inside a feature's definition are not the rule's comparison: f.dev_big_60m (amount >= 10000),
# f.small_card_10m (amount <= 100). Only inside a windowed leaf about a device / a card, after "of"/"worth"/"for".
BIG_RE = r"\b(?:of|worth|for) (?:at least 10000(?: taka)?|10000(?: taka)? ~or~more|more than 9999(?: taka)?)(?: each)?"
SMALL_RE = r"\b(?:of|worth|for) (?:no more than 100(?: taka)?|100(?: taka)? ~or~less|at most 100(?: taka)?|less than 101(?: taka)?)(?: each)?"


def _leaf(s, vals):
    s = s.strip(" ,.;:")
    if _window(s) is not None:
        if "device" in s:
            s = re.sub(BIG_RE, " ⟨big⟩ ", s)
        if "card" in s:
            s = re.sub(SMALL_RE, " ⟨small⟩ ", s)
    if re.fullmatch(r"all of an empty list of conditions(?: (?:are|is) met)?", s):
        return {"all": []}
    if re.fullmatch(r"(?:any|any one|one) of an empty list of conditions(?: (?:are|is) met)?", s):
        return {"any": []}
    for p, v in AGE:                       # "aged 60 or more" names the age band "60+", not a number
        if re.search(r"aged " + p.replace(" or more", " ~or~more"), s):
            return {"fact": "event.customer.age_band", "op": "neq" if re.search(r"\bnot\b", s) else "eq", "value": v}
    # booleans said as a statement: "the payee has been confirmed as a fraudster", "it's a transfer to a new payee"
    for pat, op in COMPARATORS:
        m = re.search(pat, s)
        if not m:
            continue
        subj = s[:m.start()] + " " + s[m.end():] if op not in ("gte", "lte", "gt", "lt") else s
        if op == "is_missing":
            return {"fact": _fact(subj), "op": "is_missing", "value": None}
        if op in ("in_empty", "not_in_empty"):
            return {"fact": _fact(subj), "op": op.split("_empty")[0], "value": []}
        if op in ("in", "not_in", "contains_any"):
            subj = re.sub(r"\s*(?:\b(?:is|are|was|were)\s+)?\b(?:one|none) of:?\s*$|\s*\bcontains any of.*$", "", s[:m.start("v")])
            return _home({"fact": _fact(subj), "op": op, "value": _list(m.group("v"), vals)})
        if op in ("gte", "lte", "gt", "lt"):
            return {"fact": _fact(s), "op": op, "value": int(m.group("v"))}
        v = _value(m.group("v"), vals)
        return _home({"fact": _fact(s[:m.start("v")] + " " + s[m.end("v"):]), "op": op, "value": v})
    # statements without a comparator
    if re.search(r"it'?s a transfer to a payee|never paid|new payee|payee is new|is new to (?:the|this) customer", s) \
            and "not" not in s and _window(s) is None:
        return {"fact": "counterparty.is_new", "op": "eq", "value": True}
    if "confirmed" in s and "fraud" in s:
        return {"fact": "counterparty.confirmed_fraud", "op": "eq", "value": True}
    if re.search(r"usual (?:place|city|district|location)|home (?:city|district|place)", s):
        return {"fact": "txn.geo_is_home", "op": "eq", "value": not re.search(r"\bnot\b|outside|away from", s)}
    if re.search(r"login (?:worked|succeeded)|logged in successfully", s):
        return {"fact": "event.success", "op": "eq", "value": True}
    for p, v in AGE:
        if re.search(r"aged " + p, s):
            return {"fact": "event.customer.age_band", "op": "eq", "value": v}
    m = re.match(r"^(?:it is|it's|this is|the event is) an? (.+)$", s)
    if m:
        for p, v in TYPES:
            if re.match(p, m.group(1)):
                if re.search(r"online", m.group(1)):
                    return {"all": [{"fact": "event.type", "op": "eq", "value": v},
                                    {"fact": "event.entry_mode", "op": "eq", "value": "ONLINE"}]}
                return {"fact": "event.type", "op": "eq", "value": v}
    for p, v in ENUMS:
        if re.search(p, s) and re.search(r"segment|customer|sent by|rail|entry|card|verdict", s):
            return {"fact": _fact(s), "op": "eq", "value": v}
    raise Fail("leaf %r" % s)


# ------------------------------------------------------------------ structure
TOK_RE = re.compile(
    r"(?P<not>\bit is not the case that\b)"
    r"|(?P<allintro>\b(?:all of (?:these|the following)(?: (?:are true|hold|conditions are met))?|(?:two|three|four|five|six|these) things(?: (?:come together|are (?:all |both )?true|(?:all |both )?hold))?)\s*:)"
    r"|(?P<anyintro>\b(?:any one of (?:these|the following)|any of (?:these|the following)|at least one of (?:these|the following))(?: (?:is true|holds|conditions))?\s*:)"
    r"|(?P<both>\bboth\b)|(?P<either>\beither\b)"
    r"|(?P<ontop>,?\s*and on top of (?:both of )?(?:those|that|these)(?: two)?,?)"
    r"|(?P<sep>\s*[;,]\s*(?:and|or)?\s*)"
    r"|(?P<and>\s+and\s+)|(?P<or>\s+or\s+)")


def _tokens(t):
    out, pos = [], 0
    for m in TOK_RE.finditer(t):
        if m.start() > pos and t[pos:m.start()].strip():
            out.append(("leaf", t[pos:m.start()].strip()))
        kind = m.lastgroup
        if kind == "sep":
            txt = m.group(0)
            out.append(("sep", "or" if re.search(r"\bor\b", txt) else ("and" if re.search(r"\band\b", txt) else "")))
        elif kind == "ontop":
            out.append(("sep", "and"))
        else:
            out.append((kind, m.group(0)))
        pos = m.end()
    if t[pos:].strip():
        out.append(("leaf", t[pos:].strip()))
    return out


ELLIPTIC = (r"(?:it is |is |it's )?(?:-?\d+(?: [a-z]+)? ~or~(?:more|less)|at least -?\d+|no more than -?\d+|more than -?\d+|"
            r"less than -?\d+)(?: [a-z]+)?")

def _is_value(s, vals):
    try:
        _value(s, vals)
        return True
    except Fail:
        return False


class _P:
    def __init__(self, toks, vals):
        self.t, self.i, self.vals, self.last_fact, self.prev_conn = toks, 0, vals, None, None

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        if tok[0] in ("and", "or", "sep"):
            self.prev_conn = tok[0] if tok[0] != "sep" else (tok[1] or "sep")
        elif tok[0] is not None:
            self.prev_conn = None if tok[0] != "leaf" else self.prev_conn
        return tok

    def item(self):
        k, v = self.peek()
        if k == "not":
            self.take()
            return {"not": self.item()}
        if k == "both":
            self.take()
            a = self.item()
            self._expect_conn("and")
            b = self.item()
            return {"all": [a, b]}
        if k == "either":
            self.take()
            a = self.item()
            self._expect_conn("or")
            b = self.item()
            return {"any": [a, b]}
        if k == "allintro":
            self.take()
            return {"all": self.seq_items()}
        if k == "anyintro":
            self.take()
            return {"any": self.seq_items()}
        if k == "leaf":
            self.take()
            # a leaf may legitimately contain "and"/"or" inside a value list: glue following list parts
            text = v
            while self.peek()[0] in ("sep", "or", "and") and re.search(r"(?:one of|none of|any of these.*:)\s*.*$", text) \
                    and self.i + 1 < len(self.t) and self.t[self.i + 1][0] == "leaf" \
                    and _is_value(self.t[self.i + 1][1], self.vals):
                sep = self.take()
                text += ", " + self.take()[1]
                _ = sep
            if self.last_fact and self.prev_conn == "and" and re.fullmatch(ELLIPTIC, text):   # "X is 0 or more and less than 5"
                leaf = _leaf("the zzz " + text, self.vals)
                leaf["fact"] = self.last_fact
                return leaf
            leaf = _sane(_leaf(text, self.vals), text)
            self.last_fact = leaf.get("fact")
            return leaf
        raise Fail("unexpected %r" % (k,))

    def _expect_conn(self, word):
        k, v = self.take()
        if k == word or (k == "sep" and v in (word, "")):
            if k == "sep" and v == "" and self.peek()[0] == word:
                self.take()
            return
        raise Fail("expected %s got %r" % (word, (k, v)))

    def seq_items(self):
        items = [self.item()]
        while self.peek()[0] in ("sep", "and", "or"):
            self.take()
            if self.peek()[0] in ("and", "or"):
                self.take()
            items.append(self.item())
        return items

    def top(self):
        items, conns = [self.item()], set()
        while self.peek()[0] is not None:
            k, v = self.take()
            if k == "sep":
                if self.peek()[0] in ("and", "or"):
                    k, v = self.take()
                    conns.add(k)
                elif v:
                    conns.add(v)
            elif k in ("and", "or"):
                conns.add(k)
            else:
                raise Fail("bad connector %r" % k)
            items.append(self.item())
        if len(items) == 1:
            return items[0]
        if conns == {"or"}:
            return {"any": items}
        if conns <= {"and"}:
            return {"all": items}
        raise Fail("mixed and/or at top level")


def parse_condition(text):
    masked, vals = _mask(text)
    cond = _strip_outcome(masked)
    low = re.sub(r"⟦Q(\d+)⟧", r"⟦q\1⟧", cond.lower())
    if not low:
        return {"all": []}
    if re.fullmatch(r"(?:all of an empty list of conditions(?: are met)?|every(?:thing| payment| event)?)(?:,? which is always true)?", low):
        return {"all": []}
    if re.fullmatch(r"any of an empty list of conditions(?: is met)?(?:,? which is never true)?", low):
        return {"any": []}
    low = _protect(low).strip(" ,.;:")
    p = _P(_tokens(low), vals)
    return p.top()


def _protect(t):
    """Glue phrases whose 'or'/'and'/',' are not connectors."""
    t = re.sub(r"\s+or\s+(more|less|null|later|earlier)\b", r" ~or~\1", t)
    kind = r"(?:an? )?(?:transfers?|logins?|log-ins?|logged in|made transfers|mfs cash-?outs?|cash-?outs?|card payments?|bill payments?)"
    t = re.sub(r"\b(" + kind + r")\s+(and|or)\s+(" + kind + r")\b", r"\1 ~\2~ \3", t)
    t = re.sub(r",?\s*\b(?:on|by|according to) a (?:calendar|clock) in dhaka\b,?", " in dhaka ", t)
    t = PHRASE_RE.sub(r" \1 ", t)               # "counting this payment", "but not this transfer", ... (app/phrases.py)
    t = re.sub(r"\b(city|district|town|place|area) (or|and) (city|district|town|place|area)\b", r"\1 ~\2~ \3", t)
    t = re.sub(r",\s*((?:in|during) the (?:last |past )?\d+ minutes before)", r" \1", t)
    t = re.sub(r",\s+(is|are|was|were|has been|have been|totals?|adds? up to|amounts? to|comes? to|reache[sd]) ", r" \1 ", t)
    t = re.sub(r"(^|[,:;]\s*)((?:in|during) the (?:last |past )?\d+ minutes before this \w+),\s*", r"\1\2 ", t)
    t = re.sub(r"\b(contains any of these),\s*(ignoring case)", r"\1 \2", t)
    t = re.sub(r"\b(which is (?:never|always) true)", r"", t)
    t = re.sub(r"\s+", " ", t)
    return t


_NUMERIC_AGG = ("count", "sum", "max", "mins_since", "distinct")
_CMP_WORDS = re.compile(r"_(?:less|more|than|least|most|fewer|greater|over|under|above|below)(?:_|$)")
_AMOUNT_FILTERED = ("f.dev_big_60m", "f.small_card_10m")    # counts whose definition has a Taka threshold


def _sane(leaf, text):
    """W-22: a cheap type/unit check on a parsed leaf. A wrong tree is worse than None (under "not" it becomes always
    true), so these give up and let the rule go to the LLM / never-match instead."""
    f = leaf.get("fact")
    if not isinstance(f, str):
        return leaf
    spec = FEATURES.get(f)
    if spec and str(spec["agg"]).split(":")[0] in _NUMERIC_AGG:
        vals = leaf["value"] if isinstance(leaf.get("value"), list) else [leaf.get("value")]
        if leaf["op"] != "is_missing" and any(isinstance(v, (str, bool)) for v in vals):
            raise Fail("text value on a numeric keyword %s" % f)                          # J2
        if re.search(r"\btaka\b", text) and str(spec["agg"]).split(":")[0] in ("count", "distinct", "mins_since") \
                and f not in _AMOUNT_FILTERED:
            raise Fail("a Taka amount compared with %s" % f)                              # J1
    if f.startswith("unknown.") and _CMP_WORDS.search(f):
        raise Fail("comparison words inside the subject: %s" % f)                         # J3
    return leaf


def parse_rule(text):
    """Return {"when", "then", "stop"} or None if the text is not fully understood."""
    out = extract_outcome(text)
    if out["decision"] is None or out["reason"] is None or out["stop"] is None:
        return None
    try:
        when = parse_condition(text)
    except Fail:
        return None
    from .compiler import _rename_bad, _window_mismatch       # W-15: undefined window / include-current -> missing
    bad = _window_mismatch(text, when)
    if bad:
        when = _rename_bad(when, bad)
    return {"when": when, "then": {"decision": out["decision"], "reason": out["reason"],
                                   "freeze": bool(out["freeze"] and out["decision"] == "DECLINE")},
            "stop": out["stop"]}
