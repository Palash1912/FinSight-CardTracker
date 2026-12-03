"""CRED bill-payment confirmations mask card numbers with bullets (•••• 0457)."""

from decimal import Decimal

from app.services.email_alerts import parse_card_alert


def test_cred_payment_confirmation_with_bullet_mask() -> None:
    subject = "your credit card bill payment was successful"
    body = (
        "Palash, here is your payment confirmation Your credit card payment was successful "
        "in 4.6 seconds Axis Bank •••• 0457 payment details amount paid ₹3,559.71 payment"
    )

    alert = parse_card_alert(subject, "CRED <noreply@cred.club>", body)

    assert alert is not None
    assert alert.kind == "payment"
    assert alert.amount == Decimal("3559.71")
    assert alert.card_last_four == "0457"
    assert alert.issuer == "Axis Bank"


def test_existing_x_mask_still_parses() -> None:
    alert = parse_card_alert(
        "Payment received",
        "alerts@axisbank.com",
        "Payment of ₹500 received on your card ending 0457",
    )

    assert alert is not None
    assert alert.card_last_four == "0457"
