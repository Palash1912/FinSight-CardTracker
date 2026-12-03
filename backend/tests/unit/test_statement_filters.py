"""Filename filter for non-statement PDFs attached to bank e-mails."""

from __future__ import annotations

import pytest

from app.services.gmail_service import ACCOUNT_STATEMENT_RE, NON_STATEMENT_RE


@pytest.mark.parametrize(
    "filename",
    [
        "Most Important Terms & Conditions.pdf",
        "Audit Trail.pdf",
        "Credit Card Boiler Plate Without Video KYC Verification.pdf",
        "Welcome Kit.pdf",
    ],
)
def test_non_statement_documents_are_filtered(filename: str) -> None:
    assert NON_STATEMENT_RE.search(filename)


@pytest.mark.parametrize(
    "filename",
    [
        "4035XXXXXXXX9003_358548_Retail_Rubyx_NORM.pdf",
        "20261122.pdf",
        "Credit Card Statement.pdf",
    ],
)
def test_real_statements_are_kept(filename: str) -> None:
    assert not NON_STATEMENT_RE.search(filename)


@pytest.mark.parametrize(
    "filename",
    ["Application Form.pdf", "No-Due-Certificate.PDF", "No_Due_Letter.pdf"],
)
def test_forms_and_certificates_are_filtered(filename: str) -> None:
    assert NON_STATEMENT_RE.search(filename)


@pytest.mark.parametrize(
    ("sender", "filename"),
    [
        ("Bank of Maharashtra <mahaalert@mahabank.co.in>", "BOM_Statement_x.PDF"),
        ("Estatement <estatement@icici.bank.in>", "Statement_2026MTH10_223591031.pdf"),
    ],
)
def test_bank_account_statements_are_detected(sender: str, filename: str) -> None:
    assert ACCOUNT_STATEMENT_RE.search(f"{sender} {filename}")


def test_card_statements_are_not_account_statements() -> None:
    assert not ACCOUNT_STATEMENT_RE.search(
        "Estatement <estatement@icici.bank.in> 4035XXXXXXXX9003_358548_Retail_Rubyx_NORM.pdf"
    )
