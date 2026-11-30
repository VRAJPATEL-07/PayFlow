from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://localhost:5432/payflow"
    jwt_secret_key: str = Field(min_length=32)
    fraud_service_url: str = "http://localhost:8002"
    fraud_timeout_seconds: float = Field(default=3.0, gt=0)
    cors_origins: str = "http://localhost:5173"
    application_environment: str = "development"

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip() for origin in self.cors_origins.split(",") if origin.strip()
        ]


settings = Settings()
