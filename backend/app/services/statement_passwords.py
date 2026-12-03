"""Statement PDF passwords entered by the user and stored encrypted in the database.

Passwords are never logged and never returned by any API. Only the issuer key and
the time it was saved are exposed.
"""

from __future__ import annotations

import re
import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email import EmailImport
from app.models.pdf_password import PdfPassword
from app.services.token_encryption import decrypt_token, encrypt_token

# (substring to look for in sender/filename, issuer key)
ISSUER_KEYS: tuple[tuple[str, str], ...] = (
    ("icici", "icici"),
    ("hsbc", "hsbc"),
    ("axis", "axis"),
    ("hdfc", "hdfc"),
    ("federalbank", "scapia"),
    ("scapia", "scapia"),
)

# Issuers the user can enter a password for. SBI Cards is deferred: never request its password.
ENTERABLE_ISSUERS: tuple[str, ...] = tuple(dict.fromkeys(key for _, key in ISSUER_KEYS))

ISSUER_LABELS: dict[str, str] = {
    "icici": "ICICI Bank",
    "hsbc": "HSBC",
    "axis": "Axis Bank",
    "hdfc": "HDFC Bank",
    "scapia": "Scapia (Federal Bank)",
}


class UnsupportedIssuerError(ValueError):
    """The issuer is not one the app accepts a statement password for."""


def issuer_key(sender: str = "", filename: str = "") -> str | None:
    """Return the issuer key for a sender/filename, or None if unknown."""
    haystack = f"{sender} {filename}".lower()
    for needle, key in ISSUER_KEYS:
        if needle in haystack:
            return key
    return None


LABEL_RE = re.compile(r"^[a-z0-9_-]{0,30}$")


def _normalise_label(label: str) -> str:
    cleaned = (label or "").strip().lower()
    if not LABEL_RE.match(cleaned):
        raise ValueError("Label may only contain letters, digits, '-' and '_' (max 30).")
    return cleaned


async def candidate_passwords(
    db: AsyncSession, user_id: uuid.UUID, sender: str = "", filename: str = ""
) -> list[str]:
    """Passwords to try for a PDF: the issuer's own first, then all the user's others.

    Banks that change password per statement have several labelled entries, so every saved
    value is a candidate. Values are returned as-is. Callers must not log them.
    """
    rows = list(
        (await db.execute(select(PdfPassword).where(PdfPassword.user_id == user_id))).scalars()
    )
    decrypted = [
        (row.issuer, row.label, decrypt_token(row.encrypted_password)) for row in rows
    ]

    ordered: list[str] = []
    key = issuer_key(sender, filename)
    for issuer, _label, pwd in sorted(decrypted, key=lambda r: (r[0] != key, r[0], r[1])):
        if pwd and pwd not in ordered:
            ordered.append(pwd)
    return ordered


async def save_password(
    db: AsyncSession, user_id: uuid.UUID, issuer: str, password: str, label: str = ""
) -> None:
    """Create or replace the password for an issuer (and label). Commits the session."""
    if issuer not in ENTERABLE_ISSUERS:
        raise UnsupportedIssuerError(f"Passwords are not accepted for '{issuer}'.")
    label = _normalise_label(label)
    encrypted = encrypt_token(password)
    if not encrypted:
        raise ValueError("Password must not be empty.")

    row = (
        await db.execute(
            select(PdfPassword).where(
                PdfPassword.user_id == user_id,
                PdfPassword.issuer == issuer,
                PdfPassword.label == label,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        db.add(
            PdfPassword(
                user_id=user_id, issuer=issuer, label=label, encrypted_password=encrypted
            )
        )
    else:
        row.encrypted_password = encrypted
        row.updated_at = datetime.now()

    # Answer this bank's pending prompts: drop the "password needed" rows. A sync that still
    # fails with the new password records a fresh row, so the prompt comes back.
    pending = (
        await db.execute(
            select(EmailImport).where(
                EmailImport.user_id == user_id, EmailImport.status == "password_required"
            )
        )
    ).scalars()
    for imp in pending:
        if issuer_key(imp.sender, imp.attachment_name) == issuer:
            await db.delete(imp)
    await db.commit()


async def delete_password(
    db: AsyncSession, user_id: uuid.UUID, issuer: str, label: str = ""
) -> None:
    """Remove one saved password. Commits the session."""
    await db.execute(
        delete(PdfPassword).where(
            PdfPassword.user_id == user_id,
            PdfPassword.issuer == issuer,
            PdfPassword.label == _normalise_label(label),
        )
    )
    await db.commit()


async def list_saved(db: AsyncSession, user_id: uuid.UUID) -> list[PdfPassword]:
    """Saved password rows for the user. The encrypted value is never returned to clients."""
    res = await db.execute(
        select(PdfPassword)
        .where(PdfPassword.user_id == user_id)
        .order_by(PdfPassword.issuer, PdfPassword.label)
    )
    return list(res.scalars())
