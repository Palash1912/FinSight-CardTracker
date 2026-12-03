"""Transaction management service."""

from __future__ import annotations

import re
import uuid
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.statement import Statement
from app.models.transaction import Transaction
from app.parsers.merchants import UNCATEGORIZED, normalize_merchant
from app.schemas.transaction import TransactionFilterParams, TransactionUpdate


def merchant_key_for_name(name: str) -> str:
    """Grouping key for a user-supplied merchant name (upper-case alphanumerics)."""
    return re.sub(r"[^A-Z0-9]", "", name.upper())[:120]


def is_manual_edit(tx: Transaction) -> bool:
    return bool((tx.original_values or {}).get("manual_edit"))


class TransactionNotFoundError(Exception):
    """Transaction not found."""


class TransactionService:
    """Handles querying and editing transactions."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_transactions(
        self, user_id: uuid.UUID, params: TransactionFilterParams
    ) -> tuple[list[Transaction], int]:
        """Query transactions with filtering and pagination."""
        stmt = select(Transaction).where(Transaction.user_id == user_id)

        if params.card_id:
            stmt = stmt.where(Transaction.card_id == params.card_id)
        if params.statement_id:
            stmt = stmt.where(Transaction.statement_id == params.statement_id)
        if params.category:
            stmt = stmt.where(Transaction.category == params.category)
        if params.merchant:
            stmt = stmt.where(Transaction.merchant_name == params.merchant)
        if params.merchant_key:
            stmt = stmt.where(Transaction.merchant_key == params.merchant_key)
        if params.txn_type:
            stmt = stmt.where(Transaction.txn_type == params.txn_type)
        if params.date_basis == "statement":
            # Billing-cycle filter: a charge belongs to the month of the statement it appears on.
            stmt = stmt.outerjoin(Statement, Statement.id == Transaction.statement_id)
            date_col = func.coalesce(Statement.statement_date, Transaction.transaction_date)
        else:
            date_col = Transaction.transaction_date
        if params.start_date:
            stmt = stmt.where(date_col >= params.start_date)
        if params.end_date:
            stmt = stmt.where(date_col <= params.end_date)
        if params.search:
            search_pattern = f"%{params.search.strip()}%"
            stmt = stmt.where(
                Transaction.cleaned_description.ilike(search_pattern)
                | Transaction.merchant_name.ilike(search_pattern)
            )

        # Count total
        count_res = await self.db.execute(stmt)
        all_matches = count_res.scalars().all()
        total_count = len(all_matches)

        # Order & paginate
        stmt = stmt.order_by(Transaction.transaction_date.desc(), Transaction.created_at.desc())
        offset = (params.page - 1) * params.page_size
        stmt = stmt.offset(offset).limit(params.page_size)

        res = await self.db.execute(stmt)
        return list(res.scalars().all()), total_count

    async def get_transaction(self, user_id: uuid.UUID, txn_id: uuid.UUID) -> Transaction:
        res = await self.db.execute(
            select(Transaction).where(Transaction.id == txn_id, Transaction.user_id == user_id)
        )
        tx = res.scalar_one_or_none()
        if not tx:
            raise TransactionNotFoundError("Transaction not found.")
        return tx

    async def update_transaction(
        self, user_id: uuid.UUID, txn_id: uuid.UUID, update_data: TransactionUpdate
    ) -> Transaction:
        tx = await self.get_transaction(user_id, txn_id)

        if update_data.cleaned_description is not None:
            tx.cleaned_description = update_data.cleaned_description
        manual = False
        if update_data.merchant_name is not None:
            tx.merchant_name = update_data.merchant_name
            # Renaming a merchant merges it into the group of that name
            tx.merchant_key = merchant_key_for_name(update_data.merchant_name) or tx.merchant_key
            manual = True
        if update_data.category is not None:
            tx.category = update_data.category
            manual = True
        if update_data.status is not None:
            tx.status = update_data.status
        if manual:
            # Reassign the dict so SQLAlchemy detects the JSON change; backfill skips these rows
            tx.original_values = {**(tx.original_values or {}), "manual_edit": True}

        await self.db.commit()
        await self.db.refresh(tx)
        return tx

    async def delete_transaction(self, user_id: uuid.UUID, txn_id: uuid.UUID) -> bool:
        tx = await self.get_transaction(user_id, txn_id)
        await self.db.delete(tx)
        await self.db.commit()
        return True

    async def recategorize(self, user_id: uuid.UUID, dry_run: bool = True) -> dict[str, Any]:
        """Recompute merchant name/key/category for non-manually-edited transactions.

        Unknown merchants share one display name per key: the most common proposed name.
        """
        rows = list(
            (await self.db.execute(select(Transaction).where(Transaction.user_id == user_id)))
            .scalars()
            .all()
        )

        scanned = len(rows)
        skipped = 0
        proposals: list[tuple[Transaction, dict[str, Any], dict[str, Any]]] = []
        unknown_names: dict[str, Counter[str]] = defaultdict(Counter)
        for tx in rows:
            if is_manual_edit(tx):
                skipped += 1
                continue
            info = normalize_merchant(tx.original_description, tx.txn_type)
            before = {
                "merchant_name": tx.merchant_name,
                "merchant_key": tx.merchant_key,
                "category": tx.category,
            }
            after = {
                "merchant_name": info.name,
                "merchant_key": info.key,
                "category": info.category,
            }
            if info.category == UNCATEGORIZED:
                unknown_names[info.key][info.name] += 1
            proposals.append((tx, before, after))

        changed_rows: list[tuple[Transaction, dict[str, Any], dict[str, Any]]] = []
        for tx, before, after in proposals:
            if after["category"] == UNCATEGORIZED and after["merchant_key"] in unknown_names:
                after["merchant_name"] = unknown_names[after["merchant_key"]].most_common(1)[0][0]
            if after != before:
                changed_rows.append((tx, before, after))

        if not dry_run:
            for tx, _before, after in changed_rows:
                tx.merchant_name = after["merchant_name"]
                tx.merchant_key = after["merchant_key"]
                tx.category = after["category"]
            await self.db.commit()

        return {
            "scanned": scanned,
            "changed": len(changed_rows),
            "skipped_manual": skipped,
            "dry_run": dry_run,
            "sample": [
                {"id": str(tx.id), "description": tx.original_description, "before": b, "after": a}
                for tx, b, a in changed_rows[:20]
            ],
        }
