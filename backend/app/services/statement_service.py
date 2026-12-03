"""Statement ingestion, parsing, deduplication, and reconciliation service."""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.models.card import CreditCard
from app.models.reward import StatementRewardBalance
from app.models.statement import Statement
from app.models.transaction import Transaction
from app.parsers.base import ParsedStatementData
from app.parsers.detector import EncryptedPDFError, detect_and_parse
from app.parsers.merchants import UNCATEGORIZED, normalize_merchant
from app.parsers.normalizer import (
    clean_description,
    generate_fingerprint,
)
from app.schemas.statement import StatementConfirmRequest, StatementReviewDetail
from app.schemas.transaction import TransactionRead
from app.storage.base import StorageProvider


class StatementError(Exception):
    """Base exception for statement operations."""


class DuplicateStatementError(StatementError):
    """Uploaded statement has already been imported."""


class StatementNotFoundError(StatementError):
    """Statement was not found."""


class PasswordProtectedPDFError(StatementError):
    """Raised when a PDF requires a password or an incorrect password was given."""

    def __init__(self, message: str, *, is_wrong_password: bool = False) -> None:
        super().__init__(message)
        self.is_wrong_password = is_wrong_password


class CardMatchError(StatementError):
    """Could not identify or associate a card for this statement."""


class StatementService:
    """Orchestrates PDF validation, storage, parsing, deduplication, and import."""

    def __init__(
        self,
        db: AsyncSession,
        storage: StorageProvider,
        settings: Settings,
    ) -> None:
        self.db = db
        self.storage = storage
        self.settings = settings

    async def upload_and_process(
        self,
        user_id: uuid.UUID,
        file_bytes: bytes,
        file_name: str,
        card_id: uuid.UUID | None = None,
        pdf_password: str | None = None,
    ) -> StatementReviewDetail:
        """Process an uploaded statement PDF through the ingestion pipeline."""
        # 1. Size validation
        max_bytes = self.settings.max_upload_size_mb * 1024 * 1024
        if len(file_bytes) > max_bytes:
            raise StatementError(
                f"File size exceeds maximum allowed limit of {self.settings.max_upload_size_mb} MB"
            )

        # 2. SHA-256 Duplicate Check
        file_hash = hashlib.sha256(file_bytes).hexdigest()
        existing_res = await self.db.execute(
            select(Statement).where(
                Statement.user_id == user_id,
                Statement.file_hash_sha256 == file_hash,
                Statement.status != "rejected",
            )
        )
        existing = existing_res.scalar_one_or_none()
        if existing:
            if existing.status == "pending_review":
                # Seamless re-upload: replace previously unconfirmed pending statement
                await self.delete_statement(user_id=user_id, statement_id=existing.id)
            else:
                raise DuplicateStatementError(
                    "This exact statement PDF has already been uploaded."
                )

        # 3. Text Extraction & Bank Parser Detection
        try:
            parsed_data, parser_name = detect_and_parse(file_bytes, password=pdf_password)
        except EncryptedPDFError as exc:
            raise PasswordProtectedPDFError(
                str(exc), is_wrong_password=exc.is_wrong_password
            ) from exc
        except Exception as exc:
            raise StatementError(f"Failed to read or parse PDF: {exc}") from exc

        # 4. Resolve Target Credit Card
        target_card: CreditCard | None = None

        # Fallback card_last_four from filename if not in text or if placeholder
        fn_m = re.search(r"(\d{4})[xX*]{4,12}(\d{4})", file_name) or re.search(
            r"[xX*]+[^\d\n]*?(\d{4})(?!\d)", file_name
        )
        fn_last4 = None
        if fn_m:
            fn_last4 = (
                fn_m.group(2)
                if (len(fn_m.groups()) >= 2 and fn_m.group(2))
                else fn_m.group(1)
            )

        if not parsed_data.card_last_four or parsed_data.card_last_four == "6767":
            if fn_last4:
                parsed_data.card_last_four = fn_last4

        if card_id:
            res = await self.db.execute(
                select(CreditCard).where(
                    CreditCard.id == card_id,
                    CreditCard.user_id == user_id,
                )
            )
            target_card = res.scalar_one_or_none()
            if not target_card:
                raise CardMatchError("Specified credit card not found or access denied.")
        elif parsed_data.card_last_four:
            # Auto-match by last 4 digits
            # Several active rows can share the same last four (duplicates created by earlier
            # imports). Prefer the card that already has statements, then the oldest, so a new
            # statement attaches to the real card instead of an empty duplicate.
            stmt_count = (
                select(func.count(Statement.id))
                .where(Statement.card_id == CreditCard.id)
                .correlate(CreditCard)
                .scalar_subquery()
            )
            res = await self.db.execute(
                select(CreditCard)
                .where(
                    CreditCard.user_id == user_id,
                    CreditCard.last_four_digits == parsed_data.card_last_four,
                    CreditCard.status == "active",
                )
                .order_by(stmt_count.desc(), CreditCard.created_at.asc())
            )
            target_card = res.scalars().first()

            # Self-healing: if user has an erroneous card '6767', repair it in place
            if not target_card and parsed_data.card_last_four:
                res_repair = await self.db.execute(
                    select(CreditCard).where(
                        CreditCard.user_id == user_id,
                        CreditCard.last_four_digits == "6767",
                        CreditCard.status == "active",
                    )
                )
                repair_card = res_repair.scalar_one_or_none()
                if repair_card:
                    repair_card.last_four_digits = parsed_data.card_last_four
                    if parsed_data.raw_metadata.get("card_product"):
                        repair_card.card_name = parsed_data.raw_metadata["card_product"]
                    await self.db.flush()
                    target_card = repair_card

        if not target_card:
            # Fetch user's active cards
            res = await self.db.execute(
                select(CreditCard).where(
                    CreditCard.user_id == user_id,
                    CreditCard.status == "active",
                )
            )
            active_cards = res.scalars().all()

            if not active_cards or parsed_data.card_last_four:
                # Seamless onboarding: auto-create card from statement if missing
                target_card = await self._auto_create_card(
                    user_id=user_id,
                    parsed_data=parsed_data,
                    file_name=file_name,
                )
            elif len(active_cards) == 1:
                target_card = active_cards[0]
            else:
                raise CardMatchError(
                    "Multiple cards detected. Please explicitly select the target credit card."
                )

        # Update target_card with metadata from statement (credit limit, cycle dates)
        if target_card:
            if parsed_data.credit_limit and parsed_data.credit_limit > 0:
                target_card.credit_limit = parsed_data.credit_limit
            if parsed_data.statement_date:
                target_card.billing_cycle_day = min(max(parsed_data.statement_date.day, 1), 28)
            if parsed_data.statement_date and parsed_data.due_date:
                diff = (parsed_data.due_date - parsed_data.statement_date).days
                if 1 <= diff <= 60:
                    target_card.payment_due_days = diff
            self.db.add(target_card)

        # 5. Save Raw PDF to Secure Storage
        dest_path = f"statements/{user_id}/{target_card.id}/{file_hash[:16]}_{file_name}"
        saved_rel_path = await self.storage.save(file_bytes, dest_path)

        # Fallback dates if parser couldn't detect them
        stmt_date = parsed_data.statement_date or date.today()
        due_date = parsed_data.due_date or date.today()

        # 6. Create Statement in pending_review status
        statement = Statement(
            user_id=user_id,
            card_id=target_card.id,
            statement_date=stmt_date,
            due_date=due_date,
            period_start=parsed_data.period_start,
            period_end=parsed_data.period_end,
            total_amount_due=parsed_data.total_amount_due or Decimal("0"),
            minimum_amount_due=parsed_data.minimum_amount_due or Decimal("0"),
            opening_balance=parsed_data.opening_balance or Decimal("0"),
            closing_balance=parsed_data.closing_balance or Decimal("0"),
            total_credits=parsed_data.total_credits or Decimal("0"),
            total_debits=parsed_data.total_debits or Decimal("0"),
            file_hash_sha256=file_hash,
            file_path=saved_rel_path,
            file_name=file_name,
            file_size_bytes=len(file_bytes),
            parser_used=parser_name,
            status="pending_review",
        )
        self.db.add(statement)
        await self.db.flush()

        reward_box = parsed_data.raw_metadata.get("reward_box")
        if reward_box:
            self.db.add(
                StatementRewardBalance(
                    user_id=user_id,
                    card_id=target_card.id,
                    statement_id=statement.id,
                    **{k: Decimal(v) for k, v in reward_box.items()},  # missing keys stay null
                )
            )

        # 7. Normalize & Deduplicate Transactions
        created_transactions: list[Transaction] = []
        common_names: dict[str, str | None] = {}
        # Statements that list several cards (e.g. ICICI) name the card per row. Route each row to
        # that card when the user has it; otherwise keep the statement's card.
        cards_res = await self.db.execute(
            select(CreditCard).where(
                CreditCard.user_id == user_id,
                CreditCard.issuer == target_card.issuer,
                CreditCard.status == "active",
            )
        )
        cards_by_last4 = {c.last_four_digits: c for c in cards_res.scalars().all()}
        for raw_tx in parsed_data.transactions:
            row_card = cards_by_last4.get(raw_tx.card_last_four or "", target_card)
            cleaned = clean_description(raw_tx.description)
            info = normalize_merchant(raw_tx.description, raw_tx.txn_type)
            merchant, category = info.name, info.category
            if category == UNCATEGORIZED:
                # Keep one display name per unknown merchant key across statements
                if info.key not in common_names:
                    common_names[info.key] = await self._most_common_merchant_name(
                        user_id, info.key
                    )
                merchant = common_names[info.key] or merchant
            fp = generate_fingerprint(
                card_id=row_card.id,
                txn_date=raw_tx.date,
                amount=raw_tx.amount,
                txn_type=raw_tx.txn_type,
                cleaned_desc=cleaned,
            )

            # Check if this exact transaction was already imported previously
            fp_exists = await self.db.execute(
                select(Transaction.id)
                .where(
                    Transaction.card_id == row_card.id,
                    Transaction.fingerprint == fp,
                    Transaction.status.in_(["posted", "reconciled"]),
                )
                .limit(1)
            )
            if fp_exists.first() is not None:
                # Skip duplicate
                continue

            tx = Transaction(
                user_id=user_id,
                card_id=row_card.id,
                statement_id=statement.id,
                transaction_date=raw_tx.date,
                posting_date=raw_tx.posting_date,
                original_description=raw_tx.description,
                cleaned_description=cleaned,
                merchant_name=merchant,
                merchant_key=info.key,
                category=category,
                amount=raw_tx.amount,
                currency="INR",
                txn_type=raw_tx.txn_type,
                fingerprint=fp,
                source="pdf_statement",
                status="pending",
                card_last_four=raw_tx.card_last_four,
                source_page=raw_tx.source_page,
                source_row=raw_tx.source_row,
                original_values={
                    "raw_text": raw_tx.raw_text,
                    "raw_desc": raw_tx.description,
                    "raw_amount": str(raw_tx.amount),
                },
            )
            self.db.add(tx)
            created_transactions.append(tx)

        await self.db.commit()
        await self.db.refresh(statement)

        # Check reconciliation
        calc_net = (parsed_data.total_debits or Decimal("0")) - (
            parsed_data.total_credits or Decimal("0")
        )
        opening = parsed_data.opening_balance or Decimal("0")
        calc_net_with_opening = opening + calc_net

        matched = False
        # "is not None": a statement that clears to zero due must still be reconciled.
        if parsed_data.total_amount_due is not None:
            target = parsed_data.total_amount_due
            if abs(calc_net_with_opening - target) < Decimal("1.00"):
                matched = True
                calc_net = calc_net_with_opening
            elif abs(calc_net - target) < Decimal("1.00"):
                matched = True

        return StatementReviewDetail(
            id=statement.id,
            user_id=statement.user_id,
            card_id=statement.card_id,
            statement_date=statement.statement_date,
            due_date=statement.due_date,
            period_start=statement.period_start,
            period_end=statement.period_end,
            total_amount_due=statement.total_amount_due,
            minimum_amount_due=statement.minimum_amount_due,
            opening_balance=statement.opening_balance,
            closing_balance=statement.closing_balance,
            total_credits=statement.total_credits,
            total_debits=statement.total_debits,
            file_name=statement.file_name,
            file_size_bytes=statement.file_size_bytes,
            parser_used=statement.parser_used,
            status="pending_review",
            error_message=None,
            created_at=statement.created_at,
            updated_at=statement.updated_at,
            transactions=[TransactionRead.model_validate(t) for t in created_transactions],
            reconciliation_matched=matched,
            net_calculated=calc_net,
        )

    async def _most_common_merchant_name(self, user_id: uuid.UUID, merchant_key: str) -> str | None:
        """Most frequent display name already stored for a merchant key (or None)."""
        res = await self.db.execute(
            select(Transaction.merchant_name, func.count(Transaction.id).label("n"))
            .where(
                Transaction.user_id == user_id,
                Transaction.merchant_key == merchant_key,
                Transaction.merchant_name.is_not(None),
            )
            .group_by(Transaction.merchant_name)
            .order_by(func.count(Transaction.id).desc())
            .limit(1)
        )
        row = res.first()
        return row[0] if row else None

    async def ingest_pdf(
        self,
        user_id: uuid.UUID,
        file_bytes: bytes,
        file_name: str,
        card_id: uuid.UUID | None = None,
        pdf_password: str | None = None,
    ) -> StatementReviewDetail:
        """Alias for upload_and_process used by external ingestors (e.g. Gmail sync)."""
        return await self.upload_and_process(
            user_id=user_id,
            file_bytes=file_bytes,
            file_name=file_name,
            card_id=card_id,
            pdf_password=pdf_password,
        )

    async def _auto_create_card(
        self,
        user_id: uuid.UUID,
        parsed_data: ParsedStatementData,
        file_name: str,
    ) -> CreditCard:
        """Automatically provisions a credit card from statement metadata when no card matches."""
        issuer = parsed_data.issuer or "Credit Card"

        # Determine last four digits
        last_four = parsed_data.card_last_four
        if not last_four or not last_four.isdigit() or len(last_four) != 4 or last_four == "6767":
            fn_m = re.search(r"(\d{4})[xX*]{4,12}(\d{4})", file_name) or re.search(
                r"[xX*]+[^\d\n]*?(\d{4})(?!\d)", file_name
            )
            if fn_m and len(fn_m.groups()) >= 2 and fn_m.group(2):
                last_four = fn_m.group(2)
            elif fn_m:
                last_four = fn_m.group(1)
            else:
                last_four = "0000"

        # Determine card network from card number prefix in filename or metadata
        explicit_network = parsed_data.raw_metadata.get("network")
        network = explicit_network or "visa"
        card_prefix_match = None
        if not explicit_network:
            card_prefix_match = re.search(r"\b(\d{4,6})[*xX]{4,}", file_name)
            if not card_prefix_match and parsed_data.raw_metadata.get("card_number_raw"):
                card_prefix_match = re.search(
                    r"\b(\d{4,6})[*xX]{4,}", parsed_data.raw_metadata["card_number_raw"]
                )

        if card_prefix_match:
            first_digit = card_prefix_match.group(1)[0]
            first_two = card_prefix_match.group(1)[:2]
            if first_digit == "4":
                network = "visa"
            elif first_digit == "5" or first_two in ("22", "23", "24", "25", "26", "27"):
                network = "mastercard"
            elif first_two in ("34", "37"):
                network = "amex"
            elif first_two in ("60", "65", "81", "82", "50"):
                network = "rupay"
            elif first_two in ("36", "38"):
                network = "diners_club"

        # Determine card product name
        card_product = parsed_data.raw_metadata.get("card_product")
        if card_product:
            card_name = card_product
        else:
            card_name = f"{issuer} Credit Card"
            lower_fn = file_name.lower()
            for known_name in (
                "rubyx", "sapphiro", "coral", "emeralde", "amazon pay",
                "regalia", "millennia", "infinia", "diners black", "tata neu",
                "magnus", "atlas", "ace", "flipkart", "simplyclick", "simplysave", "aurum"
            ):
                if known_name in lower_fn:
                    card_name = f"{known_name.title()} Card"
                    break

        stmt_date = parsed_data.statement_date or date.today()
        due_date = parsed_data.due_date or date.today()
        billing_day = min(max(stmt_date.day, 1), 28)
        due_days = 20
        if due_date > stmt_date:
            due_days = min(max((due_date - stmt_date).days, 15), 60)

        credit_limit = Decimal("100000.00")
        if parsed_data.credit_limit and parsed_data.credit_limit > 0:
            credit_limit = parsed_data.credit_limit
        elif parsed_data.total_amount_due and parsed_data.total_amount_due > Decimal("50000"):
            credit_limit = (parsed_data.total_amount_due * 2).quantize(Decimal("1.0000"))

        card = CreditCard(
            user_id=user_id,
            issuer=issuer,
            card_name=card_name,
            network=network,
            last_four_digits=last_four,
            billing_cycle_day=billing_day,
            payment_due_days=due_days,
            credit_limit=credit_limit,
            current_balance=parsed_data.total_amount_due or Decimal("0"),
            annual_fee=Decimal("0"),
            status="active",
        )
        self.db.add(card)
        await self.db.flush()
        return card

    async def get_statement_review(
        self, user_id: uuid.UUID, statement_id: uuid.UUID
    ) -> StatementReviewDetail:
        """Fetch statement and its staged transactions for review."""
        res = await self.db.execute(
            select(Statement)
            .options(selectinload(Statement.transactions))
            .where(
                Statement.id == statement_id,
                Statement.user_id == user_id,
            )
        )
        statement = res.scalar_one_or_none()
        if not statement:
            raise StatementNotFoundError("Statement not found.")

        calc_net = statement.total_debits - statement.total_credits
        opening = statement.opening_balance or Decimal("0")
        calc_net_with_opening = opening + calc_net

        matched = False
        if statement.total_amount_due is not None:
            target = statement.total_amount_due
            if abs(calc_net_with_opening - target) < Decimal("1.00"):
                matched = True
                calc_net = calc_net_with_opening
            elif abs(calc_net - target) < Decimal("1.00"):
                matched = True

        return StatementReviewDetail(
            id=statement.id,
            user_id=statement.user_id,
            card_id=statement.card_id,
            statement_date=statement.statement_date,
            due_date=statement.due_date,
            period_start=statement.period_start,
            period_end=statement.period_end,
            total_amount_due=statement.total_amount_due,
            minimum_amount_due=statement.minimum_amount_due,
            opening_balance=statement.opening_balance,
            closing_balance=statement.closing_balance,
            total_credits=statement.total_credits,
            total_debits=statement.total_debits,
            file_name=statement.file_name,
            file_size_bytes=statement.file_size_bytes,
            parser_used=statement.parser_used,
            status=statement.status,  # type: ignore[arg-type]
            error_message=statement.error_message,
            created_at=statement.created_at,
            updated_at=statement.updated_at,
            transactions=[TransactionRead.model_validate(t) for t in statement.transactions],
            reconciliation_matched=matched,
            net_calculated=calc_net,
        )

    async def confirm_statement(
        self,
        user_id: uuid.UUID,
        statement_id: uuid.UUID,
        req: StatementConfirmRequest,
    ) -> Statement:
        """Confirm reviewed transactions, update card balance, and finalize import."""
        res = await self.db.execute(
            select(Statement)
            .options(selectinload(Statement.transactions))
            .where(
                Statement.id == statement_id,
                Statement.user_id == user_id,
            )
        )
        statement = res.scalar_one_or_none()
        if not statement:
            raise StatementNotFoundError("Statement not found.")

        # Remove excluded transactions
        if req.excluded_transaction_ids:
            await self.db.execute(
                delete(Transaction).where(
                    Transaction.statement_id == statement.id,
                    Transaction.id.in_(req.excluded_transaction_ids),
                )
            )

        # Transition transactions to posted
        for tx in statement.transactions:
            if tx.id not in req.excluded_transaction_ids:
                tx.status = "posted"

        statement.status = "imported"

        # Update card balance and cycle dates if statement is confirmed
        card_res = await self.db.execute(
            select(CreditCard).where(CreditCard.id == statement.card_id)
        )
        card = card_res.scalar_one_or_none()
        if card:
            # Check if there is already a newer statement imported for this card
            newer_stmt_exists = await self.db.scalar(
                select(Statement.id)
                .where(
                    Statement.card_id == card.id,
                    Statement.status == "imported",
                    Statement.id != statement.id,
                    Statement.statement_date > statement.statement_date,
                )
                .limit(1)
            )
            # Only update current card balance and billing parameters
            # if this is the newest statement for this card
            if not newer_stmt_exists:
                if req.update_card_balance and statement.total_amount_due > 0:
                    card.current_balance = statement.total_amount_due
                if statement.statement_date:
                    card.billing_cycle_day = min(max(statement.statement_date.day, 1), 28)
                if statement.due_date and statement.statement_date:
                    diff = (statement.due_date - statement.statement_date).days
                    if 1 <= diff <= 60:
                        card.payment_due_days = diff
                self.db.add(card)

        await self.db.commit()
        await self.db.refresh(statement)

        # Automatically calculate rewards for newly confirmed statement transactions
        try:
            from app.services.reward_reconciliation import RewardReconciliationService
            await RewardReconciliationService.reconcile(
                self.db, user_id=user_id, statement_id=statement.id, force_recalculate=False
            )
        except Exception:
            # Non-blocking if rewards program not yet configured
            pass

        return statement

    async def list_statements(
        self, user_id: uuid.UUID, card_id: uuid.UUID | None = None
    ) -> list[Statement]:
        """List statements with optional card filter."""
        stmt = select(Statement).where(Statement.user_id == user_id)
        if card_id:
            stmt = stmt.where(Statement.card_id == card_id)
        stmt = stmt.order_by(Statement.statement_date.desc())
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def delete_statement(self, user_id: uuid.UUID, statement_id: uuid.UUID) -> bool:
        """Rollback and delete statement, stored file, and associated transactions."""
        res = await self.db.execute(
            select(Statement).where(
                Statement.id == statement_id,
                Statement.user_id == user_id,
            )
        )
        statement = res.scalar_one_or_none()
        if not statement:
            raise StatementNotFoundError("Statement not found.")

        # Delete from disk
        await self.storage.delete(statement.file_path)

        # Delete statement (cascades transactions in DB)
        await self.db.delete(statement)
        await self.db.commit()
        return True
