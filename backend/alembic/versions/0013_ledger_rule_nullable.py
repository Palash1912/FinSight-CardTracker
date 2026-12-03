"""Allow reward ledger rows without a matching rule (points printed on the statement).

Revision ID: 0013_ledger_rule_nullable
Revises: 0012_reward_balance_nullable
Create Date: 2026-12-02

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_ledger_rule_nullable"
down_revision: str | None = "0012_reward_balance_nullable"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("reward_ledger", "rule_id", existing_type=sa.Uuid(), nullable=True)


def downgrade() -> None:
    op.execute("DELETE FROM reward_ledger WHERE rule_id IS NULL")
    op.alter_column("reward_ledger", "rule_id", existing_type=sa.Uuid(), nullable=False)
