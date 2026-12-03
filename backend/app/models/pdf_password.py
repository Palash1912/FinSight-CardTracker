"""Per-user, per-issuer PDF statement passwords (stored encrypted, entered in the UI)."""

from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin, uuid_pk


class PdfPassword(Base, TimestampMixin):
    """A statement PDF password the user entered. The value is Fernet-encrypted at rest."""

    __tablename__ = "pdf_passwords"
    __table_args__ = (
        UniqueConstraint("user_id", "issuer", "label", name="uq_pdf_passwords_user_issuer_label"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    issuer: Mapped[str] = mapped_column(String(30))
    # Optional sub-key for banks that change password per statement (e.g. Scapia "2026-08").
    label: Mapped[str] = mapped_column(String(30), default="", server_default="")
    encrypted_password: Mapped[str] = mapped_column(Text)

    def __repr__(self) -> str:  # never include the secret
        return f"<PdfPassword issuer={self.issuer} label={self.label}>"
