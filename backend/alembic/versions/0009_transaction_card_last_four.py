"""Add transactions.card_last_four: the card each row was charged to.

Revision ID: 0009_txn_card_last_four
Revises: 0008_merchant_key
Create Date: 2026-12-02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_txn_card_last_four"
down_revision: str | None = "0008_merchant_key"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("card_last_four", sa.String(length=4), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("transactions", "card_last_four")
