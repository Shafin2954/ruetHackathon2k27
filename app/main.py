"""Night Watch HTTP layer: GET /health and POST /decide (PS §5, §8), plus a demo page at GET /.

Request flow for POST /decide:
  body -> JSON object? (400 MALFORMED_JSON) -> shape validation (400 MISSING_FIELD / INVALID_FIELD / UNKNOWN_TYPE)
  -> session known? (400 UNKNOWN_SESSION; SESSION_START creates it) -> accounts known? (400 UNKNOWN_ACCOUNT)
  -> sequencer: duplicate / mismatch / stale / buffer until its seq's turn -> engine pipeline -> response.
One process, one event loop: all state is in memory in `SESSIONS`.
"""
import asyncio
import json
import logging
import os
import time

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse
from starlette.routing import Route

from . import compiler
from .engine import Night
from .sequencer import Sequencer
from .validation import MONEY, validate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("nightwatch")

_has_env_file = os.path.exists(os.path.join(os.path.dirname(__file__), "..", ".env"))
for _k in ("OPENAI_API_KEY", "GEMINI_API_KEY"):
    if os.environ.get(_k) or _has_env_file:
        log.info("%s present", _k)
    else:   # W-06: without keys rule texts can only be compiled by the hand-written fallback parser
        log.warning("%s is NOT set: the LLM compile path using it is disabled", _k)

SESSIONS = {}                 # session_id -> Sequencer (seq.night is the Night)
SESSION_IDLE_GC_S = 6 * 3600
_req_count = 0

with open(os.path.join(os.path.dirname(__file__), "home.html"), encoding="utf-8") as _f:
    HOME_HTML = _f.read()


def err(code, status=400):
    return JSONResponse({"error": code}, status_code=status)


def _gc():
    now = time.monotonic()
    for sid in [s for s, q in SESSIONS.items() if now - q.last_activity > SESSION_IDLE_GC_S]:
        SESSIONS.pop(sid, None)


async def home(request: Request):
    return HTMLResponse(HOME_HTML)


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


async def _self_ping():
    """Render Free spins a service down after 15 minutes without inbound traffic, and a cold start (~30 s+) would miss the
    8 s limit. Requesting our own public URL goes through Render's proxy, so it counts as inbound traffic: a built-in
    pinger in addition to the external monitor. RENDER_EXTERNAL_URL is set by Render; locally nothing happens."""
    url = os.environ.get("RENDER_EXTERNAL_URL", "").rstrip("/")
    if not url.startswith("https://"):
        return
    try:
        await compiler._client_get().get(url + "/health", timeout=10)
    except Exception as e:  # noqa: BLE001
        log.warning("self-ping failed: %s", e)


async def _keep_warm():
    """Every 3 minutes: re-open the LLM connections (a night's first compile never pays the TLS handshake) and ping
    our own public /health (keeps the free instance awake)."""
    while True:
        await compiler.warmup()
        await _self_ping()
        await asyncio.sleep(180)


async def on_startup():
    asyncio.ensure_future(_keep_warm())


app = Starlette(on_startup=[on_startup], routes=[
    Route("/", home, methods=["GET"]),
    Route("/health", health, methods=["GET", "HEAD"]),
    Route("/decide", decide, methods=["POST"]),
])
