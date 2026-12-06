from fastapi import FastAPI
from payflow_shared.middleware import add_correlation_id_middleware

from app.api.evaluate import router as evaluate_router
from app.api.health import router as health_router

app = FastAPI(title="PayFlow Fraud")
add_correlation_id_middleware(app)
app.include_router(health_router)
app.include_router(evaluate_router, tags=["fraud"])
