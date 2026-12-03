"""Shared credit limits: cards from one issuer group count once."""

from decimal import Decimal

from app.services.credit_limits import limit_group_key, pooled_credit_limit


def test_icici_cards_share_one_limit() -> None:
    cards = [
        ("ICICI Bank", Decimal("560000")),
        ("ICICI Bank", Decimal("560000")),
        ("ICICI", Decimal("560000")),
    ]
    assert pooled_credit_limit(cards) == Decimal("560000")


def test_separate_issuers_still_add_up() -> None:
    cards = [
        ("Scapia", Decimal("336000")),
        ("Scapia", Decimal("336000")),
        ("HSBC", Decimal("439000")),
        ("Axis Bank", Decimal("280000")),
    ]
    assert pooled_credit_limit(cards) == Decimal("1055000")


def test_group_key_uses_first_word() -> None:
    assert limit_group_key("  ICICI Bank ") == "icici"
    assert limit_group_key("Scapia") == "scapia"
