from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from payflow_shared.models import (
    AuditRecord,
    LedgerEntry,
    TransactionRecord,
    Wallet,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser
from app.schemas import TopUpRequest, TopUpResponse, WalletResponse

router = APIRouter()


@router.get("/wallet", response_model=WalletResponse)
def get_wallet(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
    if wallet is None:
        raise HTTPException(status_code=404, detail="Wallet not found")
    return wallet


@router.post("/wallet/topups", response_model=TopUpResponse)
def top_up_wallet(
    body: TopUpRequest,
    request: Request,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[
        str,
        Header(alias="Idempotency-Key", min_length=1, max_length=128),
    ],
) -> TopUpResponse:
    idempotency_key = idempotency_key.strip()
    if not idempotency_key:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Idempotency-Key cannot be blank",
        )
    amount = body.amount.quantize(Decimal("0.01"))
    request_hash = f"top_up:{amount}:{body.currency}"
    existing = db.scalar(
        select(TransactionRecord).where(
            TransactionRecord.actor_user_id == user.id,
            TransactionRecord.idempotency_key == idempotency_key,
        )
    )
    if existing is not None:
        if existing.request_hash != request_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency key was already used for a different request",
            )
        wallet = db.get(Wallet, existing.receiver_wallet_id)
        if wallet is None:
            raise HTTPException(status_code=500, detail="Wallet not found")
        return TopUpResponse(
            transaction_id=existing.id,
            status=existing.status,
            amount=existing.amount,
            currency=existing.currency,
            balance=wallet.balance,
        )

    wallet = db.scalar(
        select(Wallet).where(Wallet.user_id == user.id).with_for_update()
    )
    if wallet is None:
        raise HTTPException(status_code=404, detail="Wallet not found")

    transaction = TransactionRecord(
        kind="top_up",
        actor_user_id=user.id,
        sender_wallet_id=None,
        receiver_wallet_id=wallet.id,
        amount=amount,
        currency=body.currency,
        status="completed",
        idempotency_key=idempotency_key,
        request_hash=request_hash,
        correlation_id=request.state.correlation_id,
    )
    wallet.balance += amount
    db.add(transaction)
    try:
        db.flush()
        db.add_all(
            [
                LedgerEntry(
                    transaction_id=transaction.id,
                    wallet_id=None,
                    account="system",
                    direction="debit",
                    amount=amount,
                ),
                LedgerEntry(
                    transaction_id=transaction.id,
                    wallet_id=wallet.id,
                    account="wallet",
                    direction="credit",
                    amount=amount,
                ),
                AuditRecord(
                    actor_user_id=user.id,
                    action="wallet_topped_up",
                    transaction_id=transaction.id,
                    correlation_id=request.state.correlation_id,
                    details={"amount": str(amount), "currency": body.currency},
                ),
            ]
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(TransactionRecord).where(
                TransactionRecord.actor_user_id == user.id,
                TransactionRecord.idempotency_key == idempotency_key,
            )
        )
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Top-up could not be completed",
            ) from None
        if existing.request_hash != request_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Idempotency key was already used for a different request",
            ) from None
        wallet = db.get(Wallet, existing.receiver_wallet_id)
        if wallet is None:
            raise HTTPException(status_code=500, detail="Wallet not found")
        return TopUpResponse(
            transaction_id=existing.id,
            status=existing.status,
            amount=existing.amount,
            currency=existing.currency,
            balance=wallet.balance,
        )

    return TopUpResponse(
        transaction_id=transaction.id,
        status=transaction.status,
        amount=amount,
        currency=body.currency,
        balance=wallet.balance,
    )
