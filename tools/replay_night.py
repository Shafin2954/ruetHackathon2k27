#!/usr/bin/env python3
"""Replay a Night Watch night file against a running service and diff every graded field.

Usage:
  python tools/replay_night.py --base http://localhost:8000 problem/Night_Watch_Night_0.json [more.json ...]
  python tools/replay_night.py --base https://your-app.example.com night.json --dup     # also resend every delivery (idempotency)
  python tools/replay_night.py --selftest

Night file format (same as problem/Night_Watch_Night_0.json):
  {"night": ..., "deliveries": [{"wave": "seq"|"ooo", "block": int?, "event": {...}, "status": int, "body": {...}}, ...]}
  - "seq" deliveries are sent one at a time, waiting for each response.
  - consecutive "ooo" deliveries with the same "block" are sent concurrently, started in listed order, STAGGER_MS apart.
  - optional per-delivery "raw": "<string>" sends that exact body instead of JSON(event) (for MALFORMED_JSON tests).
  - optional per-delivery "delay_ms": sleep before sending (to simulate late copies / gap timeouts).

Graded fields compared: HTTP status, error code, decision, reason_codes, matched_rules, actions, balance_after,
and every key of the expected facts (type-strict: true != 1). explanation is not compared.
The session_id is suffixed with a run id so the same file can be replayed many times against one server
(use --keep-session to disable).

Stdlib only.
"""
import argparse
import json
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor

STAGGER_MS = 30
TIMEOUT_S = 8.0
GRADED = ["decision", "reason_codes", "matched_rules", "actions", "balance_after"]


def post(base, payload_bytes):
    req = urllib.request.Request(base.rstrip("/") + "/decide", data=payload_bytes,
                                 headers={"Content-Type": "application/json"}, method="POST")
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S + 2) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except Exception as e:  # timeout / connection error
        return None, None, time.time() - t0, repr(e)
    dt = time.time() - t0
    try:
        body = json.loads(raw.decode("utf-8"))
    except Exception:
        return status, None, dt, "body is not JSON: %r" % raw[:200]
    return status, body, dt, None


def same(a, b):
    """Type-strict JSON equality (bool is not int)."""
    if type(a) is not type(b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
            return a == b
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def compare(exp_status, exp_body, status, body):
    """Return (checks_total, checks_passed, problems[list of str], warnings[list of str])."""
    problems, warnings = [], []
    total = passed = 0

    def check(name, ok, detail):
        nonlocal total, passed
        total += 1
        if ok:
            passed += 1
        else:
            problems.append("%s: %s" % (name, detail))

    check("status", status == exp_status, "expected %s got %s" % (exp_status, status))
    if body is None:
        # every remaining check fails
        n = 1 if "error" in exp_body else len([k for k in GRADED if k in exp_body]) + len(exp_body.get("facts") or {})
        total += n
        problems.append("no JSON body: %d more checks failed" % n)
        return total, passed, problems, warnings
    if "error" in exp_body:
        check("error", same(body.get("error"), exp_body["error"]), "expected %r got %r" % (exp_body["error"], body.get("error")))
        return total, passed, problems, warnings
    for k in GRADED:
        if k in exp_body:
            check(k, same(body.get(k), exp_body[k]), "expected %s got %s" % (json.dumps(exp_body[k]), json.dumps(body.get(k))))
    exp_facts = exp_body.get("facts")
    if exp_facts is not None:
        got_facts = body.get("facts") or {}
        for fk, fv in exp_facts.items():
            check("facts." + fk, fk in got_facts and same(got_facts[fk], fv),
                  "expected %s got %s" % (json.dumps(fv), json.dumps(got_facts.get(fk, "<absent>"))))
        extra = sorted(set(got_facts) - set(exp_facts))
        if extra:
            warnings.append("extra facts not expected (may be harmless, check RL §1.6/PS §8.2): %s" % extra)
    if body.get("decision") in ("APPROVE", "HOLD", "DECLINE") and not isinstance(body.get("explanation"), str):
        warnings.append("money event without explanation string (required, not scored)")
    return total, passed, problems, warnings


def group_waves(deliveries):
    groups, cur, cur_key = [], [], None
    for d in deliveries:
        if d.get("wave") == "ooo":
            key = ("ooo", d.get("block"))
            if cur and cur_key == key:
                cur.append(d)
                continue
            if cur:
                groups.append(cur)
            cur, cur_key = [d], key
        else:
            if cur:
                groups.append(cur)
            groups.append([d])
            cur, cur_key = [], None
    if cur:
        groups.append(cur)
    return groups


def payload_of(d, run_suffix):
    if "raw" in d:
        return d["raw"].encode("utf-8")
    ev = dict(d["event"])
    if run_suffix and isinstance(ev.get("session_id"), str):
        ev["session_id"] = ev["session_id"] + run_suffix
    return json.dumps(ev).encode("utf-8")


def run_night(base, path, keep_session=False, dup=False, verbose=False):
    night = json.load(open(path, encoding="utf-8"))
    suffix = "" if keep_session else "-r" + uuid.uuid4().hex[:6]
    results = {}  # index -> (status, body, dt, err)
    lock = threading.Lock()
    idx = {id(d): i for i, d in enumerate(night["deliveries"])}

    def send(d, delay_s=0.0):
        if delay_s:
            time.sleep(delay_s)
        if d.get("delay_ms"):
            time.sleep(d["delay_ms"] / 1000.0)
        r = post(base, payload_of(d, suffix))
        with lock:
            results[idx[id(d)]] = r

    for g in group_waves(night["deliveries"]):
        if len(g) == 1:
            send(g[0])
        else:
            with ThreadPoolExecutor(max_workers=len(g)) as ex:
                for j, d in enumerate(g):
                    ex.submit(send, d, j * STAGGER_MS / 1000.0)

    tot = ok = full = 0
    max_dt = 0.0
    lines = []
    for i, d in enumerate(night["deliveries"]):
        status, body, dt, err = results[i]
        max_dt = max(max_dt, dt)
        ev = d.get("event") or {}
        t, p, probs, warns = compare(d["status"], d["body"], status, body)
        if err:
            probs.insert(0, err)
        if dt > TIMEOUT_S:
            probs.insert(0, "TIMEOUT %.2fs > 8s (grader fails every check)" % dt)
            p = 0
        tot += t
        ok += p
        full += 1 if p == t and not probs else 0
        tag = "PASS" if (p == t and not probs) else "FAIL"
        lines.append("  [%s] #%d seq=%s %s wave=%s %.0fms  %d/%d" % (tag, i, ev.get("seq"), ev.get("type"), d.get("wave"), dt * 1000, p, t))
        for x in probs:
            lines.append("        - " + x)
        if verbose or tag == "FAIL":
            for w in warns:
                lines.append("        ~ " + w)

    dup_line = ""
    if dup:
        dup_ok = dup_tot = 0
        for i, d in enumerate(night["deliveries"]):
            status, body, dt, err = post(base, payload_of(d, suffix))
            first = results[i]
            dup_tot += 1
            if status == first[0] and same(_strip(body), _strip(first[1])):
                dup_ok += 1
            else:
                lines.append("  [DUP-FAIL] #%d seq=%s first=%s/%s dup=%s/%s" % (
                    i, (d.get("event") or {}).get("seq"), first[0], json.dumps(_strip(first[1]))[:160], status, json.dumps(_strip(body))[:160]))
        dup_line = "  duplicates identical: %d/%d" % (dup_ok, dup_tot)

    print("NIGHT %s (%s) session suffix %r" % (night.get("night"), path, suffix))
    print("\n".join(lines))
    if dup_line:
        print(dup_line)
    summary = "REPLAY %s: checks %d/%d, deliveries fully correct %d/%d, max latency %.0fms" % (
        night.get("night"), ok, tot, full, len(night["deliveries"]), max_dt * 1000)
    print(summary)
    return ok == tot


def _strip(b):
    if not isinstance(b, dict):
        return b
    return {k: v for k, v in b.items() if k != "explanation"}


def selftest():
    exp = {"decision": "HOLD", "reason_codes": ["X"], "matched_rules": ["R"], "actions": [], "balance_after": 5,
           "facts": {"a": 1, "b": True, "c": None}}
    good = dict(exp, explanation="x")
    assert compare(200, exp, 200, good)[:2] == (9, 9), compare(200, exp, 200, good)
    bad = dict(good, facts={"a": 1, "b": 1, "c": None})
    t, p, probs, _ = compare(200, exp, 200, bad)
    assert (t, p) == (9, 8), (t, p, probs)
    assert compare(400, {"error": "MISSING_FIELD"}, 400, {"error": "MISSING_FIELD"})[:2] == (2, 2)
    assert compare(400, {"error": "MISSING_FIELD"}, 400, {"error": "INVALID_FIELD"})[:2] == (2, 1)
    g = group_waves([{"wave": "seq"}, {"wave": "ooo", "block": 0}, {"wave": "ooo", "block": 0}, {"wave": "seq"}])
    assert [len(x) for x in g] == [1, 2, 1], g
    print("selftest OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="service base URL, e.g. http://localhost:8000")
    ap.add_argument("--keep-session", action="store_true", help="do not suffix session_id")
    ap.add_argument("--dup", action="store_true", help="after the run, resend every delivery and require identical responses")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("files", nargs="*")
    a = ap.parse_args()
    if a.selftest:
        selftest()
        return 0
    if not a.base or not a.files:
        ap.error("--base and at least one night file are required")
    all_ok = True
    for f in a.files:
        all_ok &= run_night(a.base, f, a.keep_session, a.dup, a.verbose)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
