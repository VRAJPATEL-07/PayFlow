from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from payflow_shared.middleware import add_correlation_id_middleware

from app.api.auth import router as auth_router
from app.api.auth import users_router
from app.api.health import router as health_router
from app.api.wallet import router as wallet_router
from app.config import settings

app = FastAPI(title="PayFlow Auth & Wallet")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "Idempotency-Key",
        "X-Correlation-ID",
    ],
    expose_headers=["X-Correlation-ID"],
)
add_correlation_id_middleware(app)
app.include_router(health_router)
app.include_router(auth_router, prefix="/api/v1/auth", tags=["authentication"])
app.include_router(users_router, prefix="/api/v1", tags=["users"])
app.include_router(wallet_router, prefix="/api/v1", tags=["wallet"])
