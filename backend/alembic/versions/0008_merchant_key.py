"""Add transactions.merchant_key for merchant grouping.

Revision ID: 0008_merchant_key
Revises: 0007_documents_and_rag
Create Date: 2026-11-30

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_merchant_key"
down_revision: str | None = "0007_documents_and_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("merchant_key", sa.String(length=120), nullable=True),
    )
    op.create_index("ix_transactions_merchant_key", "transactions", ["merchant_key"])


def downgrade() -> None:
    op.drop_index("ix_transactions_merchant_key", table_name="transactions")
    op.drop_column("transactions", "merchant_key")
