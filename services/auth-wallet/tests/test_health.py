from unittest.mock import MagicMock

import pytest
from app.config import Settings
from app.database import engine
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError, SQLAlchemyError

client = TestClient(app)


def test_settings_read_database_url_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = "postgresql+psycopg://test-user:test-password@localhost:5432/test_db"
    monkeypatch.setenv("DATABASE_URL", database_url)

    assert Settings().database_url == database_url


def test_health_check_succeeds() -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_readiness_check_succeeds_when_database_is_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = MagicMock()
    connection.__enter__.return_value = connection
    monkeypatch.setattr(engine, "connect", lambda: connection)

    response = client.get("/readyz")

    assert response.status_code == 200
    assert response.json() == {"status": "ready"}
    connection.execute.assert_called_once()


def test_readiness_check_returns_503_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_to_connect() -> None:
        raise SQLAlchemyError("sensitive connection details")

    monkeypatch.setattr(engine, "connect", fail_to_connect)

    response = client.get("/readyz")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_database_operation_returns_generic_503(
    client: TestClient,
) -> None:
    from app.database import get_db

    original_override = app.dependency_overrides[get_db]

    def unavailable_database():
        raise OperationalError(
            "SELECT 1",
            {},
            RuntimeError("sensitive connection details"),
        )
        yield

    app.dependency_overrides[get_db] = unavailable_database
    try:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Asha Patel",
                "email": "asha@example.com",
                "password": "secure-password-123",
            },
        )
    finally:
        app.dependency_overrides[get_db] = original_override

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
