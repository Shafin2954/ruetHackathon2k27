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


# =============================================================== B-6 (logs/tasks-for-worker-b.md)
R_CARD20 = ("If the same card was used for 2 or more card payments in the 20 minutes before this one, decline it as card "
            "testing and keep checking the rest.")
R_MULE = "If the amount is 1000 Taka or more, hold it for the analysts as mule activity and keep checking the rest."
R_SES = "If the amount is 2000 Taka or more, hold it for the analysts as a social engineering scam and keep checking the rest."


def card(seq, hhmm, amount=50):
    return ev(seq, hhmm, "CARD_TXN", customer=cust("C-1"), account_id="A-1", amount=amount, card_id="K-1",
              entry_mode="ONLINE", merchant={"id": "M-1", "category": "GROCERY", "country": "BD"})


def cfg(rules):
    return dict(CONFIG, rules={"version": "R-1", "default": DEFAULT, "rules": rules})


async def b6_checks():
    from app import compiler
    fails = []
    # (1) undefined window (card windows are 5/10/15/30, RL §2): never matches, nothing echoed in facts (PS §8.2)
    n = Night("S-B6a", cfg([rule("R-C20", 10, R_CARD20)]))
    await n.process(ev(1, "22:30", "SESSION_START", config=n.config), Night.prepare(ev(1, "22:30", "SESSION_START", config=n.config)))
    for s, hhmm in ((2, "23:00"), (3, "23:01"), (4, "23:02")):
        _, body = await n.process(card(s, hhmm))
    if body.get("decision") != "APPROVE" or body.get("matched_rules") != [] or (body.get("facts") or {}) != {}:
        fails.append("undefined 20-min card window: got %s %s facts=%r (want APPROVE, [], {})"
                     % (body.get("decision"), body.get("matched_rules"), body.get("facts")))
    tree = [r["when"] for r in n.rules]
    leaf_facts = [str(t) for t in tree]
    if any("f.card_30m" in x or "f.card_txn_15m" in x for x in leaf_facts):
        fails.append("undefined 20-min window compiled to a real card feature: %r" % tree)

    # (2) same text in two nights: compiled once (cache by exact text), identical tree
    calls = {"n": 0}
    orig = compiler._compile_and_cache

    async def counting(text, deadline):
        if text == R_MULE:
            calls["n"] += 1
        return await orig(text, deadline)
    compiler._compile_and_cache = counting
    compiler._cache.pop(R_MULE, None)
    try:
        trees = []
        for sid in ("S-B6b", "S-B6c"):
            nn = Night(sid, cfg([rule("R-M", 10, R_MULE)]))
            st = ev(1, "22:30", "SESSION_START", config=nn.config)
            st["session_id"] = sid
            await nn.process(st, Night.prepare(st))
            trees.append([(r["id"], r["when"], r["then"], r["stop"]) for r in nn.rules])
    finally:
        compiler._compile_and_cache = orig
    if calls["n"] != 1:
        fails.append("same text in two nights compiled %d times (want 1, cached)" % calls["n"])
    if trees[0] != trees[1]:
        fails.append("same text in two nights gave different trees: %r vs %r" % trees)

    # (3) a RULES_UPDATE that only swaps priorities swaps the evaluation order of matched_rules and reason_codes
    n = Night("S-B6d", cfg([rule("R-M", 10, R_MULE), rule("R-S", 20, R_SES)]))
    st = ev(1, "22:30", "SESSION_START", config=n.config)
    await n.process(st, Night.prepare(st))
    _, b1 = await n.process(transfer(2, "23:00", "A-1", "C-1", 3000))
    up = ev(3, "23:05", "RULES_UPDATE", rules={"version": "R-2", "default": DEFAULT,
                                              "rules": [rule("R-M", 20, R_MULE), rule("R-S", 10, R_SES)]})
    await n.process(up, Night.prepare(up))
    _, b2 = await n.process(transfer(4, "23:10", "A-1", "C-1", 3000))
    want1 = ("HOLD", ["MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM"], ["R-M", "R-S"])
    want2 = ("HOLD", ["SOCIAL_ENGINEERING_SCAM", "MULE_ACTIVITY"], ["R-S", "R-M"])
    for b, w, what in ((b1, want1, "before update"), (b2, want2, "after priority swap")):
        got = (b["decision"], b["reason_codes"], b["matched_rules"])
        if got != w:
            fails.append("%s: got %r, want %r" % (what, got, w))
    if b2.get("balance_after") != 94000:
        fails.append("two HOLDs of 3000 from 100000: balance_after %r, want 94000" % b2.get("balance_after"))
    return fails


def test_engine_b6():
    fails = asyncio.run(b6_checks())
    assert not fails, "\n".join(fails)


# =============================================================== realistic night (blind round G rules end to end)
# Every expected field below is worked out by hand from the spec; see the comment on each event.
G_ATO = ("Decline it as an account takeover, freeze the account, and don't check any further rules when all of these are "
         "true: the customer changed their device 30 minutes ago or less; the customer's password was reset 30 minutes ago "
         "or less; the payee was added as a beneficiary 30 minutes ago or less; the amount is 20000 Taka or more.")
G_SCAM = ('If all of these are true: either the customer is elderly or the customer is aged 60 or more; the memo contains '
          'any of these, ignoring case: "police", "arrest", "customs"; the amount is more than 200 percent of the '
          "customer's average monthly outgoing amount, hold it for the analysts as a social engineering scam and keep "
          "checking the rest.")
G_NIGHT = ("If the Dhaka clock hour when this happened is 1 or more and 4 or less, and it is not the case that the payment "
           "was made in the customer's usual city or district, decline it as an account takeover and keep checking the rest.")
OLD = {"id": "C-2", "segment": "ELDERLY", "age_band": "60+", "avg_monthly_out": 10000, "home_geo": "Dhaka",
       "account_age_days": 9000, "last_active_days": 2}


def tr(seq, hhmm, acc, customer, amount, payee, first_seen, geo, memo):
    return ev(seq, hhmm, "TRANSFER", customer=customer, account_id=acc, amount=amount, rail="NPSB", device_id="D-9",
              geo=geo, counterparty={"account_id": payee, "bank": "B", "name": "N", "first_seen": first_seen}, memo=memo)


H_CFG = {"night_start": "2026-12-10T22:30:00+06:00", "night_end": "2026-12-11T04:00:00+06:00",
         "hold_capacity_per_hour": 1, "gap_timeout_ms": 1500,
         "accounts": [{"account_id": "A-1", "customer_id": "C-1", "balance": 200000},
                      {"account_id": "A-2", "customer_id": "C-2", "balance": 50000}],
         "rules": {"version": "G-1", "default": DEFAULT,
                   "rules": [rule("G-ATO", 10, G_ATO), rule("G-SCAM", 20, G_SCAM), rule("G-NIGHT", 30, G_NIGHT)]}}
F1 = ("f.mins_since_device_change", "f.mins_since_reset", "counterparty.mins_since_beneficiary_add",
      "txn.amount_pct_of_monthly_avg", "txn.hour", "txn.geo_is_home")
HOLD_SES = {"decision": "HOLD", "reason_codes": ["SOCIAL_ENGINEERING_SCAM"], "matched_rules": ["G-SCAM"], "actions": []}

NIGHT_H = [
    (ev(1, "22:30", "SESSION_START", config=H_CFG), "ack"),
    # elderly, "Police" (contains_any ignores case), 25000*100/10000 = 250 > 200 -> HOLD; first HOLD of hour 23 (cap 1)
    (tr(2, "23:00", "A-2", OLD, 25000, "X-5", "2026-01-01", "Dhaka", "Police case fee"), dict(HOLD_SES, balance_after=25000,
        facts=dict(zip(F1, (None, None, None, 250, 23, True))))),
    # same rule matches (210 > 200, "customs"), but hour 23's capacity is used -> APPROVE, matched_rules unchanged (PS §10.2 s5)
    (tr(3, "23:20", "A-2", OLD, 21000, "X-5", "2026-01-01", "Dhaka", "customs"), {
        "decision": "APPROVE", "reason_codes": ["HOLD_CAPACITY_EXCEEDED"], "matched_rules": ["G-SCAM"], "actions": [],
        "balance_after": 4000, "facts": dict(zip(F1, (None, None, None, 210, 23, True)))}),
    (ev(4, "00:10", "DEVICE_CHANGE", customer=cust("C-1"), old_device_id="D-1", new_device_id="D-9"), "ack"),
    (ev(5, "00:15", "PASSWORD_RESET", customer=cust("C-1"), device_id="D-9", method="CALL_CENTER"), "ack"),
    (ev(6, "00:20", "BENEFICIARY_ADD", customer=cust("C-1"), beneficiary={"account_id": "X-77", "bank": "B", "name": "N"}), "ack"),
    # device change 20, reset 15, beneficiary add 10 (all <= 30), amount 30000 -> DECLINE + FREEZE + stop; hour 0; Dhaka != Rajshahi
    (tr(7, "00:30", "A-1", cust("C-1"), 30000, "X-77", None, "Dhaka", None), {
        "decision": "DECLINE", "reason_codes": ["ACCOUNT_TAKEOVER"], "matched_rules": ["G-ATO"],
        "actions": [{"type": "FREEZE", "account_id": "A-1"}], "balance_after": 200000,
        "facts": dict(zip(F1, (20, 15, 10, 100, 0, False)))}),
    (ev(8, "00:40", "SALARY_CREDIT", customer=cust("C-1"), account_id="A-1", amount=10000, source="Acme"), {
        "decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [], "balance_after": 210000, "facts": {}}),
    (ev(9, "00:45", "RULES_UPDATE", rules={"version": "G-2", "default": DEFAULT, "rules": [
        rule("G-ATO", 5, G_ATO, enabled=False), rule("G-NIGHT", 10, G_NIGHT), rule("G-SCAM", 20, G_SCAM)]}), "ack"),
    # hour 1 (1..4) and Chattogram != Dhaka -> not(false) = true -> DECLINE, no freeze; memo null -> G-SCAM false
    # facts: only enabled rules, in any order: G-NIGHT's hour + geo, G-SCAM's percent (1000*100/10000 = 10)
    (tr(10, "01:30", "A-2", OLD, 1000, "X-6", "2026-01-01", "Chattogram", None), {
        "decision": "DECLINE", "reason_codes": ["ACCOUNT_TAKEOVER"], "matched_rules": ["G-NIGHT"], "actions": [],
        "balance_after": 4000, "facts": {"txn.hour": 1, "txn.geo_is_home": False, "txn.amount_pct_of_monthly_avg": 10}}),
    # FRAUD on the open hold of seq 2: 25000 back to A-2 (4000 -> 29000)
    (ev(11, "01:35", "ANALYST_VERDICT", ref_seq=2, verdict="FRAUD"), "ack"),
    # at home -> G-NIGHT false; "arrest", 280 > 200 -> HOLD; hour 01 has capacity -> HOLD; 29000 - 28000 = 1000
    (tr(12, "01:40", "A-2", OLD, 28000, "X-6", "2026-01-01", "Dhaka", "arrest warrant"), dict(HOLD_SES, balance_after=1000,
        facts={"txn.hour": 1, "txn.geo_is_home": True, "txn.amount_pct_of_monthly_avg": 280})),
    # A-1 was frozen at seq 7 (the salary credit still landed): step 2
    (tr(13, "01:50", "A-1", cust("C-1"), 5, "X-1", "2026-01-01", "Dhaka", None), {
        "decision": "DECLINE", "reason_codes": ["ACCOUNT_FROZEN"], "matched_rules": [], "actions": [], "balance_after": 210000,
        "facts": {}}),
    # W-25 (organizer, 20:31): reason_codes only from matched rules whose decision equals the winning one.
    (ev(14, "01:52", "REMITTANCE_IN", customer=OLD, account_id="A-2", amount=50000, source_country="AE"), {
        "decision": "APPROVE", "reason_codes": ["NONE"], "matched_rules": [], "actions": [], "balance_after": 51000,
        "facts": {}}),
    # hour 1, Chattogram (not home) -> G-NIGHT DECLINE ATO; elderly + "police" + 30000*100/10000 = 300 -> G-SCAM HOLD SES.
    # strictest wins -> DECLINE; reasons only from DECLINE rules -> ["ACCOUNT_TAKEOVER"]; matched_rules = both, in order
    (tr(15, "01:55", "A-2", OLD, 30000, "X-8", "2026-01-01", "Chattogram", "police fine"), {
        "decision": "DECLINE", "reason_codes": ["ACCOUNT_TAKEOVER"], "matched_rules": ["G-NIGHT", "G-SCAM"], "actions": [],
        "balance_after": 51000, "facts": {"txn.hour": 1, "txn.geo_is_home": False, "txn.amount_pct_of_monthly_avg": 300}}),
    (ev(16, "02:00", "SESSION_END"), "ack"),
]


async def run_night_h():
    night, fails, checks = None, [], 0
    for e, want in NIGHT_H:
        e["session_id"] = "S-H"
        if e["type"] == "SESSION_START":
            night = Night(e["session_id"], e["config"])
        status, body = await night.process(e, Night.prepare(e))
        want = ACK if want == "ack" else want
        checks += 1
        if status != 200:
            fails.append("H seq %d: status %s" % (e["seq"], status))
        for k in want:
            checks += 1
            got = body.get(k)
            if k == "facts" and want[k] == {} and got in (None, {}):
                continue
            if not same(got, want[k]):
                fails.append("H seq %d %s: got %r, want %r" % (e["seq"], k, got, want[k]))
    return fails, checks


def test_engine_night_h():
    fails, _ = asyncio.run(run_night_h())
    assert not fails, "\n".join(fails)


# =============================================================== rule-combination edges (offline)
R_HOLD_MULE = "If the amount is 1000 Taka or more, hold it for the analysts as mule activity and keep checking the rest."
R_DECL_ATO = "If the amount is 1000 Taka or more, decline it as an account takeover and keep checking the rest."
R_DECL_ATO_FRZ = ("If the amount is 1000 Taka or more, decline it as an account takeover, freeze the account, and keep "
                  "checking the rest.")
R_APPR_STOP = "If the amount is 1000 Taka or more, approve it with no fraud reason and don't check any further rules."
R_HOLD_ATO = "If the amount is 1000 Taka or more, hold it for the analysts as an account takeover and keep checking the rest."
R_DECL_CT = "If the amount is 1000 Taka or more, decline it as card testing and keep checking the rest."
R_DECL_MULE = "If the amount is 1000 Taka or more, decline it as mule activity and keep checking the rest."
R_DECL_NONE = "If the amount is 1000 Taka or more, decline it with no fraud reason and keep checking the rest."
R_UNREADABLE = "If the customer's risk score is more than 80, decline it as an account takeover and keep checking the rest."


async def one_payment(rules, default=DEFAULT, cap=5, pre=()):
    """Fresh night with `rules`, optional earlier payments `pre` (amounts), then one 3000 transfer; returns its body."""
    n = Night("S-X", dict(CONFIG, hold_capacity_per_hour=cap,
                          rules={"version": "X", "default": default, "rules": rules}))
    st = ev(1, "22:30", "SESSION_START", config=n.config)
    await n.process(st, Night.prepare(st))
    seq = 2
    for a in pre:
        await n.process(transfer(seq, "23:0%d" % seq, "A-1", "C-1", a))
        seq += 1
    _, body = await n.process(transfer(seq, "23:30", "A-1", "C-1", 3000))
    return body


async def combo_checks():
    fails = []

    def want(name, body, decision, reasons, matched, actions=None):
        got = (body["decision"], body["reason_codes"], body["matched_rules"], body["actions"])
        w = (decision, reasons, matched, actions or [])
        if got != w:
            fails.append("%s: got %r, want %r" % (name, got, w))

    # RL §1.2: equal priority -> id in ascending code-point order: "R-10" < "R-9" ('1' < '9')
    b = await one_payment([rule("R-9", 10, R_HOLD_MULE), rule("R-10", 10, R_DECL_ATO)])
    want("priority tie by code point", b, "DECLINE", ["ACCOUNT_TAKEOVER"], ["R-10", "R-9"])      # W-25: HOLD's reason dropped
    # PS §10.2 step 5 applies to a HOLD from the DEFAULT too; matched_rules stays []
    b = await one_payment([], default={"decision": "HOLD", "reason": "MULE_ACTIVITY"}, cap=1, pre=(1000,))
    want("default HOLD over capacity", b, "APPROVE", ["HOLD_CAPACITY_EXCEEDED"], [])
    b = await one_payment([], default={"decision": "HOLD", "reason": "MULE_ACTIVITY"}, cap=1)
    want("default HOLD within capacity", b, "HOLD", ["MULE_ACTIVITY"], [])
    # PS §10.2 step 6: only a MATCHED decline rule with freeze freezes; a DECLINE default never does
    b = await one_payment([], default={"decision": "DECLINE", "reason": "ACCOUNT_TAKEOVER"})
    want("default DECLINE never freezes", b, "DECLINE", ["ACCOUNT_TAKEOVER"], [])
    # "any matched DECLINE rule has freeze": the second of two decline rules freezes
    b = await one_payment([rule("D1", 10, R_DECL_ATO), rule("D2", 20, R_DECL_ATO_FRZ)])
    want("second decline rule freezes", b, "DECLINE", ["ACCOUNT_TAKEOVER"], ["D1", "D2"],
         [{"type": "FREEZE", "account_id": "A-1"}])
    # HOLD first, DECLINE+freeze later (both continue): strictest wins (W-02) -> DECLINE + FREEZE
    b = await one_payment([rule("H", 10, R_HOLD_MULE), rule("D", 20, R_DECL_ATO_FRZ)])
    want("hold then decline+freeze", b, "DECLINE", ["ACCOUNT_TAKEOVER"], ["H", "D"],               # W-25
         [{"type": "FREEZE", "account_id": "A-1"}])
    # W-25, the organizer's own example: HOLD ATO + DECLINE CARD_TESTING -> ["CARD_TESTING"] only
    b = await one_payment([rule("H", 10, R_HOLD_ATO), rule("D", 20, R_DECL_CT)])
    want("W-25 organizer example", b, "DECLINE", ["CARD_TESTING"], ["H", "D"])
    # same winning decision: every such reason kept, in evaluation order, duplicates removed
    b = await one_payment([rule("D1", 10, R_DECL_MULE), rule("D2", 20, R_DECL_ATO), rule("D3", 30, R_DECL_ATO_FRZ)])
    want("two DECLINE reasons kept in order", b, "DECLINE", ["MULE_ACTIVITY", "ACCOUNT_TAKEOVER"], ["D1", "D2", "D3"],
         [{"type": "FREEZE", "account_id": "A-1"}])
    # winning DECLINE rule says "no fraud reason", a losing HOLD rule says mule: nothing to report -> ["NONE"]
    b = await one_payment([rule("H", 10, R_HOLD_MULE), rule("D", 20, R_DECL_NONE)])
    want("winning reason NONE, losing reason dropped", b, "DECLINE", ["NONE"], ["H", "D"])
    # an approve rule that stops: later rules are not evaluated (RL §1.2 stop)
    b = await one_payment([rule("A", 10, R_APPR_STOP), rule("D", 20, R_DECL_ATO_FRZ)])
    want("approve + stop first", b, "APPROVE", ["NONE"], ["A"])
    # a rule nobody could compile (LLM off, parser None): never matches, reads no graded fact
    b = await one_payment([rule("U", 10, R_UNREADABLE), rule("H", 20, R_HOLD_MULE)])
    want("uncompilable rule never matches", b, "HOLD", ["MULE_ACTIVITY"], ["H"])
    if b.get("facts") not in ({}, None):
        fails.append("uncompilable rule: facts %r (want {}: the only fact is undefined)" % b.get("facts"))
    return fails


def test_engine_combinations():
    fails = asyncio.run(combo_checks())
    assert not fails, "\n".join(fails)


if __name__ == "__main__":
    try:
        fails, checks = asyncio.run(run_night())
        b6 = asyncio.run(b6_checks())
        hf, hc = asyncio.run(run_night_h())
        cf = asyncio.run(combo_checks())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
    for f in fails + b6 + hf + cf:
        print("FAIL", f)
    print("engine facts night: %d/%d checks passed" % (checks - len(fails), checks))
    print("engine B-6 checks (undefined window, compile cache, priority swap): %s" % ("OK" if not b6 else "FAIL (%d)" % len(b6)))
    print("engine realistic night H (round G rules): %d/%d checks passed" % (hc - len(hf), hc))
    print("engine rule-combination edges: %s" % ("OK" if not cf else "FAIL (%d)" % len(cf)))
    sys.exit(1 if fails or b6 or hf or cf else 0)
