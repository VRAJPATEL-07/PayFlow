from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class FraudEvaluationRequest(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: Literal["INR"] = "INR"
    transfers_last_hour: int = Field(default=0, ge=0)
    account_age_hours: Decimal = Field(default=Decimal(999999), ge=0)


class FraudEvaluationResponse(BaseModel):
    decision: Literal["allow", "review", "block"]
    reason: str
