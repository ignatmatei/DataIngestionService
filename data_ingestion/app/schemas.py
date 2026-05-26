from datetime import datetime
from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class TimeControl(str, Enum):
    BULLET = "bullet"
    BLITZ = "blitz"
    RAPID = "rapid"
    CLASSICAL = "classical"


class IngestRequest(BaseModel):
    year: int = Field(..., ge=2013, le=2100, description="Database year (Lichess started 2013)")
    month: int = Field(..., ge=1, le=12)
    min_elo: int = Field(default=1500, ge=0, le=4000)
    max_elo: int = Field(default=2500, ge=0, le=4000)
    max_games: int = Field(default=10_000, ge=1, le=500_000)
    time_controls: Optional[List[TimeControl]] = None

    @field_validator("max_elo")
    @classmethod
    def max_elo_above_min(cls, v: int, info) -> int:
        if "min_elo" in info.data and v < info.data["min_elo"]:
            raise ValueError("max_elo must be >= min_elo")
        return v


class JobInfo(BaseModel):
    job_id: str
    status: JobStatus
    created_at: datetime
    updated_at: datetime
    games_processed: int = 0
    positions_extracted: int = 0
    error: Optional[str] = None
    output_file: Optional[str] = None


class DatasetInfo(BaseModel):
    filename: str
    size_bytes: int
    positions: int
    created_at: str
