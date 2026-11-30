from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class TransferRequest(BaseModel):
    receiver_email: EmailStr
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    currency: Literal["INR"] = "INR"


class TransactionResponse(BaseModel):
    id: str
    kind: str
    sender_email: EmailStr | None
    receiver_email: EmailStr
    amount: Decimal
    currency: str
    status: str
    fraud_decision: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TransactionPage(BaseModel):
    items: list[TransactionResponse]
    page: int
    page_size: int
    total: int


class FraudEvaluationRequest(BaseModel):
    amount: Decimal
    currency: Literal["INR"]
    transfers_last_hour: int
    account_age_hours: Decimal


class FraudEvaluationResponse(BaseModel):
    decision: Literal["allow", "review", "block"]
    reason: str
