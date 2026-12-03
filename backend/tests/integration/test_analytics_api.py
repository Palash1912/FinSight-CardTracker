"""Integration tests for year analytics endpoints (per-card months, overview, merchants)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.card import CreditCard
from app.models.transaction import Transaction
from app.models.user import User


def _card(user_id: uuid.UUID, issuer: str, last4: str) -> CreditCard:
    return CreditCard(
        user_id=user_id,
        issuer=issuer,
        card_name=f"{issuer} card",
        network="visa",
        last_four_digits=last4,
        billing_cycle_day=5,
        payment_due_days=20,
        credit_limit=Decimal("100000"),
        current_balance=Decimal("0"),
        annual_fee=Decimal("0"),
        status="active",
    )


def _txn(
    user_id: uuid.UUID,
    card_id: uuid.UUID,
    when: date,
    amount: str,
    *,
    desc: str,
    key: str | None,
    name: str | None,
    category: str = "Groceries",
    txn_type: str = "debit",
    status: str = "posted",
) -> Transaction:
    return Transaction(
        user_id=user_id,
        card_id=card_id,
        transaction_date=when,
        original_description=desc,
        cleaned_description=desc,
        merchant_name=name,
        merchant_key=key,
        category=category,
        amount=Decimal(amount),
        currency="INR",
        txn_type=txn_type,
        fingerprint=uuid.uuid4().hex,
        source="pdf_statement",
        status=status,
    )


async def test_analytics_year_endpoints(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as db:
        user = User(email="owner@finsight.local", display_name="Owner", is_active=True)
        db.add(user)
        await db.flush()
        hsbc = _card(user.id, "HSBC", "7069")
        icici = _card(user.id, "ICICI Bank", "1008")
        db.add_all([hsbc, icici])
        await db.flush()

        db.add_all(
            [
                # March on HSBC: two posted debits, one pending (excluded), one refund
                _txn(user.id, hsbc.id, date(2026, 3, 2), "1000.00", desc="BBNOW A",
                     key="BIGBASKET", name="BigBasket"),
                _txn(user.id, hsbc.id, date(2026, 3, 9), "500.00", desc="SWIGGY X",
                     key="SWIGGY", name="Swiggy", category="Dining"),
                _txn(user.id, hsbc.id, date(2026, 3, 10), "999.00", desc="PENDING",
                     key="SWIGGY", name="Swiggy", category="Dining", status="pending"),
                _txn(user.id, hsbc.id, date(2026, 3, 12), "200.00", desc="CASHBACK CREDIT",
                     key="CASHBACK", name="Cashback", category="Rewards", txn_type="credit"),
                # March on ICICI: same merchant under a different spelling
                _txn(user.id, icici.id, date(2026, 3, 20), "300.00",
                     desc="668529267472 BBNOW", key="BIGBASKET", name="BBNOW"),
                # February on ICICI, a bill payment that must not count as a refund
                _txn(user.id, icici.id, date(2026, 2, 1), "5000.00", desc="BBPS Payment received",
                     key="CARDPAYMENT", name="Card Payment", category="Payment",
                     txn_type="credit"),
                _txn(user.id, icici.id, date(2026, 2, 11), "700.00", desc="UBER",
                     key="UBER", name="Uber", category="Travel"),
            ]
        )
        await db.commit()
        hsbc_id = str(hsbc.id)
        icici_id = str(icici.id)

    resp = await api_client.get("/api/v1/analytics/monthly-by-card", params={"year": 2026})
    assert resp.status_code == 200
    rows = {(r["month"], r["card_id"]): r for r in resp.json()}
    march_hsbc = rows[("2026-03", hsbc_id)]
    assert Decimal(march_hsbc["total_spend"]) == Decimal("1500.00")  # pending excluded
    # The cashback credit is reported as cashback, not as a refund or credit
    assert Decimal(march_hsbc["total_credits"]) == Decimal("0")
    assert Decimal(march_hsbc["total_cashback"]) == Decimal("200.00")
    assert march_hsbc["transaction_count"] == 2
    assert Decimal(rows[("2026-03", icici_id)]["total_spend"]) == Decimal("300.00")
    feb_icici = rows[("2026-02", icici_id)]
    assert Decimal(feb_icici["total_credits"]) == Decimal("0")  # bill payment excluded
    assert Decimal(feb_icici["total_spend"]) == Decimal("700.00")

    overview_resp = await api_client.get(
        "/api/v1/analytics/year-overview", params={"year": 2026}
    )
    overview = overview_resp.json()
    assert Decimal(overview["total_spend"]) == Decimal("2500.00")
    assert Decimal(overview["total_credits"]) == Decimal("0")
    assert Decimal(overview["total_cashback"]) == Decimal("200.00")
    assert overview["active_cards"] == 2
    assert overview["highest_month"] == "2026-03"
    assert Decimal(overview["average_monthly_spend"]) == Decimal("1250.00")

    breakdown = (
        await api_client.get("/api/v1/analytics/merchant-breakdown", params={"year": 2026})
    ).json()
    keys = [b["merchant_key"] for b in breakdown]
    assert keys.count("BIGBASKET") == 1
    bigbasket = next(b for b in breakdown if b["merchant_key"] == "BIGBASKET")
    assert Decimal(bigbasket["total_spend"]) == Decimal("1300.00")
    assert bigbasket["transaction_count"] == 2
    assert sorted(bigbasket["cards"]) == ["HSBC ••7069", "ICICI Bank ••1008"]
    assert Decimal(bigbasket["monthly_spend"][2]) == Decimal("1300.00")
    assert len(bigbasket["monthly_spend"]) == 12
    assert breakdown[0]["merchant_key"] == "BIGBASKET"  # sorted by spend desc

    searched = (
        await api_client.get(
            "/api/v1/analytics/merchant-breakdown",
            params={"year": 2026, "search": "uber"},
        )
    ).json()
    assert [b["merchant_key"] for b in searched] == ["UBER"]

    by_key = await api_client.get(
        "/api/v1/transactions", params={"merchant_key": "BIGBASKET", "page_size": 50}
    )
    assert by_key.json()["total"] == 2
