from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal

from fastapi.testclient import TestClient
from payflow_shared.models import LedgerEntry, User, Wallet
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker


@contextmanager
def open_test_session(database: sessionmaker[Session]) -> Iterator[Session]:
    with database() as db:
        yield db


def test_registration_creates_user_wallet_and_password_hash(
    client: TestClient,
    database: sessionmaker[Session],
) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Asha Patel",
            "email": "asha@example.com",
            "password": "secure-password-123",
        },
    )

    assert response.status_code == 201
    assert "password_hash" not in response.json()

    with open_test_session(database) as db:
        user = db.scalar(select(User).where(User.email == "asha@example.com"))
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user.id))
        assert user.password_hash != "secure-password-123"
        assert user.password_hash.startswith("scrypt$")
        assert wallet.balance == Decimal("0.00")
        assert wallet.currency == "INR"


def test_duplicate_email_is_rejected(client: TestClient) -> None:
    user = {
        "full_name": "Asha Patel",
        "email": "asha@example.com",
        "password": "secure-password-123",
    }

    assert client.post("/api/v1/auth/register", json=user).status_code == 201
    response = client.post("/api/v1/auth/register", json=user)

    assert response.status_code == 409


def test_login_rejects_incorrect_password(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Asha Patel",
            "email": "asha@example.com",
            "password": "secure-password-123",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "asha@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401


def test_protected_wallet_endpoint_requires_authentication(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/wallet")

    assert response.status_code == 401


def test_user_can_get_profile_and_wallet(
    client: TestClient,
    registered_user: tuple[str, str],
) -> None:
    _, token = registered_user

    profile = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    wallet = client.get(
        "/api/v1/wallet",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert profile.status_code == 200
    assert profile.json()["email"] == "asha@example.com"
    assert "password_hash" not in profile.json()
    assert wallet.status_code == 200
    assert wallet.json()["balance"] == "0.00"


def test_top_up_is_recorded_once_and_ledger_balances(
    client: TestClient,
    database: sessionmaker[Session],
    registered_user: tuple[str, str],
) -> None:
    _, token = registered_user
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "top-up-1",
    }
    payload = {"amount": "125.50", "currency": "INR"}

    first = client.post("/api/v1/wallet/topups", json=payload, headers=headers)
    retry = client.post("/api/v1/wallet/topups", json=payload, headers=headers)

    assert first.status_code == 200
    assert retry.status_code == 200
    assert first.json()["transaction_id"] == retry.json()["transaction_id"]
    assert retry.json()["balance"] == "125.50"

    with open_test_session(database) as db:
        entries = db.scalars(select(LedgerEntry)).all()
        assert len(entries) == 2
        assert sum(entry.amount for entry in entries) == Decimal("251.00")
        assert sum(
            entry.amount if entry.direction == "credit" else -entry.amount
            for entry in entries
        ) == Decimal("0.00")


def test_top_up_rejects_reused_key_with_different_amount(
    client: TestClient,
    registered_user: tuple[str, str],
) -> None:
    _, token = registered_user
    headers = {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": "top-up-conflict",
    }

    client.post("/api/v1/wallet/topups", json={"amount": "10.00"}, headers=headers)
    response = client.post(
        "/api/v1/wallet/topups",
        json={"amount": "20.00"},
        headers=headers,
    )

    assert response.status_code == 409


def test_top_up_rejects_non_positive_amount(
    client: TestClient,
    registered_user: tuple[str, str],
) -> None:
    _, token = registered_user

    response = client.post(
        "/api/v1/wallet/topups",
        json={"amount": "0"},
        headers={
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": "invalid-top-up",
        },
    )

    assert response.status_code == 422
