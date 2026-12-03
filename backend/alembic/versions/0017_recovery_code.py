"""Hash of the one-time recovery code used for password reset.

Revision ID: 0017_recovery_code
Revises: 0016_auth
Create Date: 2026-12-03

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_recovery_code"
down_revision: str | None = "0016_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("recovery_code_hash", sa.String(255), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "recovery_code_hash")
