"""HTTP + WebSocket client for the Bot Engine."""
from __future__ import annotations

import json
import logging
from typing import Optional

import httpx
import websockets

from .config import settings

logger = logging.getLogger(__name__)


async def request_move(fen: str, simulations: int) -> dict:
    url = f"{settings.BOT_ENGINE_URL}/api/v1/move"
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(url, json={"fen": fen, "simulations": simulations})
        r.raise_for_status()
        return r.json()


async def proxy_websocket(client_ws, game_id: str):
    """Bridge client_ws <-> bot-engine WS. Pass-through both directions."""
    upstream_url = f"{settings.BOT_ENGINE_WS_URL}/ws/game/{game_id}"
    try:
        async with websockets.connect(upstream_url) as upstream:
            async def forward_to_upstream():
                while True:
                    msg = await client_ws.receive_text()
                    await upstream.send(msg)

            async def forward_to_client():
                async for msg in upstream:
                    await client_ws.send_text(msg)

            import asyncio
            await asyncio.gather(
                forward_to_upstream(),
                forward_to_client(),
                return_exceptions=True,
            )
    except Exception as exc:
        logger.warning("WS proxy error for game %s: %s", game_id, exc)
