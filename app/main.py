"""Night Watch HTTP layer: GET /health and POST /decide (PS §5, §8).

Request flow for POST /decide:
  body -> JSON object? (400 MALFORMED_JSON) -> shape validation (400 MISSING_FIELD / INVALID_FIELD / UNKNOWN_TYPE)
  -> session known? (400 UNKNOWN_SESSION; SESSION_START creates it) -> accounts known? (400 UNKNOWN_ACCOUNT)
  -> sequencer: duplicate / mismatch / stale / buffer until its seq's turn -> engine pipeline -> response.
One process, one event loop: all state is in memory in `SESSIONS`.
"""
import json
import logging
import os
import time

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .engine import Night
from .sequencer import Sequencer
from .validation import MONEY, validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("nightwatch")

if not os.environ.get("GEMINI_API_KEY") and not os.path.exists(os.path.join(os.path.dirname(__file__), "..", ".env")):
    # W-06: without the key every rule text falls back to the hand-written parser (or never matches)
    log.warning("GEMINI_API_KEY is NOT set: rule texts cannot be compiled by Gemini; fallback parser only")
else:
    log.info("GEMINI_API_KEY present")

SESSIONS = {}                 # session_id -> Sequencer (seq.night is the Night)
SESSION_IDLE_GC_S = 6 * 3600
_req_count = 0


def err(code, status=400):
    return JSONResponse({"error": code}, status_code=status)


def _gc():
    now = time.monotonic()
    for sid in [s for s, q in SESSIONS.items() if now - q.last_activity > SESSION_IDLE_GC_S]:
        SESSIONS.pop(sid, None)


async def health(request: Request):
    return JSONResponse({"status": "ok"})


async def decide(request: Request):
    global _req_count
    _req_count += 1
    if _req_count % 500 == 0:
        _gc()
    raw = await request.body()
    try:
        ev = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return err("MALFORMED_JSON")
    if not isinstance(ev, dict):
        return err("MALFORMED_JSON")
    code = validate(ev)
    if code:
        return err(code)

    sid, t_type = ev["session_id"], ev["type"]
    q = SESSIONS.get(sid)
    if q is None:
        if t_type != "SESSION_START":
            return err("UNKNOWN_SESSION")
        night = Night(sid, ev["config"])
        q = Sequencer(night)
        q.next_seq = ev["seq"]
        SESSIONS[sid] = q
    night = q.night

    if t_type in MONEY:
        if not night.known_account(ev["account_id"]):
            return err("UNKNOWN_ACCOUNT")
        if t_type == "TRANSFER" and ev.get("rail") == "INTERNAL" \
                and not night.known_account(ev["counterparty"].get("account_id")):
            return err("UNKNOWN_ACCOUNT")

    status, body = await q.submit(ev)
    return JSONResponse(body, status_code=status)


app = Starlette(routes=[
    Route("/health", health, methods=["GET", "HEAD"]),
    Route("/decide", decide, methods=["POST"]),
])
