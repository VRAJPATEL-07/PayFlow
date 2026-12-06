from app.config import settings
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_normal_transfer_is_allowed() -> None:
    response = client.post(
        "/internal/v1/fraud/evaluate",
        json={"amount": "100.00", "currency": "INR"},
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "allow"


def test_high_amount_requires_review() -> None:
    response = client.post(
        "/internal/v1/fraud/evaluate",
        json={"amount": str(settings.fraud_review_amount), "currency": "INR"},
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "review"


def test_amount_over_block_threshold_is_blocked() -> None:
    response = client.post(
        "/internal/v1/fraud/evaluate",
        json={"amount": str(settings.fraud_block_amount), "currency": "INR"},
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "block"


def test_excessive_transfer_frequency_is_blocked() -> None:
    response = client.post(
        "/internal/v1/fraud/evaluate",
        json={
            "amount": "100.00",
            "currency": "INR",
            "transfers_last_hour": settings.fraud_max_transfers_per_hour,
        },
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "block"


def test_large_transfer_from_new_account_requires_review() -> None:
    response = client.post(
        "/internal/v1/fraud/evaluate",
        json={
            "amount": str(settings.fraud_new_account_review_amount),
            "currency": "INR",
            "account_age_hours": settings.fraud_new_account_hours - 1,
        },
    )

    assert response.status_code == 200
    assert response.json()["decision"] == "review"


def test_non_positive_amount_is_rejected() -> None:
    response = client.post(
        "/internal/v1/fraud/evaluate",
        json={"amount": "0", "currency": "INR"},
    )

    assert response.status_code == 422


def test_correlation_id_is_returned() -> None:
    correlation_id = "6f3b3e50-e101-4c64-b9a2-14c41dbe3da6"

    response = client.get("/healthz", headers={"X-Correlation-ID": correlation_id})

    assert response.headers["X-Correlation-ID"] == correlation_id
