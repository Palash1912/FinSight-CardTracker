"""Password hashing and login sessions for the local app.

Passwords are hashed with scrypt (standard library). Session tokens are random and only their
SHA-256 hash is stored. Plain passwords and tokens are never logged or stored.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.user_session import UserSession

SESSION_DAYS = 30
# No 0/O/1/I/L so the code is easy to copy by hand. 16 characters is about 80 bits.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 16
_SCRYPT_N, _SCRYPT_R, _SCRYPT_P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    digest_b64 = base64.b64encode(digest).decode("ascii")
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt_b64}${digest_b64}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, n, r, p, salt_b64, digest_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        candidate = hashlib.scrypt(
            password.encode("utf-8"),
            salt=base64.b64decode(salt_b64),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=32,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate, base64.b64decode(digest_b64))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_session(db: AsyncSession, user: User) -> str:
    """Create a session for the user and return the bearer token (shown once, not stored)."""
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=SESSION_DAYS)
    db.add(UserSession(user_id=user.id, token_hash=_hash_token(token), expires_at=expires))
    await db.flush()
    return token


async def user_for_token(db: AsyncSession, token: str) -> User | None:
    """The active user for a valid, unexpired token, or None."""
    now = datetime.now(UTC).replace(tzinfo=None)
    row = (
        await db.execute(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_hash == _hash_token(token),
                UserSession.expires_at > now,
                User.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    return row


async def revoke_token(db: AsyncSession, token: str) -> None:
    await db.execute(delete(UserSession).where(UserSession.token_hash == _hash_token(token)))


async def count_password_accounts(db: AsyncSession) -> int:
    res = await db.execute(select(User.id).where(User.password_hash.is_not(None)))
    return len(res.scalars().all())


async def legacy_owner(db: AsyncSession) -> User | None:
    """The account created before login existed (no password yet). Its data is claimed at signup."""
    res = await db.execute(select(User).where(User.password_hash.is_(None)).limit(1))
    return res.scalar_one_or_none()


def generate_recovery_code() -> str:
    """A new recovery code shown to the user once, formatted as XXXX-XXXX-XXXX-XXXX."""
    raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH))
    return "-".join(raw[i : i + 4] for i in range(0, _CODE_LENGTH, 4))


def normalise_recovery_code(code: str) -> str:
    """Ignore case, spaces and dashes, so the user can type the code loosely."""
    return re.sub(r"[\s-]", "", code).upper()
