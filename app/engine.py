"""One night's bank state + the decision pipeline (PS §10). Owner: worker A (core).

Night.process(event, prepared) runs one event *in seq order* (the sequencer guarantees the order) and
returns (status, body). Rules are reached only through the frozen interface of docs/TEAM.md (owned by B):
`compiler.compile_ruleset` (async, never raises), `evaluator.run_rules` / `facts_read`,
`features.FactContext` / `HistItem`, `keywords.GRADED_FACTS`.
"""
import asyncio
import logging

from . import compiler
from .evaluator import facts_read, run_rules
from .features import FactContext, HistItem
from .keywords import GRADED_FACTS
from .timeutil import epoch, parse_ts
from .validation import MONEY_IN, MONEY_OUT

log = logging.getLogger("nightwatch.engine")
DEFAULT = {"decision": "APPROVE", "reason": "NONE"}


def ack():
    return 200, {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


def prefetch(ruleset):
    """Start compiling as soon as the event arrives; the result is awaited at the event's turn."""
    return asyncio.ensure_future(compiler.compile_ruleset(ruleset))


class Night:
    def __init__(self, session_id, config):
        self.session_id = session_id
        self.config = config
        self.gap_timeout_s = (config.get("gap_timeout_ms") or 1500) / 1000.0
        self.hold_capacity = config.get("hold_capacity_per_hour", 0)
        self.avail = {}                 # account_id -> available balance
        for a in config.get("accounts", []):
            self.avail[a["account_id"]] = a["balance"]
        self.frozen = set()
        self.holds = {}                 # seq -> {"account", "amount", "to": INTERNAL receiver or None, "open"}
        self.holds_per_hour = {}        # "YYYY-MM-DDTHH" (Dhaka clock) -> final HOLDs used
        self.fraud_payees = set()       # counterparty.account_id confirmed FRAUD by a verdict on a TRANSFER
        self.history = []               # HistItem per processed event, seq order (RL §1.6 item 1)
        self.events = {}                # seq -> processed event (verdict lookups)
        self.rules = []                 # compiled live rules (enabled, sorted); [] = default applies
        self.default = dict(DEFAULT)
        self.fact_names = []            # graded facts read by enabled rules of the live ruleset (PS §8.2)

    @staticmethod
    def prepare(ev):
        """Called once when a new event is buffered: start compiling its ruleset right away."""
        if ev["type"] == "RULES_UPDATE":
            return prefetch(ev["rules"])
        if ev["type"] == "SESSION_START":
            return prefetch(ev["config"]["rules"])
        return None

    def known_account(self, acc):
        return acc in self.avail

    async def _load_rules(self, ruleset, prepared):
        compiled = await (prepared if prepared is not None else prefetch(ruleset))
        self.rules = compiled["rules"]
        self.default = compiled.get("default") or dict(DEFAULT)
        names = []
        for r in self.rules:
            for f in facts_read(r["when"], []):
                if f in GRADED_FACTS and f not in names:
                    names.append(f)
        self.fact_names = names
        failed = [r["id"] for r in self.rules if r.get("source") == "failed"]
        if failed:
            log.error("session %s: rules not compiled (they never match): %s", self.session_id, failed)

    # ------------------------------------------------------------------ main entry
    async def process(self, ev, prepared=None):
        t_type = ev["type"]
        dt = parse_ts(ev["ts"])
        t = epoch(dt)
        if t_type == "SESSION_START":
            await self._load_rules(ev["config"]["rules"], prepared)
            result = ack()
        elif t_type == "RULES_UPDATE":
            # compile_ruleset never raises: an uncompilable rule never matches, the rest still work.
            # Team decision: never 422, because RL §1.8 says the expected answer is always the ACK.
            await self._load_rules(ev["rules"], prepared)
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
        return result

    # ------------------------------------------------------------------ verdicts (PS §10.4)
    def _verdict(self, ev):
        ref, verdict = ev["ref_seq"], ev["verdict"]
        hold = self.holds.get(ref)
        if hold is not None and hold["open"]:
            hold["open"] = False
            if verdict == "FRAUD":
                self.avail[hold["account"]] += hold["amount"]          # release the reservation
            elif hold["to"] is not None:                              # LEGIT: capture (+ credit INTERNAL receiver)
                self.avail[hold["to"]] += hold["amount"]
        ref_ev = self.events.get(ref)
        if verdict == "FRAUD" and ref_ev is not None and ref_ev.get("type") == "TRANSFER":
            payee = (ref_ev.get("counterparty") or {}).get("account_id")
            if payee is not None:
                self.fraud_payees.add(payee)

    # ------------------------------------------------------------------ money events (PS §10.2)
    def _money(self, ev, t, dt):
        acc, amount, t_type = ev["account_id"], ev["amount"], ev["type"]
        # 1. money coming in: always credited, even into a frozen account
        if t_type in MONEY_IN:
            self.avail[acc] += amount
            return 200, self._body("APPROVE", ["NONE"], [], [], acc, {},
                                   "Money in: %d credited to %s; no rules for incoming money." % (amount, acc))
        # 2. frozen account
        if acc in self.frozen:
            return 200, self._body("DECLINE", ["ACCOUNT_FROZEN"], [], [], acc, {},
                                   "Account %s was frozen earlier tonight; every money-out is declined." % acc)
        avail_before = self.avail[acc]
        # 3. funds
        if avail_before < amount:
            return 200, self._body("DECLINE", ["INSUFFICIENT_FUNDS"], [], [], acc, {},
                                   "Available balance %d is lower than the amount %d." % (avail_before, amount))
        # 4. rule engine (B's evaluator; facts computed lazily, only those the live rules read)
        ctx = FactContext(ev, t, dt, self.history, avail_before, self.fraud_payees)
        decision, reasons, matched_rules = run_rules(self.rules, self.default, ctx.get)
        reasons = list(reasons)
        matched = [r["id"] for r in matched_rules]
        freeze = any(r["then"]["decision"] == "DECLINE" and r["then"].get("freeze") for r in matched_rules)
        facts = {n: ctx.get(n) for n in self.fact_names}
        rule_decision = decision
        # 5. hold capacity: final HOLDs per Dhaka-clock hour of the event's ts (PS §10.3)
        if decision == "HOLD":
            hour_key = ev["ts"][:13]
            used = self.holds_per_hour.get(hour_key, 0)
            if used >= self.hold_capacity:
                decision, reasons = "APPROVE", ["HOLD_CAPACITY_EXCEEDED"]
            else:
                self.holds_per_hour[hour_key] = used + 1
        # 6. freeze
        actions = []
        if decision == "DECLINE" and freeze:
            actions = [{"type": "FREEZE", "account_id": acc}]
            self.frozen.add(acc)
        # 7. apply the money effect, set balance_after, (the sequencer stores the response)
        cp = ev.get("counterparty") or {}
        to = None
        if t_type == "TRANSFER" and ev.get("rail") == "INTERNAL" and cp.get("account_id") in self.avail:
            to = cp["account_id"]
        if decision == "APPROVE":
            self.avail[acc] -= amount
            if to is not None:
                self.avail[to] += amount
        elif decision == "HOLD":
            self.avail[acc] -= amount
            self.holds[ev["seq"]] = {"account": acc, "amount": amount, "to": to, "open": True}
        expl = self._explain(decision, rule_decision, reasons, matched, facts, actions)
        return 200, self._body(decision, reasons, matched, actions, acc, facts, expl)

    def _body(self, decision, reasons, matched, actions, acc, facts, explanation):
        return {"decision": decision, "reason_codes": list(reasons), "matched_rules": list(matched),
                "actions": actions, "balance_after": self.avail[acc], "facts": facts,
                "explanation": explanation}

    @staticmethod
    def _explain(decision, rule_decision, reasons, matched, facts, actions):
        def fmt(v):
            return {True: "true", False: "false", None: "null"}.get(v, str(v)) if not isinstance(v, int) \
                or isinstance(v, bool) else str(v)
        fs = ", ".join("%s=%s" % (k, fmt(v)) for k, v in facts.items())
        if matched:
            head = "%s by %s (%s)" % (decision, ", ".join(matched), ", ".join(reasons))
        else:
            head = "%s by the ruleset default (%s); no rule matched" % (decision, ", ".join(reasons))
        if rule_decision != decision:
            head += "; the rules said %s but this hour's analyst hold capacity is used up" % rule_decision
        if actions:
            head += "; account frozen"
        return head + ("; facts: " + fs + "." if fs else ".")
