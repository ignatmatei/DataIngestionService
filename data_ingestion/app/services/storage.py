import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from ..core.config import settings


class StorageService:
    """Thin file-based persistence for job state and dataset metadata."""

    def __init__(self) -> None:
        for d in (settings.RAW_DIR, settings.PROCESSED_DIR, settings.JOBS_DIR):
            d.mkdir(parents=True, exist_ok=True)

    # --- Jobs ---

    def save_job(self, job_id: str, data: Dict) -> None:
        path = settings.JOBS_DIR / f"{job_id}.json"
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, default=str)

    def load_job(self, job_id: str) -> Optional[Dict]:
        path = settings.JOBS_DIR / f"{job_id}.json"
        if not path.exists():
            return None
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def list_jobs(self) -> List[Dict]:
        jobs = []
        for p in settings.JOBS_DIR.glob("*.json"):
            with open(p, encoding="utf-8") as fh:
                jobs.append(json.load(fh))
        return sorted(jobs, key=lambda j: j.get("created_at", ""), reverse=True)

    # --- Datasets ---

    def list_datasets(self) -> List[Dict]:
        datasets = []
        for f in sorted(settings.PROCESSED_DIR.glob("*.jsonl")):
            stat = f.stat()
            with open(f, encoding="utf-8") as fh:
                positions = sum(1 for _ in fh)
            datasets.append({
                "filename": f.name,
                "size_bytes": stat.st_size,
                "positions": positions,
                "created_at": datetime.fromtimestamp(stat.st_ctime).isoformat(),
            })
        return datasets


storage = StorageService()
