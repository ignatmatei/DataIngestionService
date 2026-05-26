from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..bot_client import request_move
from ..db import get_db
from ..models import Game, User
from ..schemas import (
    GameCreateRequest,
    GameFinishRequest,
    GameOut,
    MoveRequest,
    MoveResponse,
    StatsResponse,
)
from ..security import get_current_user

router = APIRouter(prefix="/api/v1", tags=["games"])


@router.post("/games", response_model=GameOut, status_code=201)
def create_game(
    req: GameCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    game = Game(
        user_id=user.id,
        difficulty=req.difficulty,
        user_color=req.user_color,
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    return game


@router.get("/games", response_model=List[GameOut])
def list_games(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    games = (
        db.query(Game)
        .filter(Game.user_id == user.id)
        .order_by(Game.started_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )
    return games


@router.get("/games/{game_id}", response_model=GameOut)
def get_game(game_id: int, db: Session = Depends(get_db),
             user: User = Depends(get_current_user)):
    game = db.query(Game).filter(Game.id == game_id, Game.user_id == user.id).first()
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    return game


@router.post("/games/{game_id}/finish", response_model=GameOut)
def finish_game(
    game_id: int,
    req: GameFinishRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    game = db.query(Game).filter(Game.id == game_id, Game.user_id == user.id).first()
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    if game.result is not None:
        raise HTTPException(status_code=409, detail="Game already finished")
    game.result = req.result
    game.pgn = req.pgn
    game.final_fen = req.final_fen
    game.finished_at = datetime.now(timezone.utc)
    # Simple Elo step: +20 win, -20 loss, +0 draw.
    delta = {"win": 20, "loss": -20, "draw": 0}[req.result]
    user.elo = max(100, user.elo + delta)
    db.commit()
    db.refresh(game)
    return game


@router.post("/games/{game_id}/move", response_model=MoveResponse)
async def request_bot_move(
    game_id: int,
    req: MoveRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Synchronous move request; the gateway forwards to the Bot Engine."""
    game = db.query(Game).filter(Game.id == game_id, Game.user_id == user.id).first()
    if not game:
        raise HTTPException(status_code=404, detail="Game not found")
    sims = req.simulations or game.difficulty
    payload = await request_move(req.fen, sims)
    return MoveResponse(**payload)


@router.get("/users/{user_id}/stats", response_model=StatsResponse)
def user_stats(user_id: int, db: Session = Depends(get_db),
               current: User = Depends(get_current_user)):
    if user_id != current.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    games = db.query(Game).filter(Game.user_id == user_id,
                                  Game.result.isnot(None)).all()
    wins = sum(1 for g in games if g.result == "win")
    losses = sum(1 for g in games if g.result == "loss")
    draws = sum(1 for g in games if g.result == "draw")
    return StatsResponse(user_id=user_id, wins=wins, losses=losses,
                         draws=draws, elo=current.elo)
