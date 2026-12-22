"""Rule-text corpus check (no server). Owner: rules (A until B takes over).

  python -X utf8 tests/test_rules_corpus.py            # fallback parser only (offline, deterministic)
  python -X utf8 tests/test_rules_corpus.py --llm      # full compile path (LLM first), needs keys in .env

The offline mode also runs the real compile path (compiler._compile_text) with RULES_LLM=off and checks that
every text the parser handles comes back with source "hand" and the same tree (W-07: a compile with both
LLMs disabled must go through the fallback parser, not drop the rule).

Compares the compiled condition with the expected tree (exact JSON); entries whose expected tree uses an
unknown.* fact or is null are checked for outcome only (any unknown name is equally "missing").
"""
import asyncio
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import compiler  # noqa: E402
from app.fallback_parser import parse_rule  # noqa: E402

import glob  # noqa: E402

# Every tests/rules_corpus*.json (A's original, A's rules_corpus_wide.json built by make_rules_corpus_wide.py,
# B's rules_corpus_b.json); each item remembers its file.
CORPUS = []
for _f in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "rules_corpus*.json"))):
    for _i in json.load(open(_f, encoding="utf-8")):
        _i["_file"] = os.path.basename(_f)
        CORPUS.append(_i)
norm = lambda c: json.dumps(c, sort_keys=True, ensure_ascii=False)  # noqa: E731


def check(item, res):
    if res is None:
        return False
    th = res["then"]
    if (th["decision"], th["reason"], th["freeze"], res["stop"]) != (item["decision"], item["reason"], item["freeze"], item["stop"]):
        return False
    if item["when"] is None:
        return True
    got, want = _flat(res["when"]), _flat(item["when"])
    if "unknown." in norm(want):                        # B: strict, see _unk
        return norm(_unk(got)) == norm(_unk(want))
    return norm(got) == norm(want)


def _unk(c):
    """B: every fact outside the keyword table renamed to "unknown" (all such facts are equally missing, RL §1.6
    item 5), the rest of the tree must still match. An unknown concept compiled to a REAL keyword (a 20-minute card
    window snapped to f.card_30m) therefore fails instead of passing as 'outcome only'."""
    from app.keywords import ALL_KEYWORDS
    if isinstance(c, dict):
        if "fact" in c:
            return dict(c, fact=c["fact"] if c["fact"] in ALL_KEYWORDS else "unknown")
        return {k: _unk(v) for k, v in c.items()}
    if isinstance(c, list):
        return [_unk(x) for x in c]
    return c


def _flat(c):
    """all-inside-all, any-inside-any and one-element groups mean the same thing; compare them flattened."""
    if isinstance(c, dict):
        for k in ("all", "any"):
            if k in c:
                out = []
                for x in (_flat(y) for y in c[k]):
                    out.extend(x[k] if isinstance(x, dict) and k in x and len(x) == 1 else [x])
                return out[0] if len(out) == 1 else {k: out}       # all[x] == any[x] == x
        if "not" in c:
            return {"not": _flat(c["not"])}
    return c


async def run_offline_compile():
    os.environ["RULES_LLM"] = "off"
    return await asyncio.gather(*(compiler._compile_text(i["text"], time.monotonic() + 8) for i in CORPUS))


# B: --llm spends real OpenAI credit that the graders' 48 h run also needs (W-08). Guards:
#   --max N      compile at most N texts (default 150: about $0.20 measured, gpt-5.4-mini, reasoning none)
#   --only FILE  only items from that corpus file (e.g. rules_corpus_hard.json)
#   at most 6 requests in flight; real token usage is read from every OpenAI response and printed.
USAGE = {"calls": 0, "in": 0, "cached": 0, "out": 0}


def _track_usage():
    orig = compiler._client_get

    class Rec:
        def __init__(self, c):
            self.c = c

        async def post(self, url, *a, **k):
            r = await self.c.post(url, *a, **k)
            if "api.openai.com" in str(url):
                USAGE["calls"] += 1
                try:
                    u = r.json().get("usage") or {}
                    USAGE["in"] += u.get("prompt_tokens", 0)
                    USAGE["cached"] += (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                    USAGE["out"] += u.get("completion_tokens", 0)
                except Exception:  # noqa: BLE001
                    pass
            return r

        def __getattr__(self, n):
            return getattr(self.c, n)

    compiler._client_get = lambda: Rec(orig())


async def run_llm():
    _track_usage()
    sem = asyncio.Semaphore(6)

    async def one(i):
        async with sem:
            return await compiler._compile_text(i["text"], time.monotonic() + 8)
    t0 = time.time()
    res = await asyncio.gather(*(one(i) for i in CORPUS))
    return res, time.time() - t0


def _select():
    global CORPUS
    if "--only" in sys.argv:
        f = sys.argv[sys.argv.index("--only") + 1]
        CORPUS = [i for i in CORPUS if i["_file"] == f]
    cap = int(sys.argv[sys.argv.index("--max") + 1]) if "--max" in sys.argv else 150
    if "--llm" in sys.argv:
        os.environ["RULES_LLM"] = "on"      # off by default
    if "--llm" in sys.argv and len(CORPUS) > cap:
        print("capping --llm run to %d of %d texts (credit guard)" % (cap, len(CORPUS)))
        CORPUS = CORPUS[:cap]


def main():
    _select()
    if "--llm" in sys.argv:
        res, dt = asyncio.run(run_llm())
        src = {}
        for r in res:
            s_ = (r or {}).get("source", "none")
            src[s_] = src.get(s_, 0) + 1
        cost = (USAGE["in"] - USAGE["cached"]) * 1e-6 + USAGE["cached"] * 0.25e-6 + USAGE["out"] * 5e-6
        print("openai: %d calls, %d input tokens (%d cached), %d output tokens; pessimistic cost $%.3f; sources %s"
              % (USAGE["calls"], USAGE["in"], USAGE["cached"], USAGE["out"], cost, src))
    else:
        res, dt = [parse_rule(i["text"]) for i in CORPUS], 0.0
    ok, per = 0, {}
    for i, r in zip(CORPUS, res):
        good = check(i, r)
        ok += good
        f = per.setdefault(i["_file"], [0, 0])
        f[0] += good
        f[1] += 1
        if not good:
            print("MISS [%s] %s:" % (i["_file"], i.get("note", "")), i["text"][:110])
            print("   want:", norm(i["when"]), i["decision"], i["reason"], i["freeze"], i["stop"])
            print("   got: ", (norm(r["when"]), r["then"]["decision"], r["then"]["reason"], r["then"]["freeze"], r["stop"]) if r else None)
    for f, (a, b) in sorted(per.items()):
        print("  %s: %d/%d" % (f, a, b))
    print("corpus: %d/%d %s (%.1fs)" % (ok, len(CORPUS), "llm" if "--llm" in sys.argv else "fallback", dt))
    if "--llm" not in sys.argv:
        # B (after W-15): the compile path may now legitimately CHANGE the parser's tree (window / include-current guard
        # renames a mismatched leaf to unknown.*), so "same tree as parse_rule" is no longer the invariant. Score the
        # compile path itself (what production runs with the LLM down) and fail only on a REGRESSION: the raw parser
        # tree is right but the compiled tree is wrong (or not from the hand parser).
        bad, comp_ok, comp = 0, 0, asyncio.run(run_offline_compile())
        for i, r, c in zip(CORPUS, res, comp):
            comp_ok += check(i, c)
            if r is None:
                continue
            if c is None or not str(c.get("source", "")).startswith("hand") or (check(i, r) and not check(i, c)):
                bad += 1
                print("OFFLINE COMPILE REGRESSION [%s] %s:" % (i["_file"], i.get("note", "")), i["text"][:100])
                print("   parser: ", norm(r["when"]))
                print("   compile:", norm(c["when"]) if c else None, (c or {}).get("source"))
        print("compile path with RULES_LLM=off: %d/%d" % (comp_ok, len(CORPUS)))
        print("compile with RULES_LLM=off never worse than the fallback parser: %s" % ("OK" if bad == 0 else "FAIL (%d)" % bad))
        # an LLM tree with a made-up keyword is detected and renamed to unknown.* (always missing, never echoed)
        t = {"all": [{"fact": "f.senders_to_cp_15m", "op": "gte", "value": 3}, {"not": {"fact": "event.amount", "op": "gt", "value": 1}}]}
        guard = compiler._bad_facts(t) == {"f.senders_to_cp_15m"} and \
            compiler._rename_bad(t, {"f.senders_to_cp_15m"})["all"][0]["fact"] == "unknown.f.senders_to_cp_15m"
        print("invented-keyword guard: %s" % ("OK" if guard else "FAIL"))
        bad += 0 if guard else 1
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
