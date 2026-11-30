from fastapi import APIRouter

router = APIRouter()


@router.get("/healthz")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readiness_check() -> dict[str, str]:
    return {"status": "ready"}
