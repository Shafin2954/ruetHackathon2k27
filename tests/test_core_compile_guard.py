"""Compile-policy and guard checks (owner: worker A). Offline: fake models, no network, no cost.

  python -X utf8 tests/test_core_compile_guard.py

1. W-15 window/include-current guard: never flags a hand-written expected tree of any tests/rules_corpus*.json
   (no false positives), and catches the LLM's window "snapping" seen by worker B.
2. Compile policy (app/compiler.py _compile_text): which layer answers when OpenAI is fine / slow / down and whether the
   hand parser understood the text; every case ends inside the 6 s budget.
"""
import asyncio
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
from app import compiler as C  # noqa: E402
import test_rules_corpus as T  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + str(detail)))
    if not ok:
        FAILS.append(name)


def guard_tests():
    fp = [(i["text"][:100], sorted(C._window_mismatch(i["text"], i["when"])))
          for i in T.CORPUS if i["when"] is not None and C._window_mismatch(i["text"], i["when"])]
    check("guard: no expected tree of the corpora is flagged (%d trees)" % sum(1 for i in T.CORPUS if i["when"]), not fp, fp[:3])
    snaps = [
        ("If this card made 3 or more card payments in the 20 minutes before this one, hold it as card testing and "
         "keep checking the rest.", "f.card_30m", "unknown.card_count"),
        ("If 3 or more different accounts sent transfers to this same payee in the 15 minutes before this one, "
         "counting this transfer, hold it as mule activity and keep checking the rest.", "f.senders_to_cp_60m", "f.senders_15m"),
        ("If the total of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 30 "
         "minutes before this one, not counting this one, is 5000 or more, hold it as mule activity and keep checking "
         "the rest.", "f.out_sum_30m_inc", "f.out_sum_30m"),
        ("If, counting this payment, the sum of this account's outgoing payments (transfers, MFS cash-outs, card payments "
         "or bill payments) in the 30 minutes before this one is 60000 Taka or more, and, not counting this payment, the "
         "number of outgoing payments in the 10 minutes before this one is 2 or more, hold it as mule activity and keep "
         "checking the rest.", "f.out_sum_30m", None),
    ]
    for text, llm_fact, want in snaps:
        caught = C._window_mismatch(text, {"fact": llm_fact, "op": "gte", "value": 3}) == {llm_fact}
        hand = (C._hand(text) or {}).get("when", {}).get("fact")
        check("guard: catches LLM %s; parser gives %s" % (llm_fact, want), caught and (want is None or hand == want),
              (caught, hand))
    # W-21: flag only on a clear contradiction. Silence trusts the tree, even for a keyword with a non-counting twin
    # (a regex that misses a new synonym must not turn a correct LLM tree into never-match).
    trusted = [
        ("If the number of different accounts that sent transfers to this payee in the 60 minutes before this one is "
         "3 or more, hold it as mule activity and keep checking the rest.", "f.senders_to_cp_60m"),
        ("If the number of outgoing payments (transfers, MFS cash-outs, card payments or bill payments) from this account "
         "in the 10 minutes before this one is 2 or more, and, counting this payment, the sum of this account's outgoing "
         "payments (transfers, MFS cash-outs, card payments or bill payments) in the 30 minutes before this one is 60000 "
         "Taka or more, hold it as an account takeover and keep checking the rest.", "f.out_sum_30m_inc"),
        ("If the sum of this account's outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the "
         "30 minutes before this one (counting this payment) is 60000 Taka or more, hold it as an account takeover and "
         "keep checking the rest.", "f.out_sum_30m_inc"),
    ]
    for text, llm_fact in trusted:
        flagged = C._window_mismatch(text, {"fact": llm_fact, "op": "gte", "value": 3})
        check("guard (W-21): trusts %s: %s" % (llm_fact, text[:60]), not flagged, flagged)


GOOD = "If the amount is 5000 Taka or more, hold it as mule activity and keep checking the rest."
UNREAD = "Should the sum exceed 5000 Taka, hold it as mule activity and keep checking the rest."   # not desk wording
SNAP = ("If this card made 3 or more card payments in the 20 minutes before this one, hold it as card testing and keep "
        "checking the rest.")


async def policy(text, mode, llm_fact="event.amount"):
    calls = []

    async def fake(t, model, deadline, outcome):
        calls.append(model)
        if mode == "allslow" or (mode == "slow" and model == C.MODEL):
            await asyncio.sleep(30)
        if mode == "err" and model == C.MODEL:
            raise RuntimeError("openai down")
        return {"when": {"fact": llm_fact, "op": "gte", "value": 1}, "then": {"decision": "HOLD", "reason": "NONE",
                "freeze": False}, "stop": False, "source": "llm:" + model}
    real = C._try_model
    C._try_model = fake
    try:
        t0 = time.monotonic()
        r = await C._compile_text(text, time.monotonic() + 6)
        return (r or {}).get("source"), sorted(set(calls)), round(time.monotonic() - t0, 1), (r or {}).get("when")
    finally:
        C._try_model = real


def policy_tests():
    os.environ.pop("RULES_LLM", None)
    gem = C.FALLBACK_MODEL
    cases = [
        ("parser has tree, OpenAI ok -> OpenAI", GOOD, "ok", lambda r: r[0] == "llm:" + C.MODEL and gem not in r[1]),
        ("parser has tree, OpenAI hangs -> parser at 4.5 s, no Gemini", GOOD, "slow",
         lambda r: r[0] == "hand" and gem not in r[1] and r[2] <= C.PRIMARY_ALONE_S + 0.3),
        ("parser has tree, OpenAI down -> parser now, no Gemini", GOOD, "err", lambda r: r[0] == "hand" and gem not in r[1]),
        ("parser can't read, OpenAI hangs -> Gemini after 2.5 s", UNREAD, "slow", lambda r: r[0] == "llm:" + gem),
        ("parser can't read, OpenAI down -> Gemini", UNREAD, "err", lambda r: r[0] == "llm:" + gem),
        ("parser can't read, both hang -> None by 6 s", UNREAD, "allslow", lambda r: r[0] is None and r[2] <= 6.3),
    ]
    for name, text, mode, ok in cases:
        r = asyncio.run(policy(text, mode))
        check("policy: " + name, ok(r), r)
    r = asyncio.run(policy(SNAP, "ok", llm_fact="f.card_30m"))
    check("policy: LLM snaps 20-min card window -> parser's unknown.* used", r[0] == "hand:repair"
          and r[3]["fact"].startswith("unknown."), r)


if __name__ == "__main__":
    import logging
    logging.disable(logging.CRITICAL)
    guard_tests()
    policy_tests()
    print("compile guard/policy: %s" % ("OK" if not FAILS else "FAIL %s" % FAILS))
    sys.exit(1 if FAILS else 0)
