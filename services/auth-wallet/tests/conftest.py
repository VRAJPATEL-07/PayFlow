import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault(
    "JWT_SECRET_KEY",
    "auth-wallet-test-only-secret-not-for-production-123",
)


@pytest.fixture
def database() -> Iterator[sessionmaker[Session]]:
    from payflow_shared.models import Base

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    ).execution_options(
        schema_translate_map={"auth_wallet": None, "transactions": None}
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(engine, expire_on_commit=False)
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(database: sessionmaker[Session]) -> Iterator[TestClient]:
    from app.database import get_db
    from app.main import app

    def override_get_db():
        with database() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def registered_user(client: TestClient) -> tuple[str, str]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Asha Patel",
            "email": "asha@example.com",
            "password": "secure-password-123",
        },
    )
    assert response.status_code == 201
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "asha@example.com", "password": "secure-password-123"},
    )
    assert login_response.status_code == 200
    return response.json()["id"], login_response.json()["access_token"]
