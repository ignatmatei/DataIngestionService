"""API Gateway: JWT auth, REST + WS routing, rate limiting, metrics."""
from __future__ import annotations

import logging

from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, Counter, generate_latest
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .bot_client import proxy_websocket
from .config import settings
from .db import init_db
from .routes.auth import router as auth_router
from .routes.games import router as games_router

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


limiter = Limiter(key_func=get_remote_address,
                  default_limits=[settings.RATE_LIMIT_AUTHED])

REQUEST_COUNTER = Counter(
    "gateway_requests_total", "Requests received", ["path", "method", "status"],
)


def _rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})


app = FastAPI(title=settings.APP_NAME, version=settings.VERSION)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_handler)
app.add_middleware(SlowAPIMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    response = await call_next(request)
    REQUEST_COUNTER.labels(
        path=request.url.path,
        method=request.method,
        status=str(response.status_code),
    ).inc()
    return response


@app.on_event("startup")
def startup_event():
    try:
        init_db()
    except Exception as exc:
        logger.warning("init_db failed (likely DB not ready yet): %s", exc)


@app.get("/", include_in_schema=False)
def root():
    return {"service": settings.APP_NAME, "version": settings.VERSION, "docs": "/docs"}


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(auth_router)
app.include_router(games_router)


@app.websocket("/ws/game/{game_id}")
async def ws_game(websocket: WebSocket, game_id: str, token: str = ""):
    """Authenticate via ?token=<jwt> then bridge to bot-engine.

    Browsers cannot set Authorization headers on WS handshakes, so we accept
    the JWT as a query parameter.
    """
    from .security import decode_token  # local import to avoid cycle at import time
    username = decode_token(token)
    if not username:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    try:
        await proxy_websocket(websocket, game_id)
    except WebSocketDisconnect:
        pass
