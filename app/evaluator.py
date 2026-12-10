"""Rule evaluation (RL §1.3, §1.4) and the decision combination (PS §8.2, §10.2 step 4).

A condition is exactly true or false; a missing/null/wrong-type fact makes every leaf false except is_missing.
"""
import unicodedata

SEVERITY = {"APPROVE": 1, "HOLD": 2, "DECLINE": 3}


def _is_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _jtype(v):
    if isinstance(v, bool):
        return "bool"
    if _is_num(v):
        return "num"
    if isinstance(v, str):
        return "str"
    if v is None:
        return "null"
    return "other"


def _norm(s):
    return unicodedata.normalize("NFC", s).lower()


def eval_leaf(op, fv, value):
    if op == "is_missing":
        return fv is None
    if fv is None:
        return False
    if op in ("eq", "neq"):
        if _jtype(fv) != _jtype(value) or _jtype(fv) == "other":
            return False
        return (fv == value) if op == "eq" else (fv != value)
    if op in ("gt", "gte", "lt", "lte"):
        if not (_is_num(fv) and _is_num(value)):
            return False
        return {"gt": fv > value, "gte": fv >= value, "lt": fv < value, "lte": fv <= value}[op]
    if op in ("in", "not_in"):
        if not isinstance(value, list) or _jtype(fv) == "other":
            return False
        found = any(_jtype(x) == _jtype(fv) and x == fv for x in value)
        return found if op == "in" else not found
    if op == "contains_any":
        if not isinstance(fv, str) or not isinstance(value, list):
            return False
        hay = _norm(fv)
        return any(isinstance(x, str) and _norm(x) in hay for x in value)
    return False


def eval_cond(cond, get):
    if "all" in cond:
        return all(eval_cond(c, get) for c in cond["all"])
    if "any" in cond:
        return any(eval_cond(c, get) for c in cond["any"])
    if "not" in cond:
        return not eval_cond(cond["not"], get)
    if cond.get("never"):            # placeholder for a rule we could not compile: never matches
        return False
    return eval_leaf(cond["op"], get(cond["fact"]), cond.get("value"))


def facts_read(cond, out):
    """Collect every fact keyword a condition reads."""
    if "all" in cond:
        for c in cond["all"]:
            facts_read(c, out)
    elif "any" in cond:
        for c in cond["any"]:
            facts_read(c, out)
    elif "not" in cond:
        facts_read(cond["not"], out)
    elif "fact" in cond:
        out.append(cond["fact"])
    return out


def combine(matched, default):
    """W-02 / W-25: how several matched rules give one decision. Kept in this one function.

    - No rule matched -> the ruleset default: decision + [default.reason].
    - Otherwise the strictest matched decision wins (DECLINE > HOLD > APPROVE).
    - reason_codes = reasons of the matched rules WHOSE DECISION IS THE WINNING DECISION, in evaluation order,
      duplicates removed, NONE dropped; ["NONE"] if nothing is left (organizer clarification, Discord 20:31).
      matched_rules (returned by run_rules) still lists every matched rule.
    """
    if not matched:
        return default["decision"], [default.get("reason") or "NONE"]
    decision = max((r["then"]["decision"] for r in matched), key=lambda d: SEVERITY.get(d, 0))
    reasons = []
    for r in matched:
        if r["then"]["decision"] != decision:
            continue
        rc = r["then"].get("reason") or "NONE"
        if rc != "NONE" and rc not in reasons:
            reasons.append(rc)
    return decision, reasons or ["NONE"]


def run_rules(compiled_rules, default, get):
    """compiled_rules: already filtered (enabled) and sorted. Returns (decision, reasons, matched_rules)."""
    matched = []
    for r in compiled_rules:
        if eval_cond(r["when"], get):
            matched.append(r)
            if r.get("stop"):
                break
    decision, reasons = combine(matched, default)
    return decision, reasons, matched
