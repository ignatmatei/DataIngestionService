from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Data Ingestion Service"
    VERSION: str = "1.0.0"

    LICHESS_DB_BASE_URL: str = "https://database.lichess.org/standard"

    DATA_DIR: Path = Path("data")
    RAW_DIR: Path = Path("data/raw")
    PROCESSED_DIR: Path = Path("data/processed")
    JOBS_DIR: Path = Path("data/jobs")

    MAX_GAMES_PER_JOB: int = 100_000
    DOWNLOAD_CHUNK_SIZE: int = 65_536

    class Config:
        env_file = ".env"


settings = Settings()
