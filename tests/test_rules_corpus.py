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
    if item["when"] is None or "unknown." in norm(item["when"]):
        return True
    return norm(_flat(res["when"])) == norm(_flat(item["when"]))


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


async def run_llm():
    t0 = time.time()
    res = await asyncio.gather(*(compiler._compile_text(i["text"], time.monotonic() + 8) for i in CORPUS))
    return res, time.time() - t0


def main():
    if "--llm" in sys.argv:
        res, dt = asyncio.run(run_llm())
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
        bad = 0
        for i, r, c in zip(CORPUS, res, asyncio.run(run_offline_compile())):
            if r is None:
                continue
            if c is None or c.get("source") != "hand" or norm(c["when"]) != norm(r["when"]):
                bad += 1
                print("OFFLINE COMPILE MISMATCH:", i["text"][:100])
        print("compile with RULES_LLM=off goes through the fallback parser: %s" % ("OK" if bad == 0 else "FAIL (%d)" % bad))
        # an LLM tree with a made-up keyword is detected and renamed to unknown.* (always missing, never echoed)
        t = {"all": [{"fact": "f.senders_to_cp_15m", "op": "gte", "value": 3}, {"not": {"fact": "event.amount", "op": "gt", "value": 1}}]}
        guard = compiler._bad_facts(t) == {"f.senders_to_cp_15m"} and \
            compiler._rename_bad(t, {"f.senders_to_cp_15m"})["all"][0]["fact"] == "unknown.f.senders_to_cp_15m"
        print("invented-keyword guard: %s" % ("OK" if guard else "FAIL"))
        bad += 0 if guard else 1
        sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
