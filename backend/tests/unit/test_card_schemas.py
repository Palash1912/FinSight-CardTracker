"""Validation tests for card request schemas."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.card import CardCreate, CardUpdate


def _valid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "issuer": "ICICI Bank",
        "card_name": "Amazon Pay",
        "network": "visa",
        "last_four_digits": "1234",
        "billing_cycle_day": 15,
        "payment_due_days": 20,
        "credit_limit": "150000",
    }
    payload.update(overrides)
    return payload


def test_valid_create_payload_is_accepted() -> None:
    card = CardCreate.model_validate(_valid_payload())
    assert card.credit_limit == Decimal("150000")
    assert card.current_balance == Decimal("0")


@pytest.mark.parametrize(
    "overrides",
    [
        {"last_four_digits": "12345"},  # too long
        {"last_four_digits": "12a4"},  # not digits
        {"network": "discover"},  # unsupported network
        {"billing_cycle_day": 29},  # avoid month-end ambiguity
        {"payment_due_days": 0},
        {"credit_limit": "0"},  # must be positive
        {"current_balance": "-1"},  # balance cannot be negative
        {"credit_limit": "1.123456"},  # more than 4 decimal places
    ],
)
def test_invalid_create_payloads_are_rejected(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        CardCreate.model_validate(_valid_payload(**overrides))


def test_update_accepts_partial_payload() -> None:
    update = CardUpdate.model_validate({"card_name": "Amazon Pay Gold"})
    assert update.model_dump(exclude_unset=True) == {"card_name": "Amazon Pay Gold"}


def test_update_rejects_explicit_null_for_required_field() -> None:
    with pytest.raises(ValidationError):
        CardUpdate.model_validate({"credit_limit": None})


def test_update_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        CardUpdate.model_validate({"card_number": "4111111111111111"})


def test_card_read_dates_computation() -> None:
    import uuid
    from datetime import date, datetime

    from app.models.card import CreditCard
    from app.schemas.card import CardRead

    card = CreditCard(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        issuer="ICICI Bank",
        card_name="Rubyx Card",
        network="visa",
        last_four_digits="9003",
        billing_cycle_day=15,
        payment_due_days=18,
        credit_limit=Decimal("560000.00"),
        current_balance=Decimal("2183.01"),
        annual_fee=Decimal("0"),
        status="active",
        created_at=datetime.now(),
    )
    as_of = date(2026, 11, 18)
    # Without explicit latest statement dates (mathematical fallback)
    read_default = CardRead.from_card(card, as_of)
    assert read_default.current_statement_date == date(2026, 11, 15)
    assert read_default.current_due_date == date(2026, 12, 3)
    assert read_default.next_statement_date == date(2026, 12, 15)
    assert read_default.next_due_date == date(2027, 1, 2)

    # With explicit latest statement dates
    read_explicit = CardRead.from_card(
        card,
        as_of,
        latest_statement_date=date(2026, 11, 15),
        latest_due_date=date(2026, 12, 3),
    )
    assert read_explicit.current_statement_date == date(2026, 11, 15)
    assert read_explicit.current_due_date == date(2026, 12, 3)
    assert read_explicit.credit_limit == Decimal("560000.00")
    assert read_explicit.available_credit == Decimal("557816.99")
