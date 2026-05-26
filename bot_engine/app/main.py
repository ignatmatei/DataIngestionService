"""Bot Engine HTTP + WebSocket API.

Routes:
    GET  /                       - service banner
    GET  /api/v1/health          - liveness
    GET  /metrics                - Prometheus
    POST /api/v1/move            - synchronous move (FEN -> UCI)
    WS   /ws/game/{game_id}      - streaming move exchange
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

import chess
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from starlette.responses import Response

from .cache import cache
from .config import settings
from .mcts import MCTS
from .model_loader import model_holder

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


MOVES_TOTAL = Counter("bot_moves_total", "Moves produced", ["source"])
MOVE_LATENCY = Histogram("bot_move_latency_seconds", "Latency of /move calls")


class MoveRequest(BaseModel):
    fen: str = Field(..., description="Position in FEN notation")
    simulations: int = Field(default=settings.DEFAULT_SIMULATIONS, ge=1)
    use_cache: bool = True


class MoveResponse(BaseModel):
    move: str
    analysis: dict
    cached: bool


app = FastAPI(title=settings.APP_NAME, version=settings.VERSION)


@app.on_event("startup")
async def _startup():
    model_holder.maybe_reload()
    asyncio.create_task(_reload_loop())


async def _reload_loop():
    while True:
        await asyncio.sleep(settings.MODEL_RELOAD_SECONDS)
        try:
            model_holder.maybe_reload()
        except Exception as exc:
            logger.warning("Model reload check failed: %s", exc)


@app.get("/", include_in_schema=False)
def root():
    return {"service": settings.APP_NAME, "version": settings.VERSION}


@app.get("/api/v1/health")
def health():
    return {"status": "ok"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def _compute_move(fen: str, simulations: int, use_cache: bool) -> MoveResponse:
    simulations = min(simulations, settings.MAX_SIMULATIONS)

    try:
        board = chess.Board(fen)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid FEN: {exc}")

    if board.is_game_over():
        raise HTTPException(status_code=400, detail="Game already over")

    if use_cache:
        cached = cache.get(fen, simulations)
        if cached:
            MOVES_TOTAL.labels(source="cache").inc()
            return MoveResponse(move=cached, analysis={"cached": True}, cached=True)

    searcher = MCTS(model_holder.get(), model_holder.device)
    with MOVE_LATENCY.time():
        move, analysis = searcher.search(board, simulations)
    cache.set(fen, simulations, move.uci())
    MOVES_TOTAL.labels(source="mcts").inc()
    return MoveResponse(move=move.uci(), analysis=analysis, cached=False)


@app.post("/api/v1/move", response_model=MoveResponse)
async def post_move(req: MoveRequest):
    return await asyncio.to_thread(
        _compute_move, req.fen, req.simulations, req.use_cache
    )


@app.websocket("/ws/game/{game_id}")
async def ws_game(websocket: WebSocket, game_id: str):
    """Bidirectional move exchange.

    Client sends: {"fen": "...", "simulations": 400}
    Server sends: {"move": "e2e4", "analysis": {...}, "cached": false}
    """
    await websocket.accept()
    logger.info("WS game %s connected", game_id)
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                payload = json.loads(raw)
                req = MoveRequest(**payload)
            except Exception as exc:
                await websocket.send_text(json.dumps({"error": str(exc)}))
                continue
            try:
                resp = await asyncio.to_thread(
                    _compute_move, req.fen, req.simulations, req.use_cache
                )
                await websocket.send_text(resp.model_dump_json())
            except HTTPException as exc:
                await websocket.send_text(json.dumps({"error": exc.detail}))
    except WebSocketDisconnect:
        logger.info("WS game %s disconnected", game_id)
