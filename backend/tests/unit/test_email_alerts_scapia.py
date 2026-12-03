"""Scapia 'repayment is successful' e-mails are payment alerts without a card number."""

from decimal import Decimal

from app.services.email_alerts import parse_card_alert

SENDER = "Scapia Federal Credit Card <scapiacards@federalbank.co.in>"
BODY = (
    "Repayment successful! We've received your payment of ₹540.00 towards your Scapia Federal "
    "Credit Card. Check the Scapia app to view your updated balance. Need help? Head to Support "
    "on the Scapia app or call 18002961199."
)


def test_scapia_repayment_email_is_a_payment_alert() -> None:
    alert = parse_card_alert("Your repayment is successful", SENDER, BODY)
    assert alert is not None
    assert alert.kind == "payment"
    assert alert.amount == Decimal("540.00")
    assert alert.card_last_four is None
    assert alert.issuer == "Scapia"


def test_scapia_spend_alert_is_still_ignored() -> None:
    body = "Your Scapia card was used for a transaction of ₹1,200.00 at Starbucks."
    assert parse_card_alert("Transaction alert", SENDER, body) is None


def test_non_scapia_alert_without_card_number_is_ignored() -> None:
    body = "We have received a payment of ₹540.00 towards your credit card."
    assert parse_card_alert("Payment received", "Some Bank <alerts@example.com>", body) is None
