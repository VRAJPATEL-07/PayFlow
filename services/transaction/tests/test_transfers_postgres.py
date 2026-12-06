import os
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import app.api.transfers as transfers_module
import httpx
import pytest
from app.config import settings
from app.dependencies import get_db
from app.main import app
from app.schemas import FraudEvaluationResponse
from fastapi import FastAPI
from fastapi.testclient import TestClient
from payflow_shared.models import (
    AuditRecord,
    Base,
    LedgerEntry,
    TransactionRecord,
    User,
    Wallet,
)
from payflow_shared.security import create_access_token
from sqlalchemy import create_engine, event, func, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.fixture
def postgres_database() -> Iterator[tuple[sessionmaker[Session], Engine]]:
    database_url = os.environ.get("PAYFLOW_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("PAYFLOW_TEST_DATABASE_URL is not configured")

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
    )
    if engine.dialect.name != "postgresql":
        engine.dispose()
        pytest.fail("PAYFLOW_TEST_DATABASE_URL must use PostgreSQL")

    schema_suffix = uuid.uuid4().hex
    schema_map = {
        "auth_wallet": f"payflow_test_auth_{schema_suffix}",
        "transactions": f"payflow_test_tx_{schema_suffix}",
    }
    mapped_engine = engine.execution_options(schema_translate_map=schema_map)

    try:
        with engine.begin() as connection:
            for schema_name in schema_map.values():
                connection.execute(CreateSchema(schema_name))
        Base.metadata.create_all(mapped_engine)
        yield (
            sessionmaker(
                bind=mapped_engine,
                autoflush=False,
                expire_on_commit=False,
            ),
            mapped_engine,
        )
    finally:
        Base.metadata.drop_all(mapped_engine)
        with engine.begin() as connection:
            for schema_name in reversed(tuple(schema_map.values())):
                connection.execute(DropSchema(schema_name, cascade=True, if_exists=True))
        engine.dispose()


@pytest.fixture
def postgres_app(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> Iterator[FastAPI]:
    sessions, _ = postgres_database
    original_overrides = app.dependency_overrides.copy()

    def override_get_db() -> Iterator[Session]:
        with sessions() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield app
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(original_overrides)


@pytest.fixture
def account_ids(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> dict[str, str]:
    sessions, _ = postgres_database
    with sessions() as db:
        sender = User(
            full_name="PostgreSQL Sender",
            email="pg-sender@example.com",
            password_hash="not-used-in-this-test",
        )
        receiver = User(
            full_name="PostgreSQL Receiver",
            email="pg-receiver@example.com",
            password_hash="not-used-in-this-test",
        )
        db.add_all([sender, receiver])
        db.flush()
        sender_wallet = Wallet(user_id=sender.id, balance=Decimal("100.00"))
        receiver_wallet = Wallet(user_id=receiver.id, balance=Decimal("10.00"))
        db.add_all([sender_wallet, receiver_wallet])
        db.commit()
        return {
            "sender": sender.id,
            "receiver": receiver.id,
            "sender_wallet": sender_wallet.id,
            "receiver_wallet": receiver_wallet.id,
        }


def _authorization(user_id: str, idempotency_key: str) -> dict[str, str]:
    token = create_access_token(user_id, settings.jwt_secret_key, 30)
    return {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": idempotency_key,
    }


def _post_transfer(
    application: FastAPI,
    user_id: str,
    idempotency_key: str,
    amount: str = "25.00",
) -> httpx.Response:
    with TestClient(application) as client:
        return client.post(
            "/api/v1/transfers",
            json={
                "receiver_email": "pg-receiver@example.com",
                "amount": amount,
                "currency": "INR",
            },
            headers=_authorization(user_id, idempotency_key),
        )


def _install_wallet_lock_observer(
    engine: Engine,
    first_evaluation_started: threading.Event,
    second_lock_attempted: threading.Event,
) -> Callable[..., None]:
    def observe_lock_attempt(
        _connection: object,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: object,
        _executemany: bool,
    ) -> None:
        if first_evaluation_started.is_set() and "FOR UPDATE" in statement.upper():
            second_lock_attempted.set()

    event.listen(engine, "before_cursor_execute", observe_lock_attempt)
    return observe_lock_attempt


def _wait_for_postgres_wallet_lock(
    engine: Engine,
    timeout: float = 10,
) -> None:
    deadline = time.monotonic() + timeout
    statement = text(
        "SELECT EXISTS ("
        "SELECT 1 FROM pg_stat_activity "
        "WHERE wait_event_type = 'Lock' "
        "AND query ILIKE '%FOR UPDATE%'"
        ")"
    )
    while time.monotonic() < deadline:
        with engine.connect() as connection:
            if connection.scalar(statement):
                return
        time.sleep(0.01)
    raise TimeoutError("Second transfer did not block on a PostgreSQL wallet lock")


def _allow_fraud(*_args: object) -> FraudEvaluationResponse:
    return FraudEvaluationResponse(
        decision="allow",
        reason="No risk rules triggered",
    )


def test_postgres_successful_transfer_updates_wallets_and_ledger(
    postgres_app: FastAPI,
    postgres_database: tuple[sessionmaker[Session], Engine],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(transfers_module, "_evaluate_fraud", _allow_fraud)

    with TestClient(postgres_app) as client:
        response = client.post(
            "/api/v1/transfers",
            json={
                "receiver_email": "pg-receiver@example.com",
                "amount": "25.00",
                "currency": "INR",
            },
            headers=_authorization(account_ids["sender"], "pg-success"),
        )

    assert response.status_code == 201
    assert response.json()["status"] == "completed"
    sessions, _ = postgres_database
    with sessions() as db:
        assert db.get(Wallet, account_ids["sender_wallet"]).balance == Decimal("75.00")
        assert db.get(Wallet, account_ids["receiver_wallet"]).balance == Decimal("35.00")
        entries = db.scalars(select(LedgerEntry)).all()
        assert len(entries) == 2
        assert sum(
            entry.amount if entry.direction == "credit" else -entry.amount
            for entry in entries
        ) == Decimal("0.00")


def test_postgres_blocked_transfer_is_recorded_without_moving_money(
    postgres_app: FastAPI,
    postgres_database: tuple[sessionmaker[Session], Engine],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        transfers_module,
        "_evaluate_fraud",
        lambda *_args: FraudEvaluationResponse(
            decision="block",
            reason="Transfer frequency exceeds the hourly limit",
        ),
    )

    with TestClient(postgres_app) as client:
        response = client.post(
            "/api/v1/transfers",
            json={
                "receiver_email": "pg-receiver@example.com",
                "amount": "25.00",
                "currency": "INR",
            },
            headers=_authorization(account_ids["sender"], "pg-blocked"),
        )

    assert response.status_code == 403
    sessions, _ = postgres_database
    with sessions() as db:
        assert db.get(Wallet, account_ids["sender_wallet"]).balance == Decimal("100.00")
        assert db.get(Wallet, account_ids["receiver_wallet"]).balance == Decimal("10.00")
        transaction = db.scalar(
            select(TransactionRecord).where(
                TransactionRecord.idempotency_key == "pg-blocked"
            )
        )
        assert transaction is not None
        assert transaction.status == "blocked"
        assert len(db.scalars(select(AuditRecord)).all()) == 1
        assert db.scalars(select(LedgerEntry)).all() == []


def test_postgres_concurrent_duplicate_idempotency_key_records_one_transfer(
    postgres_app: FastAPI,
    postgres_database: tuple[sessionmaker[Session], Engine],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, engine = postgres_database
    first_evaluation_started = threading.Event()
    second_lock_attempted = threading.Event()
    evaluation_calls = 0
    calls_lock = threading.Lock()

    def evaluate_once(
        *_args: object,
    ) -> FraudEvaluationResponse:
        nonlocal evaluation_calls
        with calls_lock:
            evaluation_calls += 1
            call_number = evaluation_calls
        if call_number == 1:
            first_evaluation_started.set()
            if not second_lock_attempted.wait(timeout=10):
                raise TimeoutError("Second transfer did not reach the wallet lock")
            _wait_for_postgres_wallet_lock(engine)
        return _allow_fraud()

    monkeypatch.setattr(transfers_module, "_evaluate_fraud", evaluate_once)
    wallet_lock_observer = _install_wallet_lock_observer(
        engine,
        first_evaluation_started,
        second_lock_attempted,
    )
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                _post_transfer,
                postgres_app,
                account_ids["sender"],
                "pg-concurrent-duplicate",
            )
            assert first_evaluation_started.wait(timeout=10)
            second = executor.submit(
                _post_transfer,
                postgres_app,
                account_ids["sender"],
                "pg-concurrent-duplicate",
            )
            first_response = first.result(timeout=20)
            second_response = second.result(timeout=20)
    finally:
        second_lock_attempted.set()
        event.remove(
            engine,
            "before_cursor_execute",
            wallet_lock_observer,
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 201
    assert first_response.json()["id"] == second_response.json()["id"]
    assert evaluation_calls == 1
    sessions, _ = postgres_database
    with sessions() as db:
        assert db.get(Wallet, account_ids["sender_wallet"]).balance == Decimal("75.00")
        assert db.scalar(select(func.count(TransactionRecord.id))) == 1
        assert db.scalar(select(func.count(LedgerEntry.id))) == 2


def test_postgres_concurrent_transfers_cannot_bypass_hourly_limit(
    postgres_app: FastAPI,
    postgres_database: tuple[sessionmaker[Session], Engine],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions, engine = postgres_database
    hourly_limit = 2
    with sessions() as db:
        db.add(
            TransactionRecord(
                kind="transfer",
                actor_user_id=account_ids["sender"],
                sender_wallet_id=account_ids["sender_wallet"],
                receiver_wallet_id=account_ids["receiver_wallet"],
                amount=Decimal("1.00"),
                currency="INR",
                status="completed",
                idempotency_key="pg-hourly-seed",
                request_hash="seed",
                correlation_id=str(uuid.uuid4()),
            )
        )
        db.commit()

    first_evaluation_started = threading.Event()
    second_lock_attempted = threading.Event()

    def evaluate_hourly_limit(
        fraud_request: transfers_module.FraudEvaluationRequest,
        _correlation_id: str,
    ) -> FraudEvaluationResponse:
        if not first_evaluation_started.is_set():
            first_evaluation_started.set()
            if not second_lock_attempted.wait(timeout=10):
                raise TimeoutError("Second transfer did not reach the wallet lock")
            _wait_for_postgres_wallet_lock(engine)
        if fraud_request.transfers_last_hour >= hourly_limit:
            return FraudEvaluationResponse(
                decision="block",
                reason="Transfer frequency exceeds the hourly limit",
            )
        return _allow_fraud()

    monkeypatch.setattr(
        transfers_module,
        "_evaluate_fraud",
        evaluate_hourly_limit,
    )
    wallet_lock_observer = _install_wallet_lock_observer(
        engine,
        first_evaluation_started,
        second_lock_attempted,
    )
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                _post_transfer,
                postgres_app,
                account_ids["sender"],
                "pg-hourly-first",
            )
            assert first_evaluation_started.wait(timeout=10)
            second = executor.submit(
                _post_transfer,
                postgres_app,
                account_ids["sender"],
                "pg-hourly-second",
            )
            first_response = first.result(timeout=20)
            second_response = second.result(timeout=20)
    finally:
        second_lock_attempted.set()
        event.remove(
            engine,
            "before_cursor_execute",
            wallet_lock_observer,
        )

    assert first_response.status_code == 201
    assert second_response.status_code == 403
    sessions, _ = postgres_database
    with sessions() as db:
        assert db.get(Wallet, account_ids["sender_wallet"]).balance == Decimal("75.00")
        statuses = db.scalars(
            select(TransactionRecord.status).where(
                TransactionRecord.idempotency_key.in_(
                    ["pg-hourly-first", "pg-hourly-second"]
                )
            )
        ).all()
        assert sorted(statuses) == ["blocked", "completed"]
        assert db.scalar(select(func.count(LedgerEntry.id))) == 2
