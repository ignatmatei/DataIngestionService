import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, BackgroundTasks, HTTPException

from ..core.config import settings
from ..schemas import DatasetInfo, IngestRequest, JobInfo, JobStatus
from ..services.downloader import download_lichess_pgn
from ..services.parser import parse_bz2_pgn_file
from ..services.storage import storage

logger = logging.getLogger(__name__)
router = APIRouter()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def _run_ingestion(job_id: str, req: IngestRequest) -> None:
    job = storage.load_job(job_id)
    job["status"] = JobStatus.RUNNING
    job["updated_at"] = _now()
    storage.save_job(job_id, job)

    try:
        raw_path = await download_lichess_pgn(req.year, req.month)

        output_name = (
            f"lichess_{req.year}_{req.month:02d}"
            f"_elo{req.min_elo}-{req.max_elo}"
            f"_n{req.max_games}.jsonl"
        )
        output_path = settings.PROCESSED_DIR / output_name

        tc_values = [tc.value for tc in req.time_controls] if req.time_controls else None

        def _progress(games: int, positions: int) -> None:
            job["games_processed"] = games
            job["positions_extracted"] = positions
            job["updated_at"] = _now()
            storage.save_job(job_id, job)

        result = await asyncio.to_thread(
            parse_bz2_pgn_file,
            filepath=raw_path,
            output_path=output_path,
            min_elo=req.min_elo,
            max_elo=req.max_elo,
            max_games=req.max_games,
            time_controls=tc_values,
            progress_callback=_progress,
        )

        job["status"] = JobStatus.COMPLETED
        job["games_processed"] = result["games_processed"]
        job["positions_extracted"] = result["positions_extracted"]
        job["output_file"] = result["output_file"]
        job["updated_at"] = _now()
        storage.save_job(job_id, job)

    except Exception as exc:
        logger.exception("Ingestion job %s failed", job_id)
        job["status"] = JobStatus.FAILED
        job["error"] = str(exc)
        job["updated_at"] = _now()
        storage.save_job(job_id, job)


@router.post("/ingest", response_model=JobInfo, status_code=202)
async def start_ingestion(req: IngestRequest, background_tasks: BackgroundTasks):
    """Trigger an asynchronous ingestion job for one monthly Lichess database."""
    job_id = str(uuid.uuid4())
    now = _now()
    job = {
        "job_id": job_id,
        "status": JobStatus.PENDING,
        "created_at": now,
        "updated_at": now,
        "games_processed": 0,
        "positions_extracted": 0,
        "error": None,
        "output_file": None,
    }
    storage.save_job(job_id, job)
    background_tasks.add_task(_run_ingestion, job_id, req)
    return JobInfo(**job)


@router.get("/ingest/{job_id}", response_model=JobInfo)
async def get_job(job_id: str):
    """Return current status of an ingestion job."""
    job = storage.load_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobInfo(**job)


@router.get("/jobs", response_model=List[JobInfo])
async def list_jobs():
    """List all ingestion jobs, newest first."""
    return [JobInfo(**j) for j in storage.list_jobs()]


@router.get("/datasets", response_model=List[DatasetInfo])
async def list_datasets():
    """List processed JSONL datasets available for the Training Service."""
    return storage.list_datasets()


@router.get("/health")
async def health():
    return {"status": "ok", "service": settings.APP_NAME, "version": settings.VERSION}
