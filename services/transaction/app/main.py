from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from payflow_shared.middleware import add_correlation_id_middleware

from app.api.health import router as health_router
from app.api.transfers import router as transfers_router
from app.config import settings

app = FastAPI(title="PayFlow Transaction")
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
app.include_router(transfers_router, prefix="/api/v1", tags=["transactions"])
