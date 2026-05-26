"""FastAPI control plane for the Training Service."""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
from pydantic import BaseModel, Field
from starlette.responses import Response

from .config import settings
from .trainer import run_training_job

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


# ----- Prometheus metrics -----
JOBS_STARTED = Counter("training_jobs_started_total", "Training jobs started")
JOBS_COMPLETED = Counter("training_jobs_completed_total", "Training jobs completed")
JOBS_FAILED = Counter("training_jobs_failed_total", "Training jobs failed")
POSITIONS_SEEN = Counter("training_positions_total", "Positions consumed across jobs")
LAST_POLICY_ACC = Gauge("training_last_policy_accuracy", "Policy accuracy of last completed job")


# ----- Pydantic models -----
class TrainRequest(BaseModel):
    datasets: List[str] = Field(..., description="JSONL filenames produced by data-ingestion")
    epochs: int = Field(default=1, ge=1, le=20)
    max_steps: Optional[int] = Field(default=None, ge=1)


class JobInfo(BaseModel):
    job_id: str
    status: str
    created_at: str
    updated_at: str
    metrics: dict = {}
    error: Optional[str] = None


# ----- Job persistence (file-based, simple) -----
def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _job_path(job_id: str) -> Path:
    return settings.JOBS_DIR / f"{job_id}.json"


def _save_job(job: dict) -> None:
    settings.JOBS_DIR.mkdir(parents=True, exist_ok=True)
    _job_path(job["job_id"]).write_text(json.dumps(job, default=str))


def _load_job(job_id: str) -> Optional[dict]:
    p = _job_path(job_id)
    if not p.exists():
        return None
    return json.loads(p.read_text())


def _resolve_datasets(names: List[str]) -> List[Path]:
    paths: List[Path] = []
    for name in names:
        candidate = settings.DATA_DIR / "processed" / name
        if not candidate.exists():
            raise FileNotFoundError(f"Dataset not found: {candidate}")
        paths.append(candidate)
    return paths


# ----- Job worker -----
async def _run_job(job_id: str, req: TrainRequest) -> None:
    job = _load_job(job_id) or {}
    job["status"] = "running"
    job["updated_at"] = _now()
    _save_job(job)

    def progress(metrics: dict) -> None:
        job["metrics"] = metrics
        job["updated_at"] = _now()
        _save_job(job)
        if "samples" in metrics:
            POSITIONS_SEEN.inc(metrics["samples"] - job.get("_last_samples", 0))
            job["_last_samples"] = metrics["samples"]

    try:
        files = _resolve_datasets(req.datasets)
        result = await asyncio.to_thread(
            run_training_job,
            dataset_files=files,
            epochs=req.epochs,
            max_steps=req.max_steps,
            job_id=job_id,
            progress_cb=progress,
        )
        job["status"] = "completed"
        job["metrics"] = result
        job["updated_at"] = _now()
        LAST_POLICY_ACC.set(result.get("policy_accuracy", 0))
        JOBS_COMPLETED.inc()
        _save_job(job)
    except Exception as exc:
        logger.exception("Training job %s failed", job_id)
        job["status"] = "failed"
        job["error"] = str(exc)
        job["updated_at"] = _now()
        JOBS_FAILED.inc()
        _save_job(job)


# ----- App -----
app = FastAPI(title=settings.APP_NAME, version=settings.VERSION)


@app.on_event("startup")
def _on_startup() -> None:
    settings.JOBS_DIR.mkdir(parents=True, exist_ok=True)
    settings.CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)


@app.get("/", include_in_schema=False)
def root():
    return {"service": settings.APP_NAME, "version": settings.VERSION, "docs": "/docs"}


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": settings.APP_NAME}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/api/v1/train", response_model=JobInfo, status_code=202)
def start_training(req: TrainRequest, background_tasks: BackgroundTasks):
    job_id = str(uuid.uuid4())
    now = _now()
    job = {
        "job_id": job_id,
        "status": "pending",
        "created_at": now,
        "updated_at": now,
        "metrics": {},
        "error": None,
        "request": req.model_dump(),
    }
    _save_job(job)
    JOBS_STARTED.inc()
    background_tasks.add_task(_run_job, job_id, req)
    return JobInfo(**job)


@app.get("/api/v1/train/{job_id}", response_model=JobInfo)
def get_job(job_id: str):
    job = _load_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobInfo(**job)


@app.get("/api/v1/jobs", response_model=List[JobInfo])
def list_jobs():
    jobs = []
    for p in settings.JOBS_DIR.glob("*.json"):
        try:
            jobs.append(JobInfo(**json.loads(p.read_text())))
        except Exception:
            continue
    return sorted(jobs, key=lambda j: j.created_at, reverse=True)
