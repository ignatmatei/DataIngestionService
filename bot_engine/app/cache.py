"""Redis cache for (fen, simulations) → move strings."""
from __future__ import annotations

import logging
from typing import Optional

import redis

from .config import settings

logger = logging.getLogger(__name__)


class MoveCache:
    def __init__(self) -> None:
        self._client: Optional[redis.Redis] = None

    def _conn(self) -> Optional[redis.Redis]:
        if self._client is None:
            try:
                self._client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)
                self._client.ping()
            except Exception as exc:
                logger.warning("Redis unreachable, caching disabled: %s", exc)
                self._client = None
        return self._client

    def _key(self, fen: str, simulations: int) -> str:
        return f"mcts:{simulations}:{fen}"

    def get(self, fen: str, simulations: int) -> Optional[str]:
        conn = self._conn()
        if conn is None:
            return None
        try:
            return conn.get(self._key(fen, simulations))
        except Exception:
            return None

    def set(self, fen: str, simulations: int, move_uci: str) -> None:
        conn = self._conn()
        if conn is None:
            return
        try:
            conn.set(self._key(fen, simulations), move_uci, ex=settings.REDIS_CACHE_TTL)
        except Exception:
            pass


cache = MoveCache()
