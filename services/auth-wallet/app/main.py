import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from payflow_shared.middleware import add_correlation_id_middleware
from sqlalchemy.exc import OperationalError

from app.api.auth import router as auth_router
from app.api.auth import users_router
from app.api.health import router as health_router
from app.api.wallet import router as wallet_router
from app.config import settings

app = FastAPI(title="PayFlow Auth & Wallet")
logger = logging.getLogger(__name__)


@app.exception_handler(OperationalError)
async def database_unavailable_handler(
    _request: Request,
    error: OperationalError,
) -> JSONResponse:
    logger.warning("Database operation failed (%s)", type(error).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": "Database unavailable"},
    )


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
