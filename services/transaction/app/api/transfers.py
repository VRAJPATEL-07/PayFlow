import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

import httpx
from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from payflow_shared.models import (
    AuditRecord,
    LedgerEntry,
    TransactionRecord,
    User,
    Wallet,
)
from pydantic import ValidationError
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import CurrentUser
from app.schemas import (
    FraudEvaluationRequest,
    FraudEvaluationResponse,
    TransactionPage,
    TransactionResponse,
    TransferRequest,
)

router = APIRouter()


def _request_fingerprint(receiver_email: str, amount: Decimal, currency: str) -> str:
    payload = json.dumps(
        {
            "receiver_email": receiver_email.lower(),
            "amount": str(amount.quantize(Decimal("0.01"))),
            "currency": currency,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _account_age_hours(created_at: datetime) -> Decimal:
    if created_at.tzinfo is None:
        created_at = created_at.replace(tzinfo=UTC)
    age = datetime.now(UTC) - created_at
    return Decimal(str(max(age.total_seconds() / 3600, 0))).quantize(Decimal("0.01"))


def _evaluate_fraud(
    body: FraudEvaluationRequest,
    correlation_id: str,
) -> FraudEvaluationResponse:
    try:
        response = httpx.post(
            f"{settings.fraud_service_url.rstrip('/')}/internal/v1/fraud/evaluate",
            json=body.model_dump(mode="json"),
            headers={"X-Correlation-ID": correlation_id},
            timeout=settings.fraud_timeout_seconds,
        )
        response.raise_for_status()
        return FraudEvaluationResponse.model_validate(response.json())
    except (httpx.HTTPError, ValidationError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Fraud evaluation service unavailable",
        ) from None


def _transaction_response(
    record: TransactionRecord,
    db: Session,
) -> TransactionResponse:
    sender_email: str | None = None
    if record.sender_wallet_id is not None:
        sender_email = db.scalar(
            select(User.email)
            .join(Wallet, Wallet.user_id == User.id)
            .where(Wallet.id == record.sender_wallet_id)
        )
    receiver_email = db.scalar(
        select(User.email)
        .join(Wallet, Wallet.user_id == User.id)
        .where(Wallet.id == record.receiver_wallet_id)
    )
    if receiver_email is None:
        raise HTTPException(status_code=500, detail="Transaction recipient unavailable")
    return TransactionResponse(
        id=record.id,
        kind=record.kind,
        sender_email=sender_email,
        receiver_email=receiver_email,
        amount=record.amount,
        currency=record.currency,
        status=record.status,
        fraud_decision=record.fraud_decision,
        created_at=record.created_at,
    )


def _response_for_existing(
    record: TransactionRecord,
    expected_hash: str,
    db: Session,
    response: Response,
) -> TransactionResponse:
    if record.request_hash != expected_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency key was already used for a different request",
        )
    if record.status == "blocked":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Transfer blocked", "transaction_id": record.id},
        )
    if record.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Insufficient wallet balance",
        )
    if record.status == "review":
        response.status_code = status.HTTP_202_ACCEPTED
    return _transaction_response(record, db)


def _existing_transfer_response(
    actor_user_id: str,
    idempotency_key: str,
    request_hash: str,
    db: Session,
    response: Response,
) -> TransactionResponse | None:
    record = db.scalar(
        select(TransactionRecord).where(
            TransactionRecord.actor_user_id == actor_user_id,
            TransactionRecord.idempotency_key == idempotency_key,
        )
    )
    if record is None:
        return None
    if record.kind != "transfer":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency key was already used for another operation",
        )
    return _response_for_existing(record, request_hash, db, response)


@router.post(
    "/transfers",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_transfer(
    body: TransferRequest,
    request: Request,
    response: Response,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=128),
    ],
) -> TransactionResponse:
    idempotency_key = idempotency_key.strip()
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key cannot be blank",
        )
    receiver_email = str(body.receiver_email).lower()
    request_hash = _request_fingerprint(receiver_email, body.amount, body.currency)
    existing_response = _existing_transfer_response(
        user.id,
        idempotency_key,
        request_hash,
        db,
        response,
    )
    if existing_response is not None:
        return existing_response

    sender_wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    if sender_wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found"
        )
    receiver_user = db.scalar(select(User).where(User.email == receiver_email))
    if receiver_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Recipient not found"
        )
    if receiver_user.id == user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You cannot transfer money to yourself",
        )
    receiver_wallet = db.scalar(
        select(Wallet).where(Wallet.user_id == receiver_user.id)
    )
    if receiver_wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Recipient wallet not found"
        )

    wallet_ids = sorted([sender_wallet.id, receiver_wallet.id])
    locked_wallets = db.scalars(
        select(Wallet)
        .where(Wallet.id.in_(wallet_ids))
        .order_by(Wallet.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    locked_by_id = {wallet.id: wallet for wallet in locked_wallets}
    sender_wallet = locked_by_id.get(sender_wallet.id)
    receiver_wallet = locked_by_id.get(receiver_wallet.id)
    if sender_wallet is None or receiver_wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found"
        )

    existing_response = _existing_transfer_response(
        user.id,
        idempotency_key,
        request_hash,
        db,
        response,
    )
    if existing_response is not None:
        return existing_response

    recent_cutoff = datetime.now(UTC) - timedelta(hours=1)
    recent_transfers = db.scalar(
        select(func.count(TransactionRecord.id)).where(
            TransactionRecord.sender_wallet_id == sender_wallet.id,
            TransactionRecord.kind == "transfer",
            TransactionRecord.created_at >= recent_cutoff,
        )
    )
    fraud_result = _evaluate_fraud(
        FraudEvaluationRequest(
            amount=body.amount,
            currency=body.currency,
            transfers_last_hour=recent_transfers or 0,
            account_age_hours=_account_age_hours(user.created_at),
        ),
        request.state.correlation_id,
    )

    transfer_status = {
        "allow": "completed",
        "review": "review",
        "block": "blocked",
    }[fraud_result.decision]
    if fraud_result.decision != "block" and sender_wallet.balance < body.amount:
        transfer_status = "failed"
    transaction = TransactionRecord(
        kind="transfer",
        actor_user_id=user.id,
        sender_wallet_id=sender_wallet.id,
        receiver_wallet_id=receiver_wallet.id,
        amount=body.amount.quantize(Decimal("0.01")),
        currency=body.currency,
        status=transfer_status,
        fraud_decision=fraud_result.decision,
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        correlation_id=request.state.correlation_id,
    )
    db.add(transaction)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing_response = _existing_transfer_response(
            user.id,
            idempotency_key,
            request_hash,
            db,
            response,
        )
        if existing_response is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Transfer could not be completed",
            ) from None
        return existing_response

    if transaction.status == "failed":
        db.add(
            AuditRecord(
                actor_user_id=user.id,
                action="transfer_failed_insufficient_funds",
                transaction_id=transaction.id,
                correlation_id=request.state.correlation_id,
                details={
                    "amount": str(transaction.amount),
                    "currency": body.currency,
                },
            )
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Insufficient wallet balance",
        )

    if fraud_result.decision == "allow":
        amount = transaction.amount
        sender_wallet.balance -= amount
        receiver_wallet.balance += amount
        db.add_all(
            [
                LedgerEntry(
                    transaction_id=transaction.id,
                    wallet_id=sender_wallet.id,
                    account="wallet",
                    direction="debit",
                    amount=amount,
                ),
                LedgerEntry(
                    transaction_id=transaction.id,
                    wallet_id=receiver_wallet.id,
                    account="wallet",
                    direction="credit",
                    amount=amount,
                ),
            ]
        )
    db.add(
        AuditRecord(
            actor_user_id=user.id,
            action=f"transfer_{transfer_status}",
            transaction_id=transaction.id,
            correlation_id=request.state.correlation_id,
            details={
                "amount": str(transaction.amount),
                "currency": transaction.currency,
                "fraud_decision": fraud_result.decision,
                "reason": fraud_result.reason,
            },
        )
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing_response = _existing_transfer_response(
            user.id,
            idempotency_key,
            request_hash,
            db,
            response,
        )
        if existing_response is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Transfer could not be completed",
            ) from None
        return existing_response

    if fraud_result.decision == "block":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"message": "Transfer blocked", "transaction_id": transaction.id},
        )
    if fraud_result.decision == "review":
        response.status_code = status.HTTP_202_ACCEPTED

    return TransactionResponse(
        id=transaction.id,
        kind=transaction.kind,
        sender_email=user.email,
        receiver_email=receiver_email,
        amount=transaction.amount,
        currency=transaction.currency,
        status=transaction.status,
        fraud_decision=transaction.fraud_decision,
        created_at=transaction.created_at,
    )


@router.get("/transactions", response_model=TransactionPage)
def list_transactions(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    transaction_status: Annotated[
        Literal["completed", "review", "blocked", "failed"] | None,
        Query(alias="status"),
    ] = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> TransactionPage:
    wallet_id = db.scalar(select(Wallet.id).where(Wallet.user_id == user.id))
    if wallet_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found"
        )

    conditions = or_(
        TransactionRecord.sender_wallet_id == wallet_id,
        TransactionRecord.receiver_wallet_id == wallet_id,
    )
    statement = select(TransactionRecord).where(conditions)
    if transaction_status is not None:
        statement = statement.where(TransactionRecord.status == transaction_status)
    if start_date is not None:
        statement = statement.where(TransactionRecord.created_at >= start_date)
    if end_date is not None:
        statement = statement.where(TransactionRecord.created_at <= end_date)

    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    records = db.scalars(
        statement.order_by(TransactionRecord.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return TransactionPage(
        items=[_transaction_response(record, db) for record in records],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.get("/transactions/{transaction_id}", response_model=TransactionResponse)
def get_transaction(
    transaction_id: str,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> TransactionResponse:
    record = db.get(TransactionRecord, transaction_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    wallet_id = db.scalar(select(Wallet.id).where(Wallet.user_id == user.id))
    if wallet_id is None or wallet_id not in {
        record.sender_wallet_id,
        record.receiver_wallet_id,
    }:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    return _transaction_response(record, db)
