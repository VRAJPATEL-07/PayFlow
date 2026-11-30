from decimal import Decimal
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    fraud_review_amount: Decimal = Decimal("25000.00")
    fraud_block_amount: Decimal = Decimal("100000.00")
    fraud_max_transfers_per_hour: int = 10
    fraud_new_account_hours: int = 24
    fraud_new_account_review_amount: Decimal = Decimal("5000.00")
    application_environment: str = "development"


settings = Settings()
