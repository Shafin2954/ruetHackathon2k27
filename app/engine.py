"""One night's bank state + the decision pipeline (PS §10).

Night.process(event) runs one event *in seq order* (the sequencer guarantees the order) and returns
(status, body). Nothing here awaits except rule compilation on SESSION_START / RULES_UPDATE.
"""
import logging

from . import compiler
from .evaluator import facts_read, run_rules
from .features import FactContext, HistItem
from .keywords import GRADED_FACTS
from .timeutil import epoch, parse_ts
from .validation import MONEY_IN, MONEY_OUT

log = logging.getLogger("nightwatch.engine")

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


def ack():
    return 200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


class Night:
    def __init__(self, session_id, config):
        self.session_id = session_id
        self.config = config
        self.gap_timeout_s = (config.get("gap_timeout_ms") or 1500) / 1000.0
        self.hold_capacity = config.get("hold_capacity_per_hour", 0)
        self.avail = {}                 # account_id -> available balance
        self.customer_of = {}
        for a in config.get("accounts", []):
            self.avail[a["account_id"]] = a["balance"]
            self.customer_of[a["account_id"]] = a["customer_id"]
        self.frozen = set()
        self.holds = {}                 # seq -> {"account", "amount", "to": receiver A- account or None, "open"}
        self.holds_per_hour = {}        # "YYYY-MM-DDTHH" -> final HOLDs used
        self.fraud_payees = set()       # counterparty.account_id confirmed as fraud
        self.history = []               # HistItem, seq order
        self.events = {}                # seq -> processed event (for verdict lookups)
        self.decisions = {}             # seq -> stored decision string
        self.ruleset = None             # compiled live ruleset (None = no rules: default applies)
        self.default = {"decision": "APPROVE", "reason": "NONE"}
        self.fact_names = []

    # ------------------------------------------------------------------ helpers
    def known_account(self, acc):
        return acc in self.avail

    async def _load_rules(self, ruleset):
        compiled = await compiler.compile_ruleset(ruleset)
        self.ruleset = compiled
        self.default = compiled["default"]
        # facts = every built-in fact + feature read by any enabled rule of the live ruleset (PS §8.2)
        names = []
        for r in compiled["rules"]:
            for f in facts_read(r["when"], []):
                if f in GRADED_FACTS and f not in names:
                    names.append(f)
        self.fact_names = names
        bad = [r["id"] for r in compiled["rules"] if r.get("source") == "failed"]
        if bad:
            log.error("session %s: rules not compiled (never match): %s", self.session_id, bad)

    # ------------------------------------------------------------------ main entry
    async def process(self, ev):
        t_type = ev["type"]
        dt = parse_ts(ev["ts"])
        t = epoch(dt)
        if t_type == "SESSION_START":
            await self._load_rules(ev["config"]["rules"])
            result = ack()
        elif t_type == "RULES_UPDATE":
            await self._load_rules(ev["rules"])
            result = ack()
        elif t_type == "ANALYST_VERDICT":
            self._verdict(ev)
            result = ack()
        elif t_type in MONEY_IN or t_type in MONEY_OUT:
            result = self._money(ev, t, dt)
        else:
            result = ack()
        self.history.append(HistItem(ev["seq"], t_type, t, ev))
        self.events[ev["seq"]] = ev
        self.decisions[ev["seq"]] = result[1].get("decision")
        return result

    # ------------------------------------------------------------------ verdicts (PS §10.4)
    def _verdict(self, ev):
        ref = ev["ref_seq"]
        verdict = ev["verdict"]
        hold = self.holds.get(ref)
        if hold is not None and hold["open"]:
            hold["open"] = False
            if verdict == "FRAUD":
                self.avail[hold["account"]] += hold["amount"]          # release the reservation
            else:                                                     # LEGIT: capture; credit INTERNAL receiver
                if hold["to"] is not None and hold["to"] in self.avail:
                    self.avail[hold["to"]] += hold["amount"]
        ref_ev = self.events.get(ref)
        if verdict == "FRAUD" and ref_ev is not None and ref_ev.get("type") == "TRANSFER":
            payee = (ref_ev.get("counterparty") or {}).get("account_id")
            if payee is not None:
                self.fraud_payees.add(payee)

    # ------------------------------------------------------------------ money events (PS §10.2)
    def _money(self, ev, t, dt):
        acc, amount, t_type = ev["account_id"], ev["amount"], ev["type"]
        # 1. money coming in
        if t_type in MONEY_IN:
            self.avail[acc] += amount
            return 200, self._body("APPROVE", ["NONE"], [], [], acc, {},
                                   "Money in: %d credited to %s." % (amount, acc))
        # 2. frozen account
        if acc in self.frozen:
            return 200, self._body("DECLINE", ["ACCOUNT_FROZEN"], [], [], acc, {},
                                   "Account %s is frozen; money-out is declined." % acc)
        avail_before = self.avail[acc]
        # 3. funds
        if avail_before < amount:
            return 200, self._body("DECLINE", ["INSUFFICIENT_FUNDS"], [], [], acc, {},
                                   "Available balance %d is lower than amount %d." % (avail_before, amount))
        # 4. rule engine
        ctx = FactContext(ev, t, dt, self.history, avail_before, self.fraud_payees)
        if self.ruleset is not None:
            decision, reasons, matched = run_rules(self.ruleset["rules"], self.default, ctx.get)
            fact_names = self.fact_names
        else:
            decision, reasons, matched = self.default["decision"], [self.default.get("reason") or "NONE"], []
            fact_names = []
        facts = {n: ctx.get(n) for n in fact_names}
        matched_ids = [r["id"] for r in matched]
        rule_decision = decision
        # 5. hold capacity (per Dhaka-clock hour of the event's ts)
        hour_key = ev["ts"][:13]
        if decision == "HOLD":
            used = self.holds_per_hour.get(hour_key, 0)
            if used >= self.hold_capacity:
                decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]
            else:
                self.holds_per_hour[hour_key] = used + 1
        # 6. freeze
        actions = []
        if decision == "DECLINE" and any(r["then"]["decision"] == "DECLINE" and r["then"].get("freeze")
                                         for r in matched):
            actions = [{"type": "FREEZE", "account_id": acc}]
            self.frozen.add(acc)
        # 7. apply money
        to = None
        cp = ev.get("counterparty") or {}
        if t_type == "TRANSFER" and ev.get("rail") == "INTERNAL" and cp.get("account_id") in self.avail:
            to = cp.get("account_id")
        if decision == "APPROVE":
            self.avail[acc] -= amount
            if to is not None:
                self.avail[to] += amount
        elif decision == "HOLD":
            self.avail[acc] -= amount
            self.holds[ev["seq"]] = {"account": acc, "amount": amount, "to": to, "open": True}
        expl = self._explain(decision, rule_decision, reasons, matched, facts)
        return 200, self._body(decision, reasons, matched_ids, actions, acc, facts, expl)

    def _body(self, decision, reasons, matched, actions, acc, facts, explanation):
        return {"decision": decision, "reason_codes": list(reasons), "matched_rules": list(matched),
                "actions": actions, "balance_after": self.avail[acc], "facts": facts,
                "explanation": explanation}

    @staticmethod
    def _explain(decision, rule_decision, reasons, matched, facts):
        def fmt(v):
            if v is True:
                return "true"
            if v is False:
                return "false"
            if v is None:
                return "null"
            return str(v)
        fs = ", ".join("%s=%s" % (k, fmt(v)) for k, v in facts.items())
        if matched:
            head = "%s by %s (%s)" % (decision, ", ".join(r["id"] for r in matched), ", ".join(reasons))
        else:
            head = "%s by default (%s); no rule matched" % (decision, ", ".join(reasons))
        if rule_decision != decision:
            head += "; rules said %s but this hour's hold capacity is used up" % rule_decision
        return head + ("; facts: " + fs + "." if fs else ".")
