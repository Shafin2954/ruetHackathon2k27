"""W-25: multi-rule combination (organizer clarification, Discord 20:31).

The strictest matched decision wins (DECLINE > HOLD > APPROVE); reason_codes holds only the reasons of matched rules whose
decision is that winning decision (evaluation order, duplicates removed, NONE dropped, ["NONE"] if empty);
matched_rules still lists every matched rule.

Run: python -X utf8 tests/test_core_combine.py   (or pytest)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from app.evaluator import run_rules  # noqa: E402

T = {"all": []}            # always true
F = {"any": []}            # always false
DEFAULT = {"decision": "APPROVE", "reason": "NONE"}


def rule(i, decision, reason, when=T, stop=False):
    return {"id": i, "when": when, "then": {"decision": decision, "reason": reason, "freeze": False}, "stop": stop}


CASES = [
    ("HOLD ATO + DECLINE CARD_TESTING -> only the DECLINE reason",
     [rule("R1", "HOLD", "ACCOUNT_TAKEOVER"), rule("R2", "DECLINE", "CARD_TESTING")],
     ("DECLINE", ["CARD_TESTING"], ["R1", "R2"])),
    ("DECLINE first, HOLD later -> same answer, order of matched_rules kept",
     [rule("R1", "DECLINE", "CARD_TESTING"), rule("R2", "HOLD", "ACCOUNT_TAKEOVER")],
     ("DECLINE", ["CARD_TESTING"], ["R1", "R2"])),
    ("two DECLINE reasons in evaluation order, HOLD reason left out",
     [rule("R1", "DECLINE", "MULE_ACTIVITY"), rule("R2", "HOLD", "CARD_TESTING"), rule("R3", "DECLINE", "ACCOUNT_TAKEOVER")],
     ("DECLINE", ["MULE_ACTIVITY", "ACCOUNT_TAKEOVER"], ["R1", "R2", "R3"])),
    ("duplicate winning reasons once",
     [rule("R1", "HOLD", "MULE_ACTIVITY"), rule("R2", "HOLD", "MULE_ACTIVITY")],
     ("HOLD", ["MULE_ACTIVITY"], ["R1", "R2"])),
    ("winning rules only say NONE -> [NONE] even if a weaker rule has a reason",
     [rule("R1", "HOLD", "MULE_ACTIVITY"), rule("R2", "DECLINE", "NONE")],
     ("DECLINE", ["NONE"], ["R1", "R2"])),
    ("APPROVE NONE + HOLD MULE -> HOLD [MULE_ACTIVITY]",
     [rule("R1", "APPROVE", "NONE"), rule("R2", "HOLD", "MULE_ACTIVITY")],
     ("HOLD", ["MULE_ACTIVITY"], ["R1", "R2"])),
    ("APPROVE with a fraud reason loses to HOLD",
     [rule("R1", "APPROVE", "DORMANT_REACTIVATION"), rule("R2", "HOLD", "MULE_ACTIVITY")],
     ("HOLD", ["MULE_ACTIVITY"], ["R1", "R2"])),
    ("non-matching rules play no part",
     [rule("R1", "DECLINE", "CARD_TESTING", when=F), rule("R2", "HOLD", "MULE_ACTIVITY")],
     ("HOLD", ["MULE_ACTIVITY"], ["R2"])),
    ("stop rule: later stricter rule never evaluated",
     [rule("R1", "HOLD", "MULE_ACTIVITY", stop=True), rule("R2", "DECLINE", "CARD_TESTING")],
     ("HOLD", ["MULE_ACTIVITY"], ["R1"])),
    ("nothing matched -> default",
     [rule("R1", "DECLINE", "CARD_TESTING", when=F)],
     ("APPROVE", ["NONE"], [])),
]


def test_combine():
    bad = []
    for name, rules, want in CASES:
        dec, rc, m = run_rules(rules, DEFAULT, {}.get)
        got = (dec, rc, [r["id"] for r in m])
        if got != want:
            bad.append("%s: got %r, want %r" % (name, got, want))
    assert not bad, "\n".join(bad)


if __name__ == "__main__":
    fails = 0
    for name, rules, want in CASES:
        dec, rc, m = run_rules(rules, DEFAULT, {}.get)
        got = (dec, rc, [r["id"] for r in m])
        ok = got == want
        fails += not ok
        print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok else "  got %r want %r" % (got, want)))
    print("combine (W-25): %d/%d" % (len(CASES) - fails, len(CASES)))
    sys.exit(1 if fails else 0)
