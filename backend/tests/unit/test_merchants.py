"""Table-driven tests for merchant normalization using real statement strings."""

from __future__ import annotations

import pytest

from app.parsers.merchants import normalize_merchant
from app.parsers.normalizer import extract_merchant_and_category


@pytest.mark.parametrize(
    ("description", "key", "category"),
    [
        ("668201774809 INNOVATIVE RETAIL CONCE", "BIGBASKET", "Groceries"),
        ("134639839357 Innovative Retail Conce", "BIGBASKET", "Groceries"),
        ("INNOVATIVERETAILCO BENGALURU IN", "BIGBASKET", "Groceries"),
        ("668529267472 BBNOW", "BIGBASKET", "Groceries"),
        ("667017673676 BLINK COMMERCE PRIVATE", "BLINKIT", "Groceries"),
        ("667331356138 BLINKIT COMMERCE PRIVAT", "BLINKIT", "Groceries"),
        ("174835765477 Bundl technologies priv", "SWIGGY", "Dining"),
        ("120930371981 Swiggy Ltd", "SWIGGY", "Dining"),
        ("185146688381 ZEPTONOW", "ZEPTO", "Groceries"),
        ("103508903581 Zepto", "ZEPTO", "Groceries"),
        ("AMAZONPAYINDIAPRIVAT Bengaluru IN", "AMAZONPAY", "Shopping"),
        ("STAYBRIDGE SUITES FINA DUBAI AE* 0 9198.3 AED", "STAYBRIDGESUITES", "Travel"),
    ],
)
def test_known_merchants_group_to_one_key(description: str, key: str, category: str) -> None:
    info = normalize_merchant(description, "debit")
    assert info.key == key
    assert info.category == category


def test_word_split_description_collapses_to_one_key() -> None:
    info = normalize_merchant("663400456903-TEA ESSE NCE CAFE IN", "debit")
    assert info.key == "TEAESSENCECAFE"
    assert info.category == "Uncategorized"


@pytest.mark.parametrize("description", ["666609094194 BALA RANI", "667231156062 BALA RANI"])
def test_unknown_merchant_same_key_across_reference_numbers(description: str) -> None:
    info = normalize_merchant(description, "debit")
    assert info.key == "BALARANI"
    assert info.name == "Bala Rani"
    assert info.category == "Uncategorized"


def test_credit_bbps_is_payment() -> None:
    info = normalize_merchant("BBPS PMT", "credit")
    assert info.category == "Payment"


def test_upi_debit_is_never_payment() -> None:
    info = normalize_merchant("UPI-666121367229 VINAYAK", "debit")
    assert info.category != "Payment"
    assert info.key == "VINAYAK"


def test_cashback_credit_is_rewards() -> None:
    info = normalize_merchant("CASHBACK CREDIT", "credit")
    assert info.category == "Rewards"


def test_legacy_extract_returns_none_for_unknown() -> None:
    assert extract_merchant_and_category("UNKNOWN LOCAL STORE") == (None, "Uncategorized")
    assert extract_merchant_and_category("UBER INDIA TECHNOLOGIES") == ("Uber", "Travel")


def test_very_long_unknown_description_fits_column() -> None:
    info = normalize_merchant("X" * 40 + " " + "Y" * 200 + " ABC", "debit")
    assert len(info.key) <= 120
    assert len(info.name) <= 255


@pytest.mark.parametrize(
    ("description", "key"),
    [
        ("MSW*INTERGLOBE AVIATIO,PUNE", "INDIGO"),
        ("MC DONALDS,PUNE", "MCDONALDS"),
        ("STAR BAZAAR,PUNE DEPT STORES", "STARBAZAAR"),
    ],
)
def test_brand_variants_share_a_key(description: str, key: str) -> None:
    assert normalize_merchant(description, "debit").key == key
