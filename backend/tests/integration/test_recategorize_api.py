"""Integration test: recategorize backfill leaves manually edited transactions alone."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.card import CreditCard
from app.models.transaction import Transaction
from app.models.user import User


async def test_recategorize_skips_manual_edits(
    api_client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as db:
        user = User(email="owner@finsight.local", display_name="Owner", is_active=True)
        db.add(user)
        await db.flush()
        card = CreditCard(
            user_id=user.id,
            issuer="ICICI Bank",
            card_name="Rubyx",
            network="visa",
            last_four_digits="1008",
            billing_cycle_day=5,
            payment_due_days=20,
            credit_limit=Decimal("100000"),
            current_balance=Decimal("0"),
            annual_fee=Decimal("0"),
            status="active",
        )
        db.add(card)
        await db.flush()

        def _tx(desc: str, manual: bool) -> Transaction:
            return Transaction(
                user_id=user.id,
                card_id=card.id,
                transaction_date=date(2026, 3, 4),
                original_description=desc,
                cleaned_description=desc,
                merchant_name=None,
                category="Uncategorized",
                amount=Decimal("100.00"),
                currency="INR",
                txn_type="debit",
                fingerprint=uuid.uuid4().hex,
                source="pdf_statement",
                status="posted",
                original_values={"manual_edit": True} if manual else {},
            )

        auto = _tx("668529267472 BBNOW", manual=False)
        manual = _tx("668529267473 BBNOW", manual=True)
        db.add_all([auto, manual])
        await db.commit()
        auto_id, manual_id = auto.id, manual.id

    resp = await api_client.post("/api/v1/transactions/recategorize?dry_run=false")
    assert resp.status_code == 200
    body = resp.json()
    assert body["skipped_manual"] == 1
    assert body["changed"] == 1

    async with session_factory() as db:
        rows = {
            t.id: t
            for t in (await db.execute(select(Transaction))).scalars().all()
        }
        assert rows[auto_id].merchant_key == "BIGBASKET"
        assert rows[auto_id].category == "Groceries"
        assert rows[manual_id].merchant_name is None
        assert rows[manual_id].category == "Uncategorized"
