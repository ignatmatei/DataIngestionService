import logging
from pathlib import Path

import httpx

from ..core.config import settings

logger = logging.getLogger(__name__)


def _lichess_pgn_url(year: int, month: int) -> str:
    return f"{settings.LICHESS_DB_BASE_URL}/lichess_db_standard_rated_{year}-{month:02d}.pgn.bz2"


def _dest_path(year: int, month: int) -> Path:
    return settings.RAW_DIR / f"lichess_db_{year}_{month:02d}.pgn.bz2"


async def download_lichess_pgn(
    year: int,
    month: int,
    progress_callback=None,
) -> Path:
    """Stream a monthly Lichess PGN bz2 file to disk, skipping if already present."""
    dest = _dest_path(year, month)
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        logger.info("Raw file already cached: %s", dest)
        return dest

    url = _lichess_pgn_url(year, month)
    logger.info("Downloading %s -> %s", url, dest)

    tmp = dest.with_suffix(".tmp")
    bytes_written = 0

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=None) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                with open(tmp, "wb") as fh:
                    async for chunk in response.aiter_bytes(settings.DOWNLOAD_CHUNK_SIZE):
                        fh.write(chunk)
                        bytes_written += len(chunk)
                        if progress_callback:
                            progress_callback(bytes_written)

        tmp.rename(dest)
        logger.info("Download complete: %s (%.1f MB)", dest, bytes_written / 1_048_576)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise

    return dest
