from decimal import Decimal

import app.api.transfers as transfers_module
import httpx
import pytest
from app.config import settings
from app.schemas import FraudEvaluationResponse
from fastapi.testclient import TestClient
from payflow_shared.models import (
    AuditRecord,
    LedgerEntry,
    TransactionRecord,
    User,
    Wallet,
)
from payflow_shared.security import create_access_token
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture
def account_ids(database: sessionmaker[Session]) -> dict[str, str]:
    with database() as db:
        alice = User(
            full_name="Alice",
            email="alice@example.com",
            password_hash="not-used-in-this-test",
        )
        bob = User(
            full_name="Bob",
            email="bob@example.com",
            password_hash="not-used-in-this-test",
        )
        carol = User(
            full_name="Carol",
            email="carol@example.com",
            password_hash="not-used-in-this-test",
        )
        db.add_all([alice, bob, carol])
        db.flush()
        alice_wallet = Wallet(user_id=alice.id, balance=Decimal("100.00"))
        bob_wallet = Wallet(user_id=bob.id, balance=Decimal("10.00"))
        carol_wallet = Wallet(user_id=carol.id, balance=Decimal("10.00"))
        db.add_all([alice_wallet, bob_wallet, carol_wallet])
        db.commit()
        return {
            "alice": alice.id,
            "bob": bob.id,
            "carol": carol.id,
            "alice_wallet": alice_wallet.id,
            "bob_wallet": bob_wallet.id,
            "carol_wallet": carol_wallet.id,
        }


def _authorization(user_id: str) -> dict[str, str]:
    token = create_access_token(user_id, settings.jwt_secret_key, 30)
    return {"Authorization": f"Bearer {token}"}


def _allow_fraud(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        transfers_module,
        "_evaluate_fraud",
        lambda *_args: FraudEvaluationResponse(
            decision="allow",
            reason="No risk rules triggered",
        ),
    )


def _transfer(
    client: TestClient,
    user_id: str,
    receiver: str = "bob@example.com",
    amount: str = "25.00",
    key: str = "transfer-1",
) -> httpx.Response:
    return client.post(
        "/api/v1/transfers",
        json={"receiver_email": receiver, "amount": amount, "currency": "INR"},
        headers={**_authorization(user_id), "Idempotency-Key": key},
    )


def test_successful_transfer_debits_credits_and_balances_ledger(
    client: TestClient,
    database: sessionmaker[Session],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)

    response = _transfer(client, account_ids["alice"])

    assert response.status_code == 201
    assert response.json()["status"] == "completed"
    with database() as db:
        alice_wallet = db.get(Wallet, account_ids["alice_wallet"])
        bob_wallet = db.get(Wallet, account_ids["bob_wallet"])
        entries = db.scalars(select(LedgerEntry)).all()
        assert alice_wallet.balance == Decimal("75.00")
        assert bob_wallet.balance == Decimal("35.00")
        assert len(entries) == 2
        assert sum(
            entry.amount if entry.direction == "credit" else -entry.amount
            for entry in entries
        ) == Decimal("0.00")


def test_idempotent_retry_does_not_transfer_twice(
    client: TestClient,
    database: sessionmaker[Session],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)

    first = _transfer(client, account_ids["alice"])
    retry = _transfer(client, account_ids["alice"])

    assert first.status_code == 201
    assert retry.status_code == 201
    assert retry.json()["id"] == first.json()["id"]
    with database() as db:
        assert db.get(Wallet, account_ids["alice_wallet"]).balance == Decimal("75.00")
        assert len(db.scalars(select(LedgerEntry)).all()) == 2


def test_reusing_idempotency_key_for_different_request_conflicts(
    client: TestClient,
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)
    _transfer(client, account_ids["alice"])

    response = _transfer(
        client,
        account_ids["alice"],
        receiver="carol@example.com",
        key="transfer-1",
    )

    assert response.status_code == 409


def test_insufficient_balance_does_not_change_wallet_balances(
    client: TestClient,
    database: sessionmaker[Session],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)

    response = _transfer(
        client,
        account_ids["alice"],
        amount="1000.00",
        key="too-large",
    )
    retry = _transfer(
        client,
        account_ids["alice"],
        amount="1000.00",
        key="too-large",
    )

    assert response.status_code == 409
    assert retry.status_code == 409
    with database() as db:
        assert db.get(Wallet, account_ids["alice_wallet"]).balance == Decimal("100.00")
        assert db.get(Wallet, account_ids["bob_wallet"]).balance == Decimal("10.00")
        failed = db.scalar(
            select(TransactionRecord).where(TransactionRecord.status == "failed")
        )
        assert failed is not None
        assert db.scalars(select(LedgerEntry)).all() == []


def test_sender_cannot_transfer_to_themselves(
    client: TestClient,
    account_ids: dict[str, str],
) -> None:
    response = _transfer(
        client,
        account_ids["alice"],
        receiver="alice@example.com",
    )

    assert response.status_code == 400


def test_unknown_receiver_is_rejected(
    client: TestClient,
    account_ids: dict[str, str],
) -> None:
    response = _transfer(
        client,
        account_ids["alice"],
        receiver="missing@example.com",
    )

    assert response.status_code == 404


def test_invalid_amount_is_rejected(
    client: TestClient,
    account_ids: dict[str, str],
) -> None:
    response = _transfer(
        client,
        account_ids["alice"],
        amount="0",
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("decision", "expected_status", "transaction_status"),
    [
        ("review", 202, "review"),
        ("block", 403, "blocked"),
    ],
)
def test_fraud_decisions_do_not_move_wallet_money(
    client: TestClient,
    database: sessionmaker[Session],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    decision: str,
    expected_status: int,
    transaction_status: str,
) -> None:
    monkeypatch.setattr(
        transfers_module,
        "_evaluate_fraud",
        lambda *_args: FraudEvaluationResponse(decision=decision, reason="Risk rule"),
    )

    response = _transfer(client, account_ids["alice"], key=f"fraud-{decision}")

    assert response.status_code == expected_status
    with database() as db:
        assert db.get(Wallet, account_ids["alice_wallet"]).balance == Decimal("100.00")
        assert db.get(Wallet, account_ids["bob_wallet"]).balance == Decimal("10.00")
        transaction = db.scalar(
            select(TransactionRecord).where(
                TransactionRecord.status == transaction_status
            )
        )
        assert transaction.fraud_decision == decision
        assert db.scalars(select(LedgerEntry)).all() == []
        assert db.scalars(select(AuditRecord)).all()


def test_review_does_not_create_pending_transfer_without_sufficient_balance(
    client: TestClient,
    database: sessionmaker[Session],
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        transfers_module,
        "_evaluate_fraud",
        lambda *_args: FraudEvaluationResponse(
            decision="review",
            reason="Risk rule",
        ),
    )

    response = _transfer(
        client,
        account_ids["alice"],
        amount="1000.00",
        key="review-without-balance",
    )

    assert response.status_code == 409
    with database() as db:
        failed = db.scalar(
            select(TransactionRecord).where(TransactionRecord.status == "failed")
        )
        assert failed is not None
        assert failed.fraud_decision == "review"
        assert db.get(Wallet, account_ids["alice_wallet"]).balance == Decimal("100.00")


def test_history_only_includes_transactions_for_current_user(
    client: TestClient,
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)
    _transfer(client, account_ids["alice"], key="alice-to-bob")

    alice_history = client.get(
        "/api/v1/transactions",
        headers=_authorization(account_ids["alice"]),
    )
    carol_history = client.get(
        "/api/v1/transactions",
        headers=_authorization(account_ids["carol"]),
    )

    assert alice_history.status_code == 200
    assert alice_history.json()["total"] == 1
    assert carol_history.status_code == 200
    assert carol_history.json()["total"] == 0


def test_fraud_service_failure_fails_closed(
    client: TestClient,
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_evaluation(*_args: object, **_kwargs: object) -> httpx.Response:
        raise httpx.ConnectError("private connection detail")

    monkeypatch.setattr(transfers_module.httpx, "post", fail_evaluation)

    response = _transfer(client, account_ids["alice"])

    assert response.status_code == 503


def test_fraud_client_propagates_correlation_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, object] = {}

    def fake_post(
        url: str,
        *,
        json: dict[str, object],
        headers: dict[str, str],
        timeout: float,
    ) -> httpx.Response:
        captured.update(url=url, json=json, headers=headers, timeout=timeout)
        return httpx.Response(
            200,
            json={"decision": "allow", "reason": "No risk"},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(transfers_module.httpx, "post", fake_post)
    correlation_id = "d19f4f59-7306-44f7-9008-bd2045da8f20"

    result = transfers_module._evaluate_fraud(
        transfers_module.FraudEvaluationRequest(
            amount=Decimal("12.50"),
            currency="INR",
            transfers_last_hour=2,
            account_age_hours=Decimal("10.00"),
        ),
        correlation_id,
    )

    assert result.decision == "allow"
    assert captured["headers"] == {"X-Correlation-ID": correlation_id}
    assert captured["json"]["amount"] == "12.50"
    assert captured["timeout"] == settings.fraud_timeout_seconds


def test_transaction_history_supports_status_and_pagination(
    client: TestClient,
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)
    _transfer(client, account_ids["alice"], key="history-one")
    _transfer(
        client,
        account_ids["alice"],
        receiver="carol@example.com",
        amount="15.00",
        key="history-two",
    )

    response = client.get(
        "/api/v1/transactions?page=1&page_size=1&status=completed",
        headers=_authorization(account_ids["alice"]),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["page_size"] == 1
    assert len(response.json()["items"]) == 1


def test_transaction_detail_is_hidden_from_uninvolved_user(
    client: TestClient,
    account_ids: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _allow_fraud(monkeypatch)
    created = _transfer(client, account_ids["alice"])
    transaction_id = created.json()["id"]

    owner_response = client.get(
        f"/api/v1/transactions/{transaction_id}",
        headers=_authorization(account_ids["alice"]),
    )
    unrelated_response = client.get(
        f"/api/v1/transactions/{transaction_id}",
        headers=_authorization(account_ids["carol"]),
    )

    assert owner_response.status_code == 200
    assert unrelated_response.status_code == 404


def test_transfer_requires_idempotency_key(
    client: TestClient,
    account_ids: dict[str, str],
) -> None:
    response = client.post(
        "/api/v1/transfers",
        json={
            "receiver_email": "bob@example.com",
            "amount": "5.00",
            "currency": "INR",
        },
        headers=_authorization(account_ids["alice"]),
    )

    assert response.status_code == 422
