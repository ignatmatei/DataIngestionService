"""Pydantic request/response models."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class RegisterRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=6, max_length=128)


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    elo: int
    created_at: datetime


class GameCreateRequest(BaseModel):
    difficulty: int = Field(default=100, ge=1, le=10000,
                            description="MCTS simulations the bot uses per move")
    user_color: str = Field(default="white", pattern="^(white|black)$")


class GameOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    user_color: str
    difficulty: int
    result: Optional[str] = None
    pgn: str
    final_fen: Optional[str] = None
    started_at: datetime
    finished_at: Optional[datetime] = None


class GameFinishRequest(BaseModel):
    result: str = Field(..., pattern="^(win|loss|draw)$")
    pgn: str = ""
    final_fen: Optional[str] = None


class StatsResponse(BaseModel):
    user_id: int
    wins: int
    losses: int
    draws: int
    elo: int


class MoveRequest(BaseModel):
    fen: str
    simulations: int = Field(default=100, ge=1, le=10000)


class MoveResponse(BaseModel):
    move: str
    analysis: dict
    cached: bool
