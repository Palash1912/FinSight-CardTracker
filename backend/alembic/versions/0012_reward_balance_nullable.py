"""Allow statement reward balances without opening/closing figures (e.g. Scapia).

Revision ID: 0012_reward_balance_nullable
Revises: 0011_statement_reward_balances
Create Date: 2026-12-02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_reward_balance_nullable"
down_revision: str | None = "0011_statement_reward_balances"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NULLABLE_COLUMNS = ("opening_points", "disbursed_points", "adjusted_points", "closing_points")


def upgrade() -> None:
    for col in _NULLABLE_COLUMNS:
        op.alter_column(
            "statement_reward_balances", col, existing_type=sa.Numeric(18, 2), nullable=True
        )


def downgrade() -> None:
    for col in _NULLABLE_COLUMNS:
        op.alter_column(
            "statement_reward_balances", col, existing_type=sa.Numeric(18, 2), nullable=False
        )
