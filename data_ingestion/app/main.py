import logging

from fastapi import FastAPI

from .api.routes import router
from .core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description=(
        "Downloads and parses compressed PGN databases from Lichess, "
        "extracts (FEN, move, result) positions, and stores them as JSONL "
        "for consumption by the ML-chess Training Service."
    ),
)

app.include_router(router, prefix="/api/v1")


@app.get("/", include_in_schema=False)
async def root():
    return {"service": settings.APP_NAME, "version": settings.VERSION, "docs": "/docs"}
