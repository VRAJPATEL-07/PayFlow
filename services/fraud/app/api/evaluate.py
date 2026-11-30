from fastapi import APIRouter

from app.config import settings
from app.schemas import FraudEvaluationRequest, FraudEvaluationResponse

router = APIRouter()


@router.post(
    "/internal/v1/fraud/evaluate",
    response_model=FraudEvaluationResponse,
)
def evaluate_transfer(
    transfer: FraudEvaluationRequest,
) -> FraudEvaluationResponse:
    if transfer.amount >= settings.fraud_block_amount:
        return FraudEvaluationResponse(
            decision="block",
            reason="Transfer amount exceeds the blocking threshold",
        )
    if transfer.transfers_last_hour >= settings.fraud_max_transfers_per_hour:
        return FraudEvaluationResponse(
            decision="block",
            reason="Transfer frequency exceeds the hourly limit",
        )
    if transfer.amount >= settings.fraud_review_amount:
        return FraudEvaluationResponse(
            decision="review",
            reason="Transfer amount requires manual review",
        )
    if (
        transfer.account_age_hours < settings.fraud_new_account_hours
        and transfer.amount >= settings.fraud_new_account_review_amount
    ):
        return FraudEvaluationResponse(
            decision="review",
            reason="Transfer from a new account requires manual review",
        )
    return FraudEvaluationResponse(decision="allow", reason="No risk rules triggered")
