from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Training Service"
    VERSION: str = "1.0.0"

    DATA_INGESTION_URL: str = "http://data-ingestion:8000"

    DATA_DIR: Path = Path("/data")
    CHECKPOINT_DIR: Path = Path("/data/checkpoints")
    JOBS_DIR: Path = Path("/data/jobs")

    MLFLOW_TRACKING_URI: str = "http://mlflow:5000"
    MLFLOW_EXPERIMENT: str = "ml-chess"

    MINIO_ENDPOINT: str = "http://minio:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "models"

    DEVICE: str = "cpu"
    BATCH_SIZE: int = 256
    LEARNING_RATE: float = 1e-3
    VALUE_LOSS_WEIGHT: float = 1.0
    POLICY_LOSS_WEIGHT: float = 1.0

    NUM_RES_BLOCKS: int = 6
    NUM_FILTERS: int = 64

    class Config:
        env_file = ".env"


settings = Settings()
