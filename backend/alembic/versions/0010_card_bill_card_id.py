"""Add credit_cards.bill_card_id: the card whose statement bills this card.

Revision ID: 0010_card_bill_card_id
Revises: 0009_txn_card_last_four
Create Date: 2026-12-02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_card_bill_card_id"
down_revision: str | None = "0009_txn_card_last_four"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("credit_cards", sa.Column("bill_card_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_credit_cards_bill_card_id",
        "credit_cards",
        "credit_cards",
        ["bill_card_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_credit_cards_bill_card_id", "credit_cards", ["bill_card_id"])


def downgrade() -> None:
    op.drop_index("ix_credit_cards_bill_card_id", table_name="credit_cards")
    op.drop_constraint("fk_credit_cards_bill_card_id", "credit_cards", type_="foreignkey")
    op.drop_column("credit_cards", "bill_card_id")
