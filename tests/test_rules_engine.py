"""Task B-3: engine-level `facts` check, offline (RULES_LLM=off, hand parser) and deterministic. Owner: worker B.

  .venv/bin/python -X utf8 tests/test_rules_engine.py

Drives app.engine.Night directly (no HTTP, no sequencer), one small night in seq order. Expected values are worked
out by hand from the spec:
  PS §8.2  facts = every built-in + feature read by an ENABLED rule of the LIVE ruleset, null when missing; never event.*,
           never names outside the keyword table; responses that did not reach the rules may send {}.
  PS §10.2 steps 1-3 (money in, frozen, funds) end before the rules; step 6 freeze.
  RL §1.6  item 1: history = every processed event whatever its decision (a declined payment still counts);
           item 2: a feature first read after a RULES_UPDATE still sees events from before it.
"""
import asyncio
import os
import sys
import traceback

os.environ["RULES_LLM"] = "off"            # offline + deterministic: the hand parser compiles every rule below
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.engine import Night  # noqa: E402

R_ATO_02 = ("If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they have never paid "
            "before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1 "
            "or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before "
            "this one, then decline it as an account takeover, freeze the account, and don't check any further rules.")
R_ATO_03 = ("If the customer has failed to log in 2 or more times in the 45 minutes before this event, and their SIM was "
            "swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest.")
R_CARD = ("If the same card was used for 2 or more card payments in the 30 minutes before this one, decline it as card "
          "testing and keep checking the rest.")
R_RISK = "If the customer's risk score is more than 80, decline it as an account takeover and keep checking the rest."
R_BAL = ("If what the customer could still spend from the account just before this event is less than 1000 Taka, hold it "
         "for the analysts with no fraud reason and keep checking the rest.")
R_AMT = "If the amount is 900000 Taka or more, decline it as an account takeover and keep checking the rest."

DEFAULT = {"decision": "APPROVE", "reason": "NONE"}


def rule(i, p, text, enabled=True):
    return {"id": i, "priority": p, "enabled": enabled, "text": text}


def cust(cid):
    return {"id": cid, "segment": "SALARIED", "age_band": "26-35", "avg_monthly_out": 30000, "home_geo": "Rajshahi",
            "account_age_days": 1460, "last_active_days": 1}


def ev(seq, hhmm, type_, **f):
    day = "11" if hhmm < "12:00" else "10"
    e = {"session_id": "S-B3", "seq": seq, "type": type_, "ts": "2026-12-%sT%s:00+06:00" % (day, hhmm),
         "received_at": "2026-12-%sT%s:00+06:00" % (day, hhmm)}
    e.update(f)
    return e


def transfer(seq, hhmm, acc, cid, amount, payee="X-1", first_seen="2026-01-01"):
    return ev(seq, hhmm, "TRANSFER", customer=cust(cid), account_id=acc, amount=amount, rail="NPSB", device_id="D-" + cid,
              geo="Dhaka", counterparty={"account_id": payee, "bank": "B", "name": "N", "first_seen": first_seen},
              memo=None)


CONFIG = {"night_start": "2026-12-10T22:30:00+06:00", "night_end": "2026-12-11T04:00:00+06:00",
          "hold_capacity_per_hour": 5, "gap_timeout_ms": 1500,
          "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 100000},
                       {"account_id": "A-2", "customer_id": "C-2", "balance": 5000}],
          "rules": {"version": "R-1", "default": DEFAULT,
                    "rules": [rule("R-ATO-02", 10, R_ATO_02), rule("R-CARD", 20, R_CARD, enabled=False),
                              rule("R-RISK", 30, R_RISK), rule("R-BAL", 40, R_BAL), rule("R-AMT", 50, R_AMT)]}}

NIGHT = [
    (ev(1, "22:30", "SESSION_START", config=CONFIG), "ack"),
    (ev(2, "22:40", "LOGIN", customer=cust("C-1"), device_id="D-C-1", geo="Dhaka", success=False), "ack"),
    (ev(3, "22:50", "LOGIN", customer=cust("C-2"), device_id="D-C-2", geo="Dhaka", success=False), "ack"),
    (ev(4, "23:00", "SIM_SWAP", customer=cust("C-1")), "ack"),
    # step 3: 200000 > 100000 available -> INSUFFICIENT_FUNDS, no rules, facts {} (PS §10.2 step 3, §8.2)
    (transfer(5, "23:05", "A-1", "C-1", 200000), {
        "decision": "DECLINE", "reason_codes": ["INSUFFICIENT_FUNDS"], "matched_rules": [], "actions": [],
        "balance_after": 100000, "facts": {}}),
    # rules: SIM 10 min ago, new payee, amount < 50000 but the DECLINED seq 5 still counts in f.out_count_10m (RL §1.6 1)
    # facts: R-ATO-02 + R-BAL features/built-ins; never event.amount; never the disabled R-CARD's f.card_30m; never risk
    (transfer(6, "23:10", "A-1", "C-1", 20000, payee="X-9", first_seen=None), {
        "decision": "DECLINE", "reason_codes": ["ACCOUNT_TAKEOVER"], "matched_rules": ["R-ATO-02"],
        "actions": [{"type": "FREEZE", "account_id": "A-1"}], "balance_after": 100000,
        "facts": {"f.mins_since_sim_swap": 10, "counterparty.is_new": True, "f.out_count_10m": 1,
                  "account.balance": 100000}}),
    # step 1: money in is credited even into a frozen account, no rules
    (ev(7, "23:11", "SALARY_CREDIT", customer=cust("C-1"), account_id="A-1", amount=5000, source="Acme"), {
        "decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [], "balance_after": 105000,
        "facts": {}}),
    # step 2: frozen
    (transfer(8, "23:12", "A-1", "C-1", 10), {
        "decision": "DECLINE", "reason_codes": ["ACCOUNT_FROZEN"], "matched_rules": [], "actions": [],
        "balance_after": 105000, "facts": {}}),
    # new live ruleset: R-ATO-02 disabled, R-ATO-03 reads f.failed_logins_45m for the first time tonight
    (ev(9, "23:15", "RULES_UPDATE", rules={"version": "R-2", "default": DEFAULT,
                                           "rules": [rule("R-ATO-02", 10, R_ATO_02, enabled=False),
                                                     rule("R-ATO-03", 20, R_ATO_03)]}), "ack"),
    # C-2: the 22:50 failed login (before the update) counts (RL §1.6 item 2); no SIM swap for C-2 -> null (missing)
    # facts: only R-ATO-03's two features (R-ATO-02 is disabled now, R-BAL is gone)
    (transfer(10, "23:20", "A-2", "C-2", 1000), {
        "decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [], "balance_after": 4000,
        "facts": {"f.failed_logins_45m": 1, "f.mins_since_sim_swap": None}}),
    (ev(11, "23:30", "SESSION_END"), "ack"),
]

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}
GRADED = ("decision", "reason_codes", "matched_rules", "actions", "balance_after", "facts")


def same(a, b):
    """JSON equality that keeps true != 1 (graded per value, PS §8.2)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


async def run_night():
    night, fails, checks = None, [], 0
    for e, want in NIGHT:
        if e["type"] == "SESSION_START":
            night = Night(e["session_id"], e["config"])
        status, body = await night.process(e, Night.prepare(e))
        want = ACK if want == "ack" else want
        checks += 1
        if status != 200:
            fails.append("seq %d: status %s" % (e["seq"], status))
        for k in want:
            checks += 1
            got = body.get(k)
            if k == "facts" and want[k] == {} and got in (None, {}):
                continue                                    # PS §8.2: may omit facts or send {}
            if not same(got, want[k]):
                fails.append("seq %d %s: got %r, want %r" % (e["seq"], k, got, want[k]))
        if e["type"] in ("TRANSFER", "SALARY_CREDIT") and not isinstance(body.get("explanation"), str):
            fails.append("seq %d: explanation missing on a money event" % e["seq"])
        for k in (body.get("facts") or {}):
            if k.startswith("event.") or k.startswith("unknown"):
                fails.append("seq %d: facts must not hold %s" % (e["seq"], k))
    return fails, checks


def test_engine_facts_night():
    fails, checks = asyncio.run(run_night())
    assert not fails, "\n".join(fails)


if __name__ == "__main__":
    try:
        fails, checks = asyncio.run(run_night())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
    for f in fails:
        print("FAIL", f)
    print("engine facts night: %d/%d checks passed" % (checks - len(fails), checks))
    sys.exit(1 if fails else 0)
