"""Tests for user-entered statement passwords stored in the database (encrypted)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.models.pdf_password import PdfPassword
from app.services import statement_passwords as sp
from app.services.token_encryption import decrypt_token, encrypt_token


class _Result:
    def __init__(self, rows: list[Any]) -> None:
        self._rows = rows

    def scalars(self) -> list[Any]:
        return self._rows


class _FakeDB:
    """Minimal stand-in for AsyncSession: returns the stored PdfPassword rows."""

    def __init__(self, rows: list[PdfPassword]) -> None:
        self._rows = rows

    async def execute(self, _stmt: Any) -> _Result:
        return _Result(self._rows)


def _row(issuer: str, password: str) -> PdfPassword:
    return PdfPassword(
        user_id=uuid.uuid4(), issuer=issuer, encrypted_password=encrypt_token(password)
    )


def test_issuer_key_detects_sender_and_filename() -> None:
    assert sp.issuer_key("HSBC Statements <statement@hsbc.co.in>", "") == "hsbc"
    assert sp.issuer_key("scapiacards@federalbank.co.in", "") == "scapia"
    assert sp.issuer_key("", "4035XXXXXXXX9003_Retail_Rubyx.pdf") is None


def test_sbi_is_not_an_enterable_issuer() -> None:
    assert "sbi" not in sp.ENTERABLE_ISSUERS


def test_encrypted_password_round_trips_and_is_not_plaintext() -> None:
    token = encrypt_token("s3cret-value")
    assert token is not None
    assert "s3cret-value" not in token
    assert decrypt_token(token) == "s3cret-value"


@pytest.mark.asyncio
async def test_issuer_password_is_tried_first() -> None:
    db = _FakeDB([_row("icici", "ICI-PWD"), _row("hsbc", "HSBC-PWD")])
    result = await sp.candidate_passwords(
        db, uuid.uuid4(), sender="statement@hsbc.co.in", filename="x.pdf"
    )
    assert result[0] == "HSBC-PWD"
    assert set(result) == {"ICI-PWD", "HSBC-PWD"}
    assert len(result) == len(set(result))


@pytest.mark.asyncio
async def test_unknown_sender_returns_all_saved_passwords() -> None:
    db = _FakeDB([_row("icici", "ICI-PWD"), _row("axis", "AXIS-PWD")])
    result = await sp.candidate_passwords(db, uuid.uuid4(), sender="someone@example.com")
    assert set(result) == {"ICI-PWD", "AXIS-PWD"}


@pytest.mark.asyncio
async def test_no_saved_passwords_returns_empty_list() -> None:
    assert await sp.candidate_passwords(_FakeDB([]), uuid.uuid4(), sender="icici") == []


@pytest.mark.asyncio
async def test_save_rejects_unsupported_issuer() -> None:
    with pytest.raises(sp.UnsupportedIssuerError):
        await sp.save_password(_FakeDB([]), uuid.uuid4(), "sbi", "whatever")  # type: ignore[arg-type]
    with pytest.raises(sp.UnsupportedIssuerError):
        await sp.save_password(_FakeDB([]), uuid.uuid4(), "unknown-bank", "whatever")  # type: ignore[arg-type]
