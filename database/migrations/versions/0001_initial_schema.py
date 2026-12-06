"""Create the initial PayFlow application schema.

Revision ID: 0001_initial_schema
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS auth_wallet")
    op.execute("CREATE SCHEMA IF NOT EXISTS transactions")

    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=256), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("email", name="uq_auth_wallet_users_email"),
        schema="auth_wallet",
    )
    op.create_table(
        "wallets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(length=36),
            sa.ForeignKey("auth_wallet.users.id"),
            nullable=False,
        ),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("balance", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", name="uq_auth_wallet_wallets_user_id"),
        sa.CheckConstraint(
            "balance >= 0", name="ck_auth_wallet_wallets_balance_nonnegative"
        ),
        sa.CheckConstraint("currency = 'INR'", name="ck_auth_wallet_wallets_inr_only"),
        schema="auth_wallet",
    )
    op.create_table(
        "transactions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column(
            "actor_user_id",
            sa.String(length=36),
            sa.ForeignKey("auth_wallet.users.id"),
            nullable=False,
        ),
        sa.Column(
            "sender_wallet_id",
            sa.String(length=36),
            sa.ForeignKey("auth_wallet.wallets.id"),
            nullable=True,
        ),
        sa.Column(
            "receiver_wallet_id",
            sa.String(length=36),
            sa.ForeignKey("auth_wallet.wallets.id"),
            nullable=False,
        ),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("fraud_decision", sa.String(length=20), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("request_hash", sa.String(length=64), nullable=True),
        sa.Column("correlation_id", sa.String(length=36), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "actor_user_id",
            "idempotency_key",
            name="uq_transactions_actor_idempotency_key",
        ),
        sa.CheckConstraint("amount > 0", name="ck_transactions_amount_positive"),
        sa.CheckConstraint("currency = 'INR'", name="ck_transactions_inr_only"),
        schema="transactions",
    )
    op.create_index(
        "ix_transactions_created_at",
        "transactions",
        ["created_at"],
        schema="transactions",
    )
    op.create_index(
        "ix_transactions_sender_wallet_id",
        "transactions",
        ["sender_wallet_id"],
        schema="transactions",
    )
    op.create_index(
        "ix_transactions_receiver_wallet_id",
        "transactions",
        ["receiver_wallet_id"],
        schema="transactions",
    )
    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "transaction_id",
            sa.String(length=36),
            sa.ForeignKey("transactions.transactions.id"),
            nullable=False,
        ),
        sa.Column(
            "wallet_id",
            sa.String(length=36),
            sa.ForeignKey("auth_wallet.wallets.id"),
            nullable=True,
        ),
        sa.Column("account", sa.String(length=32), nullable=False),
        sa.Column("direction", sa.String(length=8), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("amount > 0", name="ck_ledger_entries_amount_positive"),
        sa.CheckConstraint(
            "direction IN ('debit', 'credit')",
            name="ck_ledger_entries_direction",
        ),
        schema="transactions",
    )
    op.create_index(
        "ix_ledger_entries_transaction_id",
        "ledger_entries",
        ["transaction_id"],
        schema="transactions",
    )
    op.create_table(
        "audit_records",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column(
            "transaction_id",
            sa.String(length=36),
            sa.ForeignKey("transactions.transactions.id"),
            nullable=True,
        ),
        sa.Column("correlation_id", sa.String(length=36), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        schema="transactions",
    )
    op.create_index(
        "ix_audit_records_actor_user_id",
        "audit_records",
        ["actor_user_id"],
        schema="transactions",
    )
    op.create_index(
        "ix_audit_records_transaction_id",
        "audit_records",
        ["transaction_id"],
        schema="transactions",
    )


def downgrade() -> None:
    op.drop_table("audit_records", schema="transactions")
    op.drop_index(
        "ix_ledger_entries_transaction_id",
        table_name="ledger_entries",
        schema="transactions",
    )
    op.drop_table("ledger_entries", schema="transactions")
    op.drop_index(
        "ix_transactions_receiver_wallet_id",
        table_name="transactions",
        schema="transactions",
    )
    op.drop_index(
        "ix_transactions_sender_wallet_id",
        table_name="transactions",
        schema="transactions",
    )
    op.drop_index(
        "ix_transactions_created_at", table_name="transactions", schema="transactions"
    )
    op.drop_table("transactions", schema="transactions")
    op.drop_table("wallets", schema="auth_wallet")
    op.drop_table("users", schema="auth_wallet")
    op.execute("DROP SCHEMA IF EXISTS transactions")
    op.execute("DROP SCHEMA IF EXISTS auth_wallet")
