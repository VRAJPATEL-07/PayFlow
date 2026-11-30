from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from payflow_shared.models import AuditRecord, User, Wallet
from payflow_shared.security import create_access_token, hash_password, verify_password
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.dependencies import CurrentUser
from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter()
users_router = APIRouter()


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    request_data: RegisterRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    email = str(request_data.email).lower()
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        full_name=request_data.full_name,
        email=email,
        password_hash=hash_password(request_data.password),
    )
    db.add(user)
    try:
        db.flush()
        db.add(Wallet(user_id=user.id, currency="INR"))
        db.add(
            AuditRecord(
                actor_user_id=user.id,
                action="account_registered",
                correlation_id=request.state.correlation_id,
                details={},
            )
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        ) from None
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    credentials: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    email = str(credentials.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if (
        user is None
        or user.status != "active"
        or not verify_password(
            credentials.password,
            user.password_hash if user is not None else "",
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return TokenResponse(
        access_token=create_access_token(
            user.id,
            settings.jwt_secret_key,
            settings.jwt_expiration_minutes,
        ),
        expires_in=settings.jwt_expiration_minutes * 60,
        user=UserResponse.model_validate(user),
    )


@users_router.get("/users/me", response_model=UserResponse)
def get_current_user_profile_v1(user: CurrentUser) -> User:
    return user
