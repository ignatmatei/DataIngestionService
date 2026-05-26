from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "API Gateway"
    VERSION: str = "1.0.0"

    POSTGRES_HOST: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "mlchess"
    POSTGRES_PASSWORD: str = "mlchess"
    POSTGRES_DB: str = "mlchess"

    REDIS_URL: str = "redis://redis:6379/1"

    BOT_ENGINE_URL: str = "http://bot-engine:8000"
    BOT_ENGINE_WS_URL: str = "ws://bot-engine:8000"

    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 24

    CORS_ORIGINS: str = "*"

    RATE_LIMIT_AUTHED: str = "60/minute"
    RATE_LIMIT_ANON: str = "10/minute"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    class Config:
        env_file = ".env"


settings = Settings()
