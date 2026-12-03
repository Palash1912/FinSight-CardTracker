"""Add statement_reward_balances: points balance printed in each statement's reward box.

Revision ID: 0011_statement_reward_balances
Revises: 0010_card_bill_card_id
Create Date: 2026-12-02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_statement_reward_balances"
down_revision: str | None = "0010_card_bill_card_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "statement_reward_balances",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("card_id", sa.Uuid(), sa.ForeignKey("credit_cards.id", ondelete="CASCADE"), nullable=False),
        sa.Column("statement_id", sa.Uuid(), sa.ForeignKey("statements.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("opening_points", sa.Numeric(18, 2), nullable=False),
        sa.Column("earned_points", sa.Numeric(18, 2), nullable=False),
        sa.Column("disbursed_points", sa.Numeric(18, 2), nullable=False),
        sa.Column("adjusted_points", sa.Numeric(18, 2), nullable=False),
        sa.Column("closing_points", sa.Numeric(18, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_statement_reward_balances_user_id", "statement_reward_balances", ["user_id"])
    op.create_index("ix_statement_reward_balances_card_id", "statement_reward_balances", ["card_id"])


def downgrade() -> None:
    op.drop_index("ix_statement_reward_balances_card_id", table_name="statement_reward_balances")
    op.drop_index("ix_statement_reward_balances_user_id", table_name="statement_reward_balances")
    op.drop_table("statement_reward_balances")
