"""Rule compiler: English rule text -> compiled rule (RL §1.1, §1.7).

Strategy (deterministic and bounded in time):
  1. Outcome (decision, reason, freeze, stop) is read with fixed regexes: the desk always uses the same
     outcome words (RL §1.7 outcome table), so no model is needed for it.
  2. The condition is compiled by an LLM (OpenAI gpt-5.4-mini, reasoning off, JSON output; raced with Gemini
     flash-lite when slow/failing) with the keyword table in the prompt, then validated strictly (shape, ops,
     value types). Cached by exact text. (The Gemini key turned out to be free tier: 20 requests/day/model.)
  3. If the LLM fails/times out/returns invalid JSON, the hand-written parser (app/fallback_parser.py) is tried.
  4. If both fail the rule gets a condition that never matches (logged). We never answer 422 for a partial
     failure: the expected answer is always the ACK (RL §1.8), so ACK + best effort scores more.
All rules of a ruleset compile in parallel; total budget COMPILE_BUDGET_S (< 8 s request limit).
"""
import asyncio
import json
import logging
import os
import re
import time

import httpx

from .keywords import ALL_KEYWORDS, FEATURES
from .phrases import INC_RE, NEG_RE
from .prompt import SYSTEM_PROMPT

log = logging.getLogger("nightwatch.compiler")

OPS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}
DECISIONS = {"APPROVE", "HOLD", "DECLINE"}
REASONS = {"ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM", "CARD_TESTING",
           "DORMANT_REACTIVATION", "NONE"}
COMPILE_BUDGET_S = float(os.environ.get("COMPILE_BUDGET_S", "6.0"))
MODEL = os.environ.get("RULES_MODEL", "gpt-5.4-mini")            # OpenAI, reasoning_effort none
FALLBACK_MODEL = os.environ.get("RULES_FALLBACK_MODEL", "gemini-3.5-flash-lite")  # Gemini free tier
HEDGE_AFTER_S = float(os.environ.get("HEDGE_AFTER_S", "2.5"))
PRIMARY_ALONE_S = float(os.environ.get("PRIMARY_ALONE_S", "4.5"))   # OpenAI wait when the hand parser has a tree
NEVER = {"never": True}

_cache = {}        # text -> compiled dict (without id)
_inflight = {}     # text -> asyncio.Task
_client = None


def _api_key():
    k = os.environ.get("GEMINI_API_KEY", "").strip().strip('"').strip("'")
    if not k:
        try:
            with open(os.path.join(os.path.dirname(__file__), "..", ".env"), encoding="utf-8") as f:
                for line in f:
                    if line.startswith("GEMINI_API_KEY="):
                        k = line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            pass
    # The team lead's key is a bound Google key ("AQ." prefix); tolerate the prefix being lost in copy/paste.
    if k and not k.startswith(("AQ.", "AIza")):
        k = "AQ." + k
    return k


# ---------------------------------------------------------------- outcome (deterministic)
_QUOTED = re.compile(r'"[^"]*"|“[^”]*”')
_REASON_PHRASES = [
    (r"account takeover", "ACCOUNT_TAKEOVER"),
    (r"mule activity", "MULE_ACTIVITY"),
    (r"social engineering scam", "SOCIAL_ENGINEERING_SCAM"),
    (r"card testing", "CARD_TESTING"),
    (r"dormant reactivation", "DORMANT_REACTIVATION"),
    (r"no fraud reason", "NONE"),
]


def extract_outcome(text):
    """Return dict with decision/reason/freeze/stop, each None if not found unambiguously."""
    t = _QUOTED.sub(" ", text).lower().replace("’", "'")
    words = (("approve", "APPROVE"), ("hold", "HOLD"), ("decline", "DECLINE"))
    # the desk's outcome form is "approve it / hold it / decline it" (RL §1.7); "three things hold:" is not an outcome
    dec = {d for w, d in words if re.search(r"\b%s\s+(?:it|this(?: one)?|the (?:payment|transfer|event))\b" % w, t)}
    if len(dec) != 1:
        loose = re.sub(r"\b(?:things|these|conditions|both|all|they|that|which)\s+(?:all\s+|both\s+)?hold\b|\bholds?\s*:", " ", t)
        dec = {d for w, d in words if re.search(r"\b%s\b" % w, loose)}
    reasons = {code for p, code in _REASON_PHRASES if re.search(r"\b" + p + r"\b", t)}
    stop_true = bool(re.search(r"(don'?t|do not|never)\s+check\s+any\s+(further|more|other)\s+rules?", t))
    stop_false = bool(re.search(r"keep\s+checking\s+the\s+rest", t))
    return {
        "decision": dec.pop() if len(dec) == 1 else None,
        "reason": reasons.pop() if len(reasons) == 1 else None,
        "freeze": bool(re.search(r"\bfreeze\s+the\s+account\b", t)),
        "stop": True if stop_true and not stop_false else (False if stop_false and not stop_true else None),
    }


# ---------------------------------------------------------------- validation of a condition tree
class BadTree(Exception):
    pass


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_cond(c, depth=1):
    if not isinstance(c, dict):
        raise BadTree("condition not an object")
    if depth > 12:
        raise BadTree("too deep")
    keys = set(c)
    if keys == {"all"} or keys == {"any"}:
        lst = c["all"] if "all" in c else c["any"]
        if not isinstance(lst, list):
            raise BadTree("all/any not a list")
        return {next(iter(keys)): [check_cond(x, depth + 1) for x in lst]}
    if keys == {"not"}:
        return {"not": check_cond(c["not"], depth + 1)}
    if "fact" not in c or "op" not in c:
        raise BadTree("leaf without fact/op: %r" % (c,))
    fact, op, val = c["fact"], c["op"], c.get("value")
    if not isinstance(fact, str) or op not in OPS:
        raise BadTree("bad fact/op %r %r" % (fact, op))
    if op in ("gt", "gte", "lt", "lte") and not _num(val):
        raise BadTree("numeric op with non-number %r" % (val,))
    if op in ("in", "not_in", "contains_any") and not isinstance(val, list):
        raise BadTree("list op without list")
    if op in ("eq", "neq") and isinstance(val, (list, dict)):
        raise BadTree("eq with list")
    if op == "is_missing":
        val = None
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return {"fact": fact, "op": op, "value": val}


# ---------------------------------------------------------------- LLM call
def _client_get():
    global _client
    if _client is None:
        _client = httpx.AsyncClient(timeout=httpx.Timeout(COMPILE_BUDGET_S, connect=3.0),
                                    limits=httpx.Limits(max_keepalive_connections=32, keepalive_expiry=240.0))
    return _client


def llm_enabled():
    """The paid LLM APIs are used only with RULES_LLM=on. Default off: /decide is public, so anyone could spend the credit."""
    return os.environ.get("RULES_LLM", "off").strip().lower() == "on"


async def warmup():
    """Open the TLS connections to the LLM APIs before the first night (cold first compile took ~5 s on Render)."""
    if not llm_enabled():
        return
    try:
        if _openai_key():
            await _client_get().get("https://api.openai.com/v1/models/" + MODEL,
                                    headers={"Authorization": "Bearer " + _openai_key()}, timeout=10)
        if _api_key():
            await _client_get().get("https://generativelanguage.googleapis.com/v1beta/models/" + FALLBACK_MODEL,
                                    headers={"x-goog-api-key": _api_key()}, timeout=10)
    except Exception as e:  # noqa: BLE001
        log.warning("LLM warmup failed: %s", e)


async def _llm(text, model, timeout):
    key = _api_key()
    if not key:
        raise RuntimeError("no GEMINI_API_KEY")
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": "Text: " + text + "\nOutput:"}]}],
        "generationConfig": _gen_config(model),
    }
    url = "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent" % model
    r = await _client_get().post(url, json=body, headers={"x-goog-api-key": key}, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError("gemini %s: %s" % (r.status_code, r.text[:200]))
    data = r.json()
    parts = data["candidates"][0]["content"]["parts"]
    out = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    out = out.strip()
    if out.startswith("```"):
        out = re.sub(r"^```(json)?|```$", "", out.strip()).strip()
    return json.loads(out)


def _openai_key():
    k = os.environ.get("OPENAI_API_KEY", "").strip().strip('"').strip("'")
    if not k:
        try:
            with open(os.path.join(os.path.dirname(__file__), "..", ".env"), encoding="utf-8") as f:
                for line in f:
                    if line.startswith("OPENAI_API_KEY="):
                        k = line.split("=", 1)[1].strip().strip('"').strip("'")
        except OSError:
            pass
    return k


async def _llm_openai(text, model, timeout):
    key = _openai_key()
    if not key:
        raise RuntimeError("no OPENAI_API_KEY")
    body = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": "Text: " + text + "\nOutput:"}],
        "response_format": {"type": "json_object"},
        "seed": 7,
    }
    if model.startswith("gpt-5") or model.startswith("gpt-6") or model.startswith("o"):
        body["reasoning_effort"] = os.environ.get("OPENAI_REASONING", "none")
    else:
        body["temperature"] = 0
    r = await _client_get().post("https://api.openai.com/v1/chat/completions", json=body,
                                 headers={"Authorization": "Bearer " + key}, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError("openai %s: %s" % (r.status_code, r.text[:200]))
    out = r.json()["choices"][0]["message"]["content"].strip()
    return json.loads(out)


def _merge(llm_obj, outcome):
    """Validate the LLM object and let the deterministic outcome win where it is unambiguous."""
    if not isinstance(llm_obj, dict) or "when" not in llm_obj:
        raise BadTree("no when")
    when = check_cond(llm_obj["when"])
    dec = outcome["decision"] or llm_obj.get("decision")
    reason = outcome["reason"] or llm_obj.get("reason")
    stop = outcome["stop"] if outcome["stop"] is not None else llm_obj.get("stop")
    freeze = outcome["freeze"] or bool(llm_obj.get("freeze") is True)
    if dec not in DECISIONS or reason not in REASONS or not isinstance(stop, bool):
        raise BadTree("bad outcome %r %r %r" % (dec, reason, stop))
    return {"when": when, "then": {"decision": dec, "reason": reason, "freeze": bool(freeze and dec == "DECLINE")},
            "stop": stop}


async def _try_model(text, model, deadline, outcome):
    remaining = deadline - time.monotonic()
    if remaining < 0.5:
        raise RuntimeError("no time left")
    if model.startswith(("gpt-", "o3", "o4")):
        obj = await _llm_openai(text, model, timeout=remaining - 0.2)
    else:
        obj = await _llm(text, model, timeout=remaining - 0.2)
    res = _merge(obj, outcome)
    res["source"] = "llm:" + model
    return res


async def _llm_hedged(text, deadline, outcome, errors, hedge=True):
    """Primary model first; start the fallback model if the primary errors or is slow (only when hedge=True).
    First valid wins."""
    primary = asyncio.ensure_future(_try_model(text, MODEL, deadline, outcome))
    tasks = {primary}
    secondary = None
    try:
        started = time.monotonic()
        while tasks:
            remaining = deadline - time.monotonic()         # hard deadline: httpx timeouts are per read, not total
            if remaining <= 0:
                errors.append("llm: deadline")
                return None
            timeout = remaining if (secondary or not hedge) else \
                max(0.0, min(remaining, started + HEDGE_AFTER_S - time.monotonic()))
            done, _ = await asyncio.wait(tasks, timeout=timeout, return_when=asyncio.FIRST_COMPLETED)
            if not done and (secondary is not None or not hedge):
                continue                                    # loop re-checks the deadline
            if not done and secondary is None:
                secondary = asyncio.ensure_future(_try_model(text, FALLBACK_MODEL, deadline, outcome))
                tasks.add(secondary)
                continue
            for t in done:
                tasks.discard(t)
                if t.exception() is None:
                    return t.result()
                errors.append(str(t.exception())[:200])
                if secondary is None and hedge:
                    secondary = asyncio.ensure_future(_try_model(text, FALLBACK_MODEL, deadline, outcome))
                    tasks.add(secondary)
        return None
    finally:
        for t in tasks:
            t.cancel()


def _bad_facts(c):
    """Fact names that are neither keywords of the table nor an explicit unknown.* (an LLM invented them)."""
    if isinstance(c, dict):
        if "fact" in c:
            f = c["fact"]
            return set() if (f in ALL_KEYWORDS or f.startswith("unknown.")) else {f}
        out = set()
        for k in ("all", "any"):
            for x in c.get(k, []):
                out |= _bad_facts(x)
        if "not" in c:
            out |= _bad_facts(c["not"])
        return out
    return set()


# W-15: an LLM "snaps" a window the table does not define to the nearest real keyword (20-minute card count ->
# f.card_30m). RL §1.6 item 5: an undefined window is a missing fact. So every windowed f.* leaf must have its own
# "W minutes" in the text (strict), and the include-current wording must not CLEARLY contradict the keyword's inc flag
# (W-21: silence or an unclear assignment trusts the tree; a false reject turns a correct rule into never-match).
_KINDS_PAREN = re.compile(r"\((?=[^()]*\b(?:transfers?|cash-?outs?|card payments?|bill payments?)\b)[^()]*\)")
_CLAUSE_CUT = re.compile(
    r"[;:]|\.(?:\s|$)|,\s*(?:and|or|but)\b|\b(?:and|or),"
    r"|(?<!\d)(?<!missing)\s(?:and|or)\s(?!more\b|less\b|null\b|later\b|earlier\b)")


def _clean(text):
    """Lower case, quoted values blanked, the desk's outgoing-kinds list "(transfers, MFS cash-outs, card payments or
    bill payments)" blanked (its "or" is not a connector); other parentheses keep their text ("(counting this payment)")."""
    t = text.lower().replace("’", "'")
    t = re.sub(r'"[^"]*"', lambda m: '"' + "x" * (len(m.group(0)) - 2) + '"', t)
    t = _KINDS_PAREN.sub(lambda m: " " * len(m.group(0)), t)
    return t.replace("(", " ").replace(")", " ")


def _phrases_by_window(t):
    """Every "N minutes" mention, and what the include-current wording assigned to it says (True / False / None).
    A phrase belongs to the nearest window mention IN ITS OWN CLAUSE ("..., and, counting this payment, the sum ... in
    the 30 minutes ..." belongs to the 30); a phrase in a clause without a window belongs to the only window of its
    sentence, if there is exactly one; otherwise it is ignored. A window with both kinds of phrase counts as unclear."""
    wins = [(m.start(), m.end(), int(m.group(1))) for m in re.finditer(r"\b(\d+) minutes?\b", t)]
    cuts = [0] + [m.start() for m in _CLAUSE_CUT.finditer(t)] + [len(t)]
    sent_cuts = [0] + [m.start() for m in re.finditer(r"\.(?:\s|$)", t)] + [len(t)]

    def span_of(pos, bounds):
        for a, b in zip(bounds, bounds[1:]):
            if a <= pos < b:
                return a, b
        return bounds[-2], bounds[-1]

    negs = [(m.start(), m.end(), False) for m in NEG_RE.finditer(t)]
    phrases = list(negs)
    for m in INC_RE.finditer(t):
        if not any(a <= m.start() < b + 2 for a, b, _ in negs):     # "not counting this one" is a negation only
            phrases.append((m.start(), m.end(), True))
    votes = {}
    for a, b, val in phrases:
        ca, cb = span_of(a, cuts)
        near = [(i, w) for i, w in enumerate(wins) if ca <= w[0] < cb]
        if not near:
            sa, sb = span_of(a, sent_cuts)
            near = [(i, w) for i, w in enumerate(wins) if sa <= w[0] < sb]
            if len(near) != 1:
                continue
        best = min(near, key=lambda iw: ((a - iw[1][1]) if a >= iw[1][1] else (iw[1][0] - b) + 0.5))
        votes.setdefault(best[0], set()).add(val)
    said = {i: (v.pop() if len(v) == 1 else None) for i, v in votes.items()}
    return wins, said


def _window_mismatch(text, c):
    """Windowed f.* leaves whose window is not in the text, or whose include-current flag the text clearly contradicts."""
    wins, said = _phrases_by_window(_clean(text))
    bad = set()
    for f in _leaf_facts(c):
        spec = FEATURES.get(f)
        if not spec or not spec["window"]:
            continue
        same = [i for i, (_, _, n) in enumerate(wins) if n == spec["window"]]
        if not same or all(said.get(i) is not None and said[i] != spec["inc"] for i in same):
            bad.add(f)
    return bad


def _leaf_facts(c):
    if isinstance(c, dict):
        if "fact" in c:
            return [c["fact"]]
        out = []
        for k in ("all", "any"):
            for x in c.get(k, []):
                out += _leaf_facts(x)
        if "not" in c:
            out += _leaf_facts(c["not"])
        return out
    return []


def _rename_bad(c, bad):
    if isinstance(c, dict):
        if "fact" in c:
            return dict(c, fact="unknown." + c["fact"]) if c["fact"] in bad else c
        if "not" in c:
            return {"not": _rename_bad(c["not"], bad)}
        return {k: [_rename_bad(x, bad) for x in v] for k, v in c.items()}
    return c


def _hand(text):
    from .fallback_parser import parse_rule
    res = parse_rule(text)
    if res is not None:
        res["when"] = check_cond(res["when"])
    return res


async def _compile_text(text, deadline):
    outcome = extract_outcome(text)
    errors = []
    # The hand parser is instant. If it understood the text, OpenAI runs alone (capped at PRIMARY_ALONE_S) and the
    # parser's tree is the fallback; the Gemini free-tier model (unmeasured accuracy, 20 requests/day) is only raced
    # in for texts the parser cannot read.
    try:
        hand_first = _hand(text)
    except Exception as e:  # noqa: BLE001
        hand_first = None
        errors.append("hand: %s" % e)
    if llm_enabled():      # otherwise the hand-written parser works alone
        try:
            if hand_first is not None:
                res = await _llm_hedged(text, min(deadline, time.monotonic() + PRIMARY_ALONE_S), outcome, errors, hedge=False)
            else:
                res = await _llm_hedged(text, deadline, outcome, errors)
            if res is not None:
                bad = _bad_facts(res["when"]) | _window_mismatch(text, res["when"])
                if not bad:
                    return res
                # the LLM made up a keyword name or snapped a window: the hand parser's tree wins if it understood
                # the whole text and passes the same checks
                hand = dict(hand_first) if hand_first is not None else None
                if hand is not None and not (_bad_facts(hand["when"]) | _window_mismatch(text, hand["when"])):
                    hand["source"] = "hand:repair"
                    log.warning("LLM tree failed the keyword/window guard %s; using the fallback parser's tree for %r",
                                sorted(bad), text[:120])
                    return hand
                log.warning("LLM tree failed the keyword/window guard %s for %r; those leaves read a missing fact",
                            sorted(bad), text[:120])
                res["when"] = _rename_bad(res["when"], bad)      # same meaning (always missing), never echoed
                return res
        except Exception as e:  # noqa: BLE001
            errors.append("llm: %s" % e)
    if hand_first is not None:
        res = dict(hand_first)
        bad = _window_mismatch(text, res["when"])
        if bad:
            res["when"] = _rename_bad(res["when"], bad)
        res["source"] = "hand"
        log.warning("compiled by the fallback parser: %r (%s)", text[:120], errors)
        return res
    log.error("compile failed for %r: %s", text[:120], errors)
    return None


async def _compile_and_cache(text, deadline):
    try:
        res = await _compile_text(text, deadline)
        if res is not None:
            _cache[text] = res
        return res
    finally:
        _inflight.pop(text, None)


async def compile_text(text, budget=COMPILE_BUDGET_S):
    """Compile one rule text (cached by exact text). Returns compiled dict or None."""
    if text in _cache:
        return _cache[text]
    task = _inflight.get(text)
    if task is None:
        task = asyncio.ensure_future(_compile_and_cache(text, time.monotonic() + budget))
        _inflight[text] = task
    return await asyncio.shield(task)


def prefetch(ruleset):
    """Start compiling a ruleset's texts as soon as the event arrives (before its seq's turn)."""
    try:
        for r in ruleset.get("rules", []):
            t = r.get("text")
            if isinstance(t, str) and t not in _cache and t not in _inflight:
                _inflight[t] = asyncio.ensure_future(_compile_and_cache(t, time.monotonic() + COMPILE_BUDGET_S))
    except Exception:  # noqa: BLE001
        pass


async def compile_ruleset(ruleset):
    """Return the live-ruleset object used by the engine:
    {"version", "default", "rules": [compiled, sorted, enabled only], "facts": [graded fact names read]}"""
    rules = [r for r in ruleset.get("rules", []) if r.get("enabled") is True]
    rules.sort(key=lambda r: (r["priority"], r["id"]))
    results = await asyncio.gather(*(compile_text(r["text"]) for r in rules))
    compiled = []
    for r, res in zip(rules, results):
        if res is None:
            outcome = extract_outcome(r["text"])
            res = {"when": NEVER, "then": {"decision": outcome["decision"] or "APPROVE",
                                           "reason": outcome["reason"] or "NONE", "freeze": False},
                   "stop": False, "source": "failed"}
        c = dict(res)
        c["id"] = r["id"]
        compiled.append(c)
    return {"version": ruleset.get("version"), "default": ruleset.get("default") or
            {"decision": "APPROVE", "reason": "NONE"}, "rules": compiled}
