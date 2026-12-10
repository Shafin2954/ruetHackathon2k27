"""Generate worker A's core scenario nights into tests/core_nights/*.json (replay_night.py format).

Every expected body below is computed BY HAND from the spec (PS §6-§10), not copied from the service.
Run:  python tests/make_core_nights.py && python tools/replay_night.py --base http://127.0.0.1:8000 tests/core_nights/*.json
"""
import json
import os

OUT = os.path.join(os.path.dirname(__file__), "core_nights")
ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


def cust(i):
    return {"id": "C-%d" % i, "segment": "SALARIED", "age_band": "26-35", "account_age_days": 900,
            "last_active_days": 1, "avg_monthly_out": 20000, "home_geo": "Rajshahi"}


def ev(sid, seq, typ, ts, **kw):
    e = {"session_id": sid, "seq": seq, "type": typ, "ts": "2026-12-10T%s+06:00" % ts,
         "received_at": "2026-12-10T%s+06:00" % ts}
    e.update(kw)
    return e


def transfer(sid, seq, ts, acc, amount, to, first_seen="2026-11-01", rail="NPSB", cid=None):
    return ev(sid, seq, "TRANSFER", ts, customer=cust(cid or int(acc.split("-")[1])), account_id=acc,
              amount=amount, rail=rail, device_id="D-1", geo="Rajshahi",
              counterparty={"account_id": to, "bank": "B", "name": "N", "first_seen": first_seen})


def money(decision, reasons, matched, balance, actions=None, facts=None):
    b = {"decision": decision, "reason_codes": reasons, "matched_rules": matched, "actions": actions or [],
         "balance_after": balance}
    if facts is not None:
        b["facts"] = facts
    return b


def d(event, status, body, wave="seq", **kw):
    x = {"wave": wave, "event": event, "status": status, "body": body}
    x.update(kw)
    return x


def start(sid, accounts, rules, cap=5, ts="22:00:00"):
    return ev(sid, 1, "SESSION_START", ts, config={
        "night_start": "2026-12-10T22:00:00+06:00", "night_end": "2026-12-11T04:00:00+06:00",
        "hold_capacity_per_hour": cap, "gap_timeout_ms": 1500,
        "accounts": [{"account_id": a, "customer_id": "C-" + a.split("-")[1], "balance": b} for a, b in accounts],
        "rules": rules})


# ---------------------------------------------------------------- night 1: ledger, holds, capacity, verdicts, freeze
def night_ledger():
    S = "S-CORE-LEDGER"
    rules = {"version": "T-1", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
        {"id": "R-FRAUD", "priority": 1, "enabled": True,
         "text": "If the payee has been confirmed as a fraudster by the bank's analysts, decline it as mule activity and keep checking the rest."},
        {"id": "R-BIG", "priority": 5, "enabled": True,
         "text": "If the amount is 7000 Taka or more, decline it as mule activity, freeze the account, and don't check any further rules."},
        {"id": "R-MID", "priority": 10, "enabled": True,
         "text": "If the amount is 3000 Taka or more, hold it for the analysts as an account takeover, and keep checking the rest."},
        {"id": "R-OFF", "priority": 0, "enabled": False,
         "text": "If the amount is 1 Taka or more, decline it as card testing and don't check any further rules."},
    ]}
    F = lambda v: {"counterparty.confirmed_fraud": v}   # noqa: E731  facts read by the enabled rules
    D = []
    D.append(d(start(S, [("A-1", 10000), ("A-2", 5000)], rules, cap=1), 200, ACK))
    D.append(d(ev(S, 2, "SALARY_CREDIT", "22:01:00", customer=cust(1), account_id="A-1", amount=1000, source="ACME"),
               200, money("APPROVE", ["NONE"], [], 11000)))
    D.append(d(transfer(S, 3, "22:02:00", "A-1", 500, "X-9"), 200, money("APPROVE", ["NONE"], [], 10500, facts=F(False))))
    # ooo wave: 5 is delivered before 4; 4 must be processed first
    D.append(d(transfer(S, 5, "22:04:00", "A-1", 4000, "X-9"), 200,
               money("APPROVE", ["HOLD_CAPACITY_EXCEEDED"], ["R-MID"], 3500, facts=F(False)), wave="ooo", block=1))
    D.append(d(transfer(S, 4, "22:03:00", "A-1", 3000, "X-9"), 200,
               money("HOLD", ["ACCOUNT_TAKEOVER"], ["R-MID"], 7500, facts=F(False)), wave="ooo", block=1))
    D.append(d(ev(S, 6, "ANALYST_VERDICT", "22:05:00", ref_seq=4, verdict="FRAUD"), 200, ACK))
    D.append(d(transfer(S, 7, "22:06:00", "A-1", 100, "X-9"), 200,
               money("DECLINE", ["MULE_ACTIVITY"], ["R-FRAUD"], 6500, facts=F(True))))
    D.append(d(transfer(S, 8, "22:07:00", "A-1", 8000, "X-5"), 200, money("DECLINE", ["INSUFFICIENT_FUNDS"], [], 6500)))
    D.append(d(ev(S, 9, "REMITTANCE_IN", "22:08:00", customer=cust(1), account_id="A-1", amount=5000,
                  source_country="AE"), 200, money("APPROVE", ["NONE"], [], 11500)))
    D.append(d(transfer(S, 10, "22:09:00", "A-1", 7000, "X-5"), 200,
               money("DECLINE", ["MULE_ACTIVITY"], ["R-BIG"], 11500, actions=[{"type": "FREEZE", "account_id": "A-1"}],
                     facts=F(False))))
    D.append(d(ev(S, 11, "SALARY_CREDIT", "22:10:00", customer=cust(1), account_id="A-1", amount=100, source="ACME"),
               200, money("APPROVE", ["NONE"], [], 11600)))
    D.append(d(ev(S, 12, "BILL_PAY", "22:11:00", customer=cust(1), account_id="A-1", amount=50,
                  biller_category="ELECTRICITY"), 200, money("DECLINE", ["ACCOUNT_FROZEN"], [], 11600)))
    D.append(d(transfer(S, 13, "22:12:00", "A-2", 1000, "A-1", first_seen=None, rail="INTERNAL"), 200,
               money("APPROVE", ["NONE"], [], 4000, facts=F(False))))
    # next hour: capacity is per Dhaka-clock hour, so a HOLD is possible again
    D.append(d(transfer(S, 14, "23:00:00", "A-2", 3000, "A-1", first_seen=None, rail="INTERNAL"), 200,
               money("HOLD", ["ACCOUNT_TAKEOVER"], ["R-MID"], 1000, facts=F(False))))
    D.append(d(ev(S, 15, "ANALYST_VERDICT", "23:01:00", ref_seq=14, verdict="LEGIT"), 200, ACK))
    D.append(d(ev(S, 16, "ANALYST_VERDICT", "23:02:00", ref_seq=14, verdict="FRAUD"), 200, ACK))   # already resolved
    D.append(d(ev(S, 17, "MFS_CASHOUT", "23:03:00", customer=cust(1), account_id="A-1", amount=10, agent_id="G-1",
                  geo="Rajshahi"), 200, money("DECLINE", ["ACCOUNT_FROZEN"], [], 15600)))   # 11600 + 1000 (seq 13) + 3000 LEGIT
    D.append(d(transfer(S, 18, "23:04:00", "A-2", 1001, "X-1"), 200,
               money("DECLINE", ["INSUFFICIENT_FUNDS"], [], 1000)))   # LEGIT captured: A-2 stays at 1000
    D.append(d(ev(S, 19, "SESSION_END", "23:59:00"), 200, ACK))
    return {"night": "CORE-LEDGER", "deliveries": D}


# ---------------------------------------------------------------- night 2: gap timeout, stale, dup, mismatch, 400s
def night_ordering():
    S = "S-CORE-ORDER"
    rules = {"version": "T-2", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
        {"id": "R-CNT", "priority": 1, "enabled": True,
         "text": "If the account has already sent 2 or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, decline it as card testing and keep checking the rest."},
    ]}
    bill = lambda seq, ts, amt=100: ev(S, seq, "BILL_PAY", ts, customer=cust(1), account_id="A-1", amount=amt,  # noqa
                                       biller_category="GAS")
    D = []
    D.append(d(start(S, [("A-1", 10000)], rules), 200, ACK))
    D.append(d(bill(2, "22:00:00"), 200, money("APPROVE", ["NONE"], [], 9900, facts={"f.out_count_10m": 0})))
    # 400s never take a turn and are not stored
    D.append(d({}, 400, {"error": "MALFORMED_JSON"}, raw="{not json"))
    D.append(d({}, 400, {"error": "MALFORMED_JSON"}, raw="[1,2]"))
    bad = bill(3, "22:01:00"); bad["amount"] = -5
    D.append(d(bad, 400, {"error": "INVALID_FIELD"}))
    bad = bill(3, "22:01:00"); bad["amount"] = True
    D.append(d(bad, 400, {"error": "INVALID_FIELD"}))
    bad = bill(3, "22:01:00"); del bad["biller_category"]
    D.append(d(bad, 400, {"error": "MISSING_FIELD"}))
    bad = bill(3, "22:01:00"); bad["customer"] = dict(cust(1), home_geo=None)
    D.append(d(bad, 400, {"error": "MISSING_FIELD"}))
    bad = bill(3, "22:01:00"); bad["type"] = "TELEPORT"
    D.append(d(bad, 400, {"error": "UNKNOWN_TYPE"}))
    bad = bill(3, "22:01:00"); bad["account_id"] = "A-99"
    D.append(d(bad, 400, {"error": "UNKNOWN_ACCOUNT"}))
    bad = bill(3, "22:01:00"); bad["ts"] = "2026-12-10 22:01:00"
    D.append(d(bad, 400, {"error": "INVALID_FIELD"}))
    bad = bill(3, "22:01:00"); bad["session_id"] = "S-NEVER-STARTED"
    D.append(d(bad, 400, {"error": "UNKNOWN_SESSION"}))
    # seq 3 is never delivered in time: seq 4 waits gap_timeout_ms, then 3 is given up
    D.append(d(bill(4, "22:02:00"), 200, money("APPROVE", ["NONE"], [], 9800, facts={"f.out_count_10m": 1})))
    D.append(d(bill(5, "22:03:00"), 200, money("DECLINE", ["CARD_TESTING"], ["R-CNT"], 9800, facts={"f.out_count_10m": 2})))
    D.append(d(bill(3, "22:01:00"), 409, {"error": "STALE_SEQ"}, delay_ms=4000))         # late copy
    D.append(d(bill(5, "22:03:00"), 200, money("DECLINE", ["CARD_TESTING"], ["R-CNT"], 9800, facts={"f.out_count_10m": 2})))
    dup = bill(5, "22:03:00"); dup["received_at"] = "2026-12-10T22:03:09+06:00"      # re-delivery: same payload
    D.append(d(dup, 200, money("DECLINE", ["CARD_TESTING"], ["R-CNT"], 9800, facts={"f.out_count_10m": 2})))
    D.append(d(bill(5, "22:03:00", amt=101), 409, {"error": "PAYLOAD_MISMATCH"}))
    # RULES_UPDATE delivered twice at once (the copy lands while the first is compiling) + the next event
    upd = ev(S, 6, "RULES_UPDATE", "22:04:00", rules={"version": "T-2b", "default": {"decision": "HOLD", "reason": "NONE"},
             "rules": [{"id": "R-X", "priority": 1, "enabled": True,
                        "text": "If the amount is 5000 Taka or more, decline it as mule activity and keep checking the rest."}]})
    D.append(d(upd, 200, ACK, wave="ooo", block=2))
    D.append(d(upd, 200, ACK, wave="ooo", block=2))
    D.append(d(bill(7, "22:05:00"), 200, money("HOLD", ["NONE"], [], 9700, facts={}), wave="ooo", block=2))
    D.append(d(ev(S, 8, "SESSION_END", "22:30:00"), 200, ACK))
    return {"night": "CORE-ORDER", "deliveries": D}


# ---------------------------------------------------------------- night 3: rush of 30 on one account
def night_rush():
    S = "S-CORE-RUSH"
    rules = {"version": "T-3", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": []}
    D = [d(start(S, [("A-1", 10000)], rules), 200, ACK)]
    for k in range(30):
        seq = 2 + k
        bal = 10000 - 1000 * min(k + 1, 10)
        exp = money("APPROVE", ["NONE"], [], bal) if k < 10 else money("DECLINE", ["INSUFFICIENT_FUNDS"], [], 0)
        D.append(d(ev(S, seq, "CARD_TXN", "22:10:%02d" % k, customer=cust(1), account_id="A-1", amount=1000,
                      card_id="K-1", merchant={"id": "M-1", "category": "GROCERY", "country": "BD"},
                      entry_mode="POS"), 200, exp, wave="ooo", block=7))
    D[1:] = D[1:][::-1]                                 # delivered newest first: worst case for ordering
    D.append(d(ev(S, 32, "SESSION_END", "22:30:00"), 200, ACK))
    return {"night": "CORE-RUSH", "deliveries": D}


# ---------------------------------------------------------------- night 4: two interleaved nights + verdict edge cases
def night_isolation():
    X, Y = "S-CORE-ISO-X", "S-CORE-ISO-Y"
    rules = {"version": "T-4", "default": {"decision": "APPROVE", "reason": "NONE"}, "rules": [
        {"id": "R1", "priority": 1, "enabled": True,
         "text": "If the amount is 500 Taka or more, hold it for the analysts as card testing, and keep checking the rest."}]}
    D = []
    D.append(d(start(X, [("A-1", 1000)], rules, cap=0), 200, ACK))
    D.append(d(start(Y, [("A-1", 5000), ("A-2", 0)], rules, cap=2), 200, ACK))
    D.append(d(transfer(Y, 2, "22:01:00", "A-1", 600, "A-2", rail="INTERNAL"), 200,
               money("HOLD", ["CARD_TESTING"], ["R1"], 4400, facts={})))
    D.append(d(transfer(X, 2, "22:01:00", "A-1", 600, "X-1"), 200,                       # capacity 0 in night X
               money("APPROVE", ["HOLD_CAPACITY_EXCEEDED"], ["R1"], 400, facts={})))
    D.append(d(ev(Y, 3, "ANALYST_VERDICT", "22:02:00", ref_seq=2, verdict="FRAUD"), 200, ACK))  # release 600
    D.append(d(ev(Y, 4, "ANALYST_VERDICT", "22:03:00", ref_seq=9, verdict="LEGIT"), 200, ACK))  # future: no effect
    D.append(d(ev(Y, 5, "ANALYST_VERDICT", "22:04:00", ref_seq=1, verdict="FRAUD"), 200, ACK))  # not money: no effect
    D.append(d(transfer(Y, 6, "22:05:00", "A-2", 10, "A-1", rail="INTERNAL"), 200,           # held INTERNAL never credited A-2
               money("DECLINE", ["INSUFFICIENT_FUNDS"], [], 0)))
    D.append(d(transfer(X, 3, "22:05:00", "A-1", 400, "X-1"), 200, money("APPROVE", ["NONE"], [], 0, facts={})))
    D.append(d(ev(Y, 7, "REMITTANCE_IN", "22:06:00", customer=cust(2), account_id="A-2", amount=100,
                  source_country="MY"), 200, money("APPROVE", ["NONE"], [], 100)))
    D.append(d(transfer(Y, 8, "22:07:00", "A-2", 100, "A-1", rail="INTERNAL"), 200,
               money("APPROVE", ["NONE"], [], 0, facts={})))                              # A-1: 5000 + 100
    D.append(d(ev(Y, 9, "BILL_PAY", "22:08:00", customer=cust(1), account_id="A-1", amount=5100,
                  biller_category="WATER"), 200, money("HOLD", ["CARD_TESTING"], ["R1"], 0, facts={})))  # 2nd hold this hour
    D.append(d(ev(Y, 10, "SESSION_END", "22:30:00"), 200, ACK))
    D.append(d(ev(X, 4, "SESSION_END", "22:30:00"), 200, ACK))
    return {"night": "CORE-ISO", "deliveries": D}


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, night in (("ledger_holds_verdicts_freeze", night_ledger()), ("ordering_gap_dup_validation", night_ordering()),
                        ("rush_30_one_account", night_rush()), ("isolation_verdict_edges", night_isolation())):
        with open(os.path.join(OUT, name + ".json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump(night, f, indent=1, ensure_ascii=False)
        print("wrote", name)
