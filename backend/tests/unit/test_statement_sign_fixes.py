"""Regression tests for sign/classification fixes that make unmatched statements reconcile."""

from __future__ import annotations

from decimal import Decimal

from app.parsers.axis import AxisStatementParser
from app.parsers.hdfc import HDFCStatementParser
from app.parsers.icici import ICICIStatementParser


def test_axis_credit_balance_is_negative():
    # Axis prints "141.00 Cr" for a credit balance; the due must reconcile as negative.
    assert AxisStatementParser._signed(Decimal("141.00"), "Cr") == Decimal("-141.00")
    assert AxisStatementParser._signed(Decimal("35335.79"), "Dr") == Decimal("35335.79")
    assert AxisStatementParser._signed(Decimal("7"), None) == Decimal("7")


def test_hdfc_negative_amount_is_parsed_as_credit():
    # HDFC prints a credit balance as "C-1,155.02".
    assert HDFCStatementParser()._parse_amount("C-1,155.02") == Decimal("-1155.02")
    assert HDFCStatementParser()._parse_amount("C16,400.00") == Decimal("16400.00")


def test_hdfc_merchant_with_payment_in_name_is_a_debit():
    text = (
        "Domestic Transactions\n"
        "27/07/2026| 09:18 Reliance Payment SolutThane + 8  C 548.00 l\n"
    )
    result = HDFCStatementParser().parse(text, [text])
    assert len(result.transactions) == 1
    assert result.transactions[0].txn_type == "debit"


def test_hdfc_bppy_payment_is_a_credit():
    text = (
        "Domestic Transactions\n"
        "05/08/2026| 12:29 BPPY PYMT DP216217HFUTSMIN3G6G (Ref# 427710435860116) +  C 9,389.00 l\n"
    )
    result = HDFCStatementParser().parse(text, [text])
    assert result.transactions[0].txn_type == "credit"


def test_icici_refund_without_cr_marker_is_a_debit():
    # On the statement totals, a refund transfer without the CR marker sits under purchases.
    text = "18/02/2026 12896668812 Refund Amt Transfer to Bank Acc XX3316 0 697.35\n"
    result = ICICIStatementParser().parse(text, [text])
    assert len(result.transactions) == 1
    assert result.transactions[0].txn_type == "debit"


def test_icici_emi_schedule_row_is_not_a_transaction():
    text = "18/03/2026 18/05/2026 3 12,180.95 2 8,338.00 4,169.00\n"
    result = ICICIStatementParser().parse(text, [text])
    assert result.transactions == []
