"""Tests for payment / credit alert e-mail parsing and recording via Gmail sync."""

from __future__ import annotations

import base64
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.card import CreditCard
from app.models.email import EmailConnection, EmailImport
from app.models.payment import Payment
from app.models.statement import Statement
from app.models.user import User
from app.services.email_alerts import parse_card_alert
from app.services.gmail_service import (
    GmailService,
    _MessageMeta,
    _SyncCounters,
    extract_message_text,
)
from app.services.payment_service import PaymentService

HSBC_SUBJECT = "We have received credits on your HSBC credit card"
HSBC_SENDER = "HSBC India <alerts@mail.hsbc.bank.in>"
HSBC_BODY = (
    "Dear Customer, We have received credits of ₹ 400.00 on your HSBC credit card ending "
    "with 7069 on 24/11/2026. The amount has been adjusted against your outstanding balance. "
    "Kindly make the remaining payment of ₹ 7,236.24 within timeline to avoid any finance charges."
)


def test_hsbc_credit_alert() -> None:
    alert = parse_card_alert(HSBC_SUBJECT, HSBC_SENDER, HSBC_BODY)
    assert alert is not None
    assert alert.kind == "credit"
    assert alert.amount == Decimal("400.00")
    assert alert.card_last_four == "7069"
    assert alert.txn_date == date(2026, 11, 24)
    assert alert.issuer == "HSBC"


def test_icici_payment_alert() -> None:
    alert = parse_card_alert(
        "Payment received on your ICICI Bank Credit Card.",
        "credit_cards@icici.bank.in",
        "Dear Customer, Nov 26,2026 Greetings from ICICI Bank! We have received payment of "
        "INR 16,738.00 on your ICICI Bank Credit Card account 4315 XXXX XXXX 1008 on "
        "26-Nov-2026.",
    )
    assert alert is not None
    assert alert.kind == "payment"
    assert alert.amount == Decimal("16738.00")
    assert alert.card_last_four == "1008"
    assert alert.txn_date == date(2026, 11, 26)


def test_spend_and_otp_alerts_ignored() -> None:
    assert (
        parse_card_alert(
            "Transaction alert",
            "alerts@icicibank.com",
            "INR 500.00 spent using ICICI Bank Card XX1008 on 26-Nov-26 at AMAZON.",
        )
        is None
    )
    assert (
        parse_card_alert(
            "Your OTP", "alerts@hdfcbank.net", "OTP for Rs 500 at Amazon on card ending 5325"
        )
        is None
    )


def test_extract_message_text_from_html_part() -> None:
    html = "<html><body><p>We have received credits of &#8377; 400.00</p></body></html>"
    payload = {
        "mimeType": "multipart/alternative",
        "parts": [
            {
                "mimeType": "text/html",
                "body": {"data": base64.urlsafe_b64encode(html.encode()).decode().rstrip("=")},
            }
        ],
    }
    assert "received credits of ₹ 400.00" in extract_message_text(payload)


async def _seed(session: AsyncSession) -> tuple[User, CreditCard, EmailConnection]:
    user = User(email="owner@finsight.local", display_name="Owner", is_active=True)
    session.add(user)
    await session.flush()
    card = CreditCard(
        user_id=user.id,
        issuer="HSBC",
        card_name="HSBC RuPay Cashback Card",
        network="rupay",
        last_four_digits="7069",
        billing_cycle_day=22,
        payment_due_days=15,
        credit_limit=Decimal("439000"),
        current_balance=Decimal("7636.24"),
        annual_fee=Decimal("0"),
        status="active",
    )
    session.add(card)
    await session.flush()
    session.add(
        Statement(
            user_id=user.id,
            card_id=card.id,
            statement_date=date(2026, 11, 22),
            due_date=date(2026, 12, 7),
            total_amount_due=Decimal("7636.24"),
            minimum_amount_due=Decimal("100"),
            opening_balance=Decimal("5989.34"),
            closing_balance=Decimal("7636.24"),
            total_credits=Decimal("6389.34"),
            total_debits=Decimal("8036.24"),
            file_hash_sha256="a" * 64,
            file_path="statements/x.pdf",
            file_name="20261122.pdf",
            file_size_bytes=1,
            parser_used="hsbc",
            status="imported",
        )
    )
    conn = EmailConnection(user_id=user.id, email_address="me@gmail.com", provider="gmail")
    session.add(conn)
    await session.commit()
    return user, card, conn


def _meta(msg_id: str) -> _MessageMeta:
    return _MessageMeta(
        msg_id=msg_id,
        thread_id=None,
        sender=HSBC_SENDER,
        subject=HSBC_SUBJECT,
        received_at=datetime(2026, 11, 25, 4, 49),
    )


async def test_alert_sync_records_credit_once_and_updates_bill(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user, card, conn = await _seed(session)
        counters = _SyncCounters()

        await GmailService._process_alert(session, conn, _meta("m1"), HSBC_BODY, counters)
        # Same credit reported again (e.g. a reminder mail) must not double count.
        await GmailService._process_alert(session, conn, _meta("m2"), HSBC_BODY, counters)

        assert counters.credits_recorded == 1
        assert counters.duplicates_skipped == 1

        payments = list((await session.execute(select(Payment))).scalars())
        assert len(payments) == 1
        assert payments[0].payment_method == "card_credit"
        assert payments[0].amount == Decimal("400.00")

        await session.refresh(card)
        assert card.current_balance == Decimal("7236.24")

        bills = await PaymentService(session).get_cards_bill_status(user.id, date(2026, 11, 30))
        assert bills[0].status == "PARTIALLY_PAID"
        assert bills[0].remaining_balance == Decimal("7236.24")


async def test_alert_already_in_statement_does_not_change_balance(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        _, card, conn = await _seed(session)
        counters = _SyncCounters()
        old_body = HSBC_BODY.replace("24/11/2026", "02/11/2026")

        await GmailService._process_alert(session, conn, _meta("m-old"), old_body, counters)

        imp = (await session.execute(select(EmailImport))).scalar_one()
        assert imp.status == "covered_by_statement"
        assert (await session.execute(select(Payment))).first() is None
        await session.refresh(card)
        assert card.current_balance == Decimal("7636.24")
