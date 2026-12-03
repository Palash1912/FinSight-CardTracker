"""Allow several statement passwords per bank, keyed by a label (e.g. Scapia per month).

Revision ID: 0015_pdf_password_labels
Revises: 0014_pdf_passwords
Create Date: 2026-12-03

"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_pdf_password_labels"
down_revision: str | None = "0014_pdf_passwords"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "pdf_passwords",
        sa.Column("label", sa.String(30), nullable=False, server_default=""),
    )
    op.drop_constraint("uq_pdf_passwords_user_issuer", "pdf_passwords", type_="unique")
    op.create_unique_constraint(
        "uq_pdf_passwords_user_issuer_label", "pdf_passwords", ["user_id", "issuer", "label"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_pdf_passwords_user_issuer_label", "pdf_passwords", type_="unique")
    op.create_unique_constraint(
        "uq_pdf_passwords_user_issuer", "pdf_passwords", ["user_id", "issuer"]
    )
    op.drop_column("pdf_passwords", "label")
