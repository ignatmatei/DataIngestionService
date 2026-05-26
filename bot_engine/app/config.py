from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Bot Engine"
    VERSION: str = "1.0.0"

    REDIS_URL: str = "redis://redis:6379/0"
    REDIS_CACHE_TTL: int = 7 * 24 * 3600  # 7 days

    MODEL_CHECKPOINT_PATH: str = "/models/latest.pt"
    MODEL_RELOAD_SECONDS: int = 300
    NUM_RES_BLOCKS: int = 6
    NUM_FILTERS: int = 64

    DEVICE: str = "cpu"

    # MCTS defaults; clients can override per-game
    DEFAULT_SIMULATIONS: int = 100
    MAX_SIMULATIONS: int = 6400
    C_PUCT: float = 1.4

    class Config:
        env_file = ".env"


settings = Settings()
