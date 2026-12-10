"""Rules module: OWNED BY WORKER B (see docs/TEAM.md).

The public names and signatures below are a frozen contract with the core (worker A).
Worker B replaces the internals; worker A only calls these names.

This stub is functional: it compiles nothing and always answers the ruleset's default,
so the core can integrate and deploy before the real compiler lands.
"""
from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "CompileError",
    "CompiledRuleset",
    "FactContext",
    "RuleResult",
    "compile_ruleset",
    "empty_ruleset",
    "evaluate",
]


class CompileError(Exception):
    """Raised when a ruleset's English cannot be compiled; core answers 422 COMPILATION_FAILED."""


@dataclass
class CompiledRuleset:
    version: str
    default: dict  # {"decision": "APPROVE"|"HOLD"|"DECLINE", "reason": "<code>"}
    rules: list = field(default_factory=list)  # worker B's internal compiled form

    def fact_names(self) -> list:
        """Built-in facts + f.* features read by ENABLED rules (never event.*), de-duplicated, stable order."""
        return []


@dataclass
class FactContext:
    history: list  # valid, non-duplicate events already processed this night, seq order, raw dicts, NOT incl. current
    available_balance: int  # available balance of event.account_id just before this event
    confirmed_fraud_payees: set  # payee account_ids confirmed FRAUD by analyst verdicts so far


@dataclass
class RuleResult:
    decision: str  # APPROVE | HOLD | DECLINE
    reason_codes: list  # ["NONE"] when nothing to report
    matched_rules: list  # rule ids in evaluation order
    freeze: bool  # any matched DECLINE rule said freeze
    facts: dict  # {name: value or None} for every name in fact_names()


def compile_ruleset(ruleset: dict) -> CompiledRuleset:
    """Blocking. Must return in < 5 s or raise CompileError. STUB: keeps only version + default."""
    return CompiledRuleset(version=str(ruleset.get("version", "")), default=dict(ruleset["default"]), rules=[])


def empty_ruleset(default: dict) -> CompiledRuleset:
    """Ruleset with no rules (after a failed SESSION_START compile): every event gets the default."""
    return CompiledRuleset(version="", default=dict(default), rules=[])


def evaluate(rs: CompiledRuleset, event: dict, ctx: FactContext) -> RuleResult:
    """STUB: no rules, so the default applies."""
    reason = rs.default.get("reason", "NONE")
    return RuleResult(
        decision=rs.default.get("decision", "APPROVE"),
        reason_codes=[reason] if reason else ["NONE"],
        matched_rules=[],
        freeze=False,
        facts={name: None for name in rs.fact_names()},
    )
