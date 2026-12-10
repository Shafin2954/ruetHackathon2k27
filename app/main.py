"""Night Watch HTTP layer: GET /health and POST /decide.

Skeleton version: every valid JSON object gets the plain ACK. The engine is wired in by later commits.
"""
import json

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

ACK = {"decision": "ACK", "reason_codes": ["NONE"], "matched_rules": [], "actions": []}


async def health(request: Request):
    return JSONResponse({"status": "ok"})


async def decide(request: Request):
    raw = await request.body()
    try:
        event = json.loads(raw.decode("utf-8"))
    except Exception:
        return JSONResponse({"error": "MALFORMED_JSON"}, status_code=400)
    if not isinstance(event, dict):
        return JSONResponse({"error": "MALFORMED_JSON"}, status_code=400)
    return JSONResponse(ACK)


app = Starlette(routes=[
    Route("/health", health, methods=["GET", "HEAD"]),
    Route("/decide", decide, methods=["POST"]),
])
