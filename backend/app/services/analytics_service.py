"""Deterministic SQL analytics service for spend breakdowns and dashboard metrics."""

from __future__ import annotations

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import Select, case, extract, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.card import CreditCard
from app.models.reward import RewardLedger, RewardRule, StatementRewardBalance
from app.models.statement import Statement
from app.models.transaction import Transaction
from app.schemas.analytics import (
    CardMonthSpendPoint,
    CardSpendPoint,
    CategorySpendPoint,
    DashboardSummary,
    MerchantSpendPoint,
    MerchantYearPoint,
    MonthlySpendPoint,
    OverallSummary,
    OverallYear,
    RewardDrillItem,
    RewardMonthPoint,
    StatementPointsItem,
    YearOverview,
)
from app.services.credit_limits import pooled_credit_limit
from app.services.payment_service import PaymentService

SPEND_STATUSES = ("posted", "reconciled")
UNCATEGORIZED = "Uncategorized"


def _dec_or_none(value: Decimal | None) -> Decimal | None:
    return None if value is None else Decimal(str(value))


@dataclass
class _MerchantAgg:
    first: date
    last: date
    total: Decimal = Decimal("0")
    count: int = 0
    months: list[Decimal] = field(default_factory=lambda: [Decimal("0")] * 12)


def _merchant_key_expr() -> Any:
    """Grouping key: merchant_key, falling back to the cleaned description for legacy rows."""
    return func.coalesce(Transaction.merchant_key, Transaction.cleaned_description)


def _is_payment_credit() -> Any:
    """Credits that are card bill payments rather than refunds/cashback."""
    return or_(
        Transaction.category == "Payment",
        Transaction.original_description.ilike("%PAYMENT%"),
        Transaction.original_description.ilike("%BBPS%"),
    )


Basis = Literal["statement", "transaction"]


def _cycle_date() -> Any:
    """Billing-cycle date: the statement a charge appears on, else the charge's own date."""
    return func.coalesce(Statement.statement_date, Transaction.transaction_date)


def _date_expr(basis: Basis) -> Any:
    return _cycle_date() if basis == "statement" else Transaction.transaction_date


def _with_statement(stmt: Select) -> Select:
    """Left-join statements so billing-cycle dates are available (charges may have no statement)."""
    return stmt.outerjoin(Statement, Statement.id == Transaction.statement_id)


def _is_cashback() -> Any:
    """Cashback / reward credits (e.g. Flipkart or HSBC cashback), not refunds or bill payments."""
    return or_(
        Transaction.original_description.ilike("%CASHBACK%"),
        Transaction.category == "Rewards",
    )


def _apply_year(stmt: Select, year: int, basis: Basis = "statement") -> Select:
    return stmt.where(extract("year", _date_expr(basis)) == year)


class AnalyticsService:
    """Calculates deterministic financial analytics via direct SQL queries."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_monthly_spend(
        self, user_id: uuid.UUID, card_id: uuid.UUID | None = None
    ) -> list[MonthlySpendPoint]:
        """Group debit spend by billing-cycle month (YYYY-MM)."""
        year_col = extract("year", _cycle_date()).label("txn_year")
        month_col = extract("month", _cycle_date()).label("txn_month")

        stmt = (
            select(
                year_col,
                month_col,
                func.coalesce(func.sum(Transaction.amount), Decimal("0")).label("total_spend"),
                func.count(Transaction.id).label("txn_count"),
            )
            .where(
                Transaction.user_id == user_id,
                Transaction.txn_type == "debit",
                Transaction.status.in_(["posted", "reconciled"]),
            )
            .select_from(Transaction)
            .outerjoin(Statement, Statement.id == Transaction.statement_id)
            .group_by(year_col, month_col)
            .order_by(year_col.asc(), month_col.asc())
        )

        if card_id:
            stmt = stmt.where(Transaction.card_id == card_id)

        res = await self.db.execute(stmt)
        rows = res.all()

        points: list[MonthlySpendPoint] = []
        for r in rows:
            yr = int(r.txn_year)
            mo = int(r.txn_month)
            points.append(
                MonthlySpendPoint(
                    month=f"{yr:04d}-{mo:02d}",
                    total_spend=Decimal(str(r.total_spend)),
                    transaction_count=int(r.txn_count),
                )
            )
        return points

    async def get_category_spend(
        self,
        user_id: uuid.UUID,
        start_date: date | None = None,
        end_date: date | None = None,
        card_id: uuid.UUID | None = None,
        basis: Basis = "statement",
    ) -> list[CategorySpendPoint]:
        """Spend breakdown by category."""
        stmt = select(
            Transaction.category,
            func.coalesce(func.sum(Transaction.amount), Decimal("0")).label("total_spend"),
        ).where(
            Transaction.user_id == user_id,
            Transaction.txn_type == "debit",
            Transaction.status.in_(["posted", "reconciled"]),
        )
        if basis == "statement":
            stmt = _with_statement(stmt)

        if card_id:
            stmt = stmt.where(Transaction.card_id == card_id)
        if start_date:
            stmt = stmt.where(_date_expr(basis) >= start_date)
        if end_date:
            stmt = stmt.where(_date_expr(basis) <= end_date)

        stmt = stmt.group_by(Transaction.category).order_by(func.sum(Transaction.amount).desc())

        res = await self.db.execute(stmt)
        rows = res.all()

        total_sum = sum((Decimal(str(r.total_spend)) for r in rows), Decimal("0"))

        points: list[CategorySpendPoint] = []
        for r in rows:
            spend = Decimal(str(r.total_spend))
            pct = float((spend / total_sum) * 100) if total_sum > 0 else 0.0
            points.append(
                CategorySpendPoint(
                    category=r.category,
                    total_spend=spend,
                    percentage=round(pct, 1),
                )
            )
        return points

    async def get_monthly_card_spend(
        self, user_id: uuid.UUID, year: int
    ) -> list[CardMonthSpendPoint]:
        """Debit spend, refunds and count per card per month for one calendar year."""
        year_col = extract("year", _cycle_date()).label("txn_year")
        month_col = extract("month", _cycle_date()).label("txn_month")
        is_debit = Transaction.txn_type == "debit"
        is_cashback = (Transaction.txn_type == "credit") & ~_is_payment_credit() & _is_cashback()
        is_refund = (Transaction.txn_type == "credit") & ~_is_payment_credit() & ~_is_cashback()

        stmt = (
            select(
                year_col,
                month_col,
                CreditCard.id.label("card_id"),
                CreditCard.card_name,
                CreditCard.issuer,
                CreditCard.last_four_digits,
                func.coalesce(
                    func.sum(case((is_debit, Transaction.amount), else_=Decimal("0"))),
                    Decimal("0"),
                ).label("total_spend"),
                func.coalesce(
                    func.sum(case((is_refund, Transaction.amount), else_=Decimal("0"))),
                    Decimal("0"),
                ).label("total_credits"),
                func.coalesce(
                    func.sum(case((is_cashback, Transaction.amount), else_=Decimal("0"))),
                    Decimal("0"),
                ).label("total_cashback"),
                func.coalesce(
                    func.sum(case((is_debit, 1), else_=0)), 0
                ).label("txn_count"),
            )
            .select_from(Transaction)
            .join(CreditCard, CreditCard.id == Transaction.card_id)
            .outerjoin(Statement, Statement.id == Transaction.statement_id)
            .where(
                Transaction.user_id == user_id,
                Transaction.status.in_(SPEND_STATUSES),
            )
            .group_by(
                year_col,
                month_col,
                CreditCard.id,
                CreditCard.card_name,
                CreditCard.issuer,
                CreditCard.last_four_digits,
            )
            .order_by(year_col.asc(), month_col.asc(), CreditCard.issuer.asc())
        )
        stmt = _apply_year(stmt, year)

        res = await self.db.execute(stmt)
        return [
            CardMonthSpendPoint(
                month=f"{int(r.txn_year):04d}-{int(r.txn_month):02d}",
                card_id=r.card_id,
                card_name=r.card_name,
                issuer=r.issuer,
                last_four_digits=r.last_four_digits,
                total_spend=Decimal(str(r.total_spend)),
                total_credits=Decimal(str(r.total_credits)),
                total_cashback=Decimal(str(r.total_cashback)),
                transaction_count=int(r.txn_count),
            )
            for r in res.all()
        ]

    async def get_monthly_reward_points(self, user_id: uuid.UUID, year: int) -> list[RewardMonthPoint]:
        """Points earned per card per billing-cycle month (confirmed reward-ledger rows)."""
        cycle = _cycle_date()
        year_col = extract("year", cycle).label("txn_year")
        month_col = extract("month", cycle).label("txn_month")
        is_points = RewardLedger.reward_type == "reward_points"

        stmt = (
            select(
                year_col,
                month_col,
                CreditCard.id.label("card_id"),
                CreditCard.card_name,
                CreditCard.issuer,
                CreditCard.last_four_digits,
                func.coalesce(
                    func.sum(case((is_points, RewardLedger.reward_amount), else_=Decimal("0"))),
                    Decimal("0"),
                ).label("points"),
                func.coalesce(
                    func.sum(case((is_points, RewardLedger.inr_value), else_=Decimal("0"))),
                    Decimal("0"),
                ).label("points_value"),
            )
            .select_from(RewardLedger)
            .join(CreditCard, CreditCard.id == RewardLedger.card_id)
            .outerjoin(Transaction, Transaction.id == RewardLedger.transaction_id)
            .outerjoin(Statement, Statement.id == Transaction.statement_id)
            .where(
                RewardLedger.user_id == user_id,
                RewardLedger.status == "confirmed",
                extract("year", cycle) == year,
            )
            .group_by(year_col, month_col, CreditCard.id, CreditCard.card_name, CreditCard.issuer, CreditCard.last_four_digits)
            .order_by(year_col.asc(), month_col.asc(), CreditCard.issuer.asc())
        )
        res = await self.db.execute(stmt)
        return [
            RewardMonthPoint(
                month=f"{int(r.txn_year):04d}-{int(r.txn_month):02d}",
                card_id=r.card_id,
                card_name=r.card_name,
                issuer=r.issuer,
                last_four_digits=r.last_four_digits,
                points=Decimal(str(r.points)),
                points_value=Decimal(str(r.points_value)),
            )
            for r in res.all()
            if int(r.txn_month) and r.txn_year is not None
        ]

    async def get_reward_drilldown(
        self, user_id: uuid.UUID, card_id: uuid.UUID, year: int, month: int | None
    ) -> list[RewardDrillItem]:
        """Reward events for one card in a billing-cycle year (or one month): points ledger rows + cashback credits."""
        cycle = _cycle_date()
        cycle_filters = [extract("year", cycle) == year]
        if month is not None:
            cycle_filters.append(extract("month", cycle) == month)

        points_stmt = (
            select(RewardLedger, Transaction, RewardRule, Statement)
            .select_from(RewardLedger)
            .join(Transaction, Transaction.id == RewardLedger.transaction_id)
            .outerjoin(RewardRule, RewardRule.id == RewardLedger.rule_id)
            .outerjoin(Statement, Statement.id == Transaction.statement_id)
            .where(
                RewardLedger.user_id == user_id,
                RewardLedger.card_id == card_id,
                RewardLedger.status == "confirmed",
                RewardLedger.reward_type == "reward_points",
                *cycle_filters,
            )
            .order_by(Transaction.transaction_date.asc())
        )
        items: list[RewardDrillItem] = []
        for ledger, txn, rule, stmt_row in (await self.db.execute(points_stmt)).all():
            items.append(
                RewardDrillItem(
                    kind="points",
                    transaction_id=txn.id,
                    transaction_date=txn.transaction_date,
                    statement_date=stmt_row.statement_date if stmt_row else None,
                    merchant=txn.merchant_name or txn.cleaned_description,
                    description=txn.original_description,
                    category=txn.category,
                    amount=Decimal(str(txn.amount)),
                    rule_name=rule.rule_name if rule else "Printed statement points",
                    rate=Decimal(str(ledger.calculated_rate)),
                    points=Decimal(str(ledger.reward_amount)),
                    inr_value=Decimal(str(ledger.inr_value)),
                )
            )

        cashback_stmt = (
            select(Transaction, Statement)
            .select_from(Transaction)
            .outerjoin(Statement, Statement.id == Transaction.statement_id)
            .where(
                Transaction.user_id == user_id,
                Transaction.card_id == card_id,
                Transaction.status.in_(SPEND_STATUSES),
                Transaction.txn_type == "credit",
                ~_is_payment_credit(),
                _is_cashback(),
                *cycle_filters,
            )
            .order_by(Transaction.transaction_date.asc())
        )
        for txn, stmt_row in (await self.db.execute(cashback_stmt)).all():
            items.append(
                RewardDrillItem(
                    kind="cashback",
                    transaction_id=txn.id,
                    transaction_date=txn.transaction_date,
                    statement_date=stmt_row.statement_date if stmt_row else None,
                    merchant=txn.merchant_name or txn.cleaned_description,
                    description=txn.original_description,
                    category=txn.category,
                    amount=Decimal(str(txn.amount)),
                )
            )

        items.sort(key=lambda i: (i.transaction_date, i.kind))
        return items

    async def get_year_overview(self, user_id: uuid.UUID, year: int) -> YearOverview:
        """Combined totals for a year, built from the per-card monthly rows."""
        points = await self.get_monthly_card_spend(user_id, year)

        monthly: dict[str, Decimal] = defaultdict(lambda: Decimal("0"))
        total_spend = Decimal("0")
        total_credits = Decimal("0")
        total_cashback = Decimal("0")
        txn_count = 0
        for p in points:
            monthly[p.month] += p.total_spend
            total_spend += p.total_spend
            total_credits += p.total_credits
            total_cashback += p.total_cashback
            txn_count += p.transaction_count

        spend_months = {m: v for m, v in monthly.items() if v > 0}
        average = total_spend / len(spend_months) if spend_months else Decimal("0")
        highest_month: str | None = None
        highest_spend = Decimal("0")
        if spend_months:
            highest_month, highest_spend = max(spend_months.items(), key=lambda kv: kv[1])

        return YearOverview(
            year=year,
            total_spend=total_spend,
            total_credits=total_credits,
            total_cashback=total_cashback,
            average_monthly_spend=average.quantize(Decimal("0.01")),
            highest_month=highest_month,
            highest_month_spend=highest_spend,
            active_cards=len({p.card_id for p in points}),
            transaction_count=txn_count,
        )

    async def get_overall(self, user_id: uuid.UUID) -> OverallSummary:
        """Totals per year and across all years, for every year that has statements."""
        year_rows = await self.db.execute(
            select(extract("year", Statement.statement_date))
            .where(Statement.user_id == user_id, Statement.status == "imported")
            .distinct()
        )
        years = sorted({int(y) for y in year_rows.scalars().all() if y is not None})

        rows: list[OverallYear] = []
        for year in years:
            ov = await self.get_year_overview(user_id, year)
            rewards = await self.get_monthly_reward_points(user_id, year)
            rows.append(
                OverallYear(
                    year=year,
                    total_spend=ov.total_spend,
                    total_credits=ov.total_credits,
                    total_cashback=ov.total_cashback,
                    transaction_count=ov.transaction_count,
                    average_monthly_spend=ov.average_monthly_spend,
                    highest_month=ov.highest_month,
                    highest_month_spend=ov.highest_month_spend,
                    points=sum((r.points for r in rewards), Decimal("0")),
                    points_value=sum((r.points_value for r in rewards), Decimal("0")),
                )
            )

        total_spend = sum((r.total_spend for r in rows), Decimal("0"))
        highest = max(rows, key=lambda r: r.total_spend, default=None)
        return OverallSummary(
            years=rows,
            total_spend=total_spend,
            total_credits=sum((r.total_credits for r in rows), Decimal("0")),
            total_cashback=sum((r.total_cashback for r in rows), Decimal("0")),
            transaction_count=sum(r.transaction_count for r in rows),
            total_points=sum((r.points for r in rows), Decimal("0")),
            total_points_value=sum((r.points_value for r in rows), Decimal("0")),
            average_per_year=(total_spend / len(rows)).quantize(Decimal("0.01")) if rows else Decimal("0"),
            highest_year=highest.year if highest and highest.total_spend > 0 else None,
        )

    async def get_merchant_breakdown(
        self,
        user_id: uuid.UUID,
        year: int | None,
        card_id: uuid.UUID | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> list[MerchantYearPoint]:
        """Debit spend per merchant key for a year (or all years when year is None), with monthly totals and cards used."""
        key_col = _merchant_key_expr().label("merchant_key")
        month_col = extract("month", _cycle_date()).label("txn_month")

        def _filtered(stmt: Select) -> Select:
            stmt = _with_statement(stmt).where(
                Transaction.user_id == user_id,
                Transaction.txn_type == "debit",
                Transaction.status.in_(SPEND_STATUSES),
            )
            if year is not None:
                stmt = _apply_year(stmt, year)
            if card_id:
                stmt = stmt.where(Transaction.card_id == card_id)
            if category:
                stmt = stmt.where(Transaction.category == category)
            if search and search.strip():
                stmt = stmt.where(Transaction.merchant_name.ilike(f"%{search.strip()}%"))
            return stmt

        monthly_res = await self.db.execute(
            _filtered(
                select(
                    key_col,
                    month_col,
                    func.coalesce(func.sum(Transaction.amount), Decimal("0")).label("total"),
                    func.count(Transaction.id).label("cnt"),
                    func.min(Transaction.transaction_date).label("first_date"),
                    func.max(Transaction.transaction_date).label("last_date"),
                ).group_by(key_col, month_col)
            )
        )
        monthly_rows = monthly_res.all()
        if not monthly_rows:
            return []

        names_res = await self.db.execute(
            _filtered(
                select(
                    key_col,
                    Transaction.merchant_name,
                    Transaction.category,
                    func.count(Transaction.id).label("cnt"),
                ).group_by(key_col, Transaction.merchant_name, Transaction.category)
            )
        )
        name_counts: dict[str, Counter[str]] = defaultdict(Counter)
        cat_counts: dict[str, Counter[str]] = defaultdict(Counter)
        for r in names_res.all():
            name_counts[r.merchant_key][r.merchant_name or r.merchant_key] += int(r.cnt)
            cat_counts[r.merchant_key][r.category] += int(r.cnt)

        cards_res = await self.db.execute(
            _filtered(
                select(key_col, CreditCard.issuer, CreditCard.last_four_digits)
                .join(CreditCard, CreditCard.id == Transaction.card_id)
                .group_by(key_col, CreditCard.issuer, CreditCard.last_four_digits)
            ).select_from(Transaction)
        )
        cards_by_key: dict[str, set[str]] = defaultdict(set)
        for r in cards_res.all():
            cards_by_key[r.merchant_key].add(f"{r.issuer} ••{r.last_four_digits}")

        aggregate: dict[str, _MerchantAgg] = {}
        for r in monthly_rows:
            total = Decimal(str(r.total))
            agg = aggregate.get(r.merchant_key)
            if agg is None:
                agg = aggregate[r.merchant_key] = _MerchantAgg(
                    first=r.first_date, last=r.last_date
                )
            agg.total += total
            agg.count += int(r.cnt)
            agg.first = min(agg.first, r.first_date)
            agg.last = max(agg.last, r.last_date)
            agg.months[int(r.txn_month) - 1] += total

        points: list[MerchantYearPoint] = []
        for key, agg in aggregate.items():
            name = name_counts[key].most_common(1)[0][0] if name_counts[key] else key
            cat = cat_counts[key].most_common(1)[0][0] if cat_counts[key] else UNCATEGORIZED
            points.append(
                MerchantYearPoint(
                    merchant_key=key,
                    merchant_name=name,
                    category=cat,
                    total_spend=agg.total,
                    transaction_count=agg.count,
                    average_ticket=(agg.total / agg.count).quantize(Decimal("0.01")),
                    first_date=agg.first,
                    last_date=agg.last,
                    cards=sorted(cards_by_key[key]),
                    monthly_spend=agg.months,
                )
            )
        points.sort(key=lambda p: p.total_spend, reverse=True)
        return points

    async def get_merchant_spend(
        self,
        user_id: uuid.UUID,
        limit: int = 10,
        card_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        basis: Basis = "statement",
    ) -> list[MerchantSpendPoint]:
        """Top merchants by spend, grouped by merchant key."""
        merchant_col = _merchant_key_expr()
        label_col = func.max(
            func.coalesce(Transaction.merchant_name, Transaction.cleaned_description)
        )

        stmt = (
            select(
                label_col.label("merchant"),
                func.coalesce(func.sum(Transaction.amount), Decimal("0")).label("total_spend"),
                func.count(Transaction.id).label("txn_count"),
            )
            .where(
                Transaction.user_id == user_id,
                Transaction.txn_type == "debit",
                Transaction.status.in_(["posted", "reconciled"]),
            )
            .group_by(merchant_col)
            .order_by(func.sum(Transaction.amount).desc())
            .limit(limit)
        )

        if basis == "statement":
            stmt = _with_statement(stmt)
        if card_id:
            stmt = stmt.where(Transaction.card_id == card_id)
        if start_date:
            stmt = stmt.where(_date_expr(basis) >= start_date)
        if end_date:
            stmt = stmt.where(_date_expr(basis) <= end_date)

        res = await self.db.execute(stmt)
        rows = res.all()

        return [
            MerchantSpendPoint(
                merchant=r.merchant,
                total_spend=Decimal(str(r.total_spend)),
                transaction_count=int(r.txn_count),
            )
            for r in rows
        ]

    async def get_card_spend(self, user_id: uuid.UUID) -> list[CardSpendPoint]:
        """Spend grouped by card."""
        stmt = (
            select(
                CreditCard.id.label("card_id"),
                CreditCard.card_name,
                CreditCard.issuer,
                func.coalesce(func.sum(Transaction.amount), Decimal("0")).label("total_spend"),
            )
            .select_from(CreditCard)
            .join(Transaction, Transaction.card_id == CreditCard.id, isouter=True)
            .where(
                CreditCard.user_id == user_id,
                (Transaction.txn_type == "debit") | (Transaction.id.is_(None)),
            )
            .group_by(CreditCard.id, CreditCard.card_name, CreditCard.issuer)
            .order_by(func.sum(Transaction.amount).desc())
        )

        res = await self.db.execute(stmt)
        rows = res.all()

        return [
            CardSpendPoint(
                card_id=r.card_id,
                card_name=r.card_name,
                issuer=r.issuer,
                total_spend=Decimal(str(r.total_spend)),
            )
            for r in rows
        ]

    async def get_statement_points(
        self, user_id: uuid.UUID, year: int | None = None
    ) -> list[StatementPointsItem]:
        """Each statement's reward-box points balance, with the points printed beside its purchases.

        With ``year`` set, only statements dated in that calendar year are returned.
        """
        query = (
            select(StatementRewardBalance, CreditCard, Statement)
            .join(CreditCard, StatementRewardBalance.card_id == CreditCard.id)
            .join(Statement, StatementRewardBalance.statement_id == Statement.id)
            .where(StatementRewardBalance.user_id == user_id)
        )
        if year is not None:
            query = query.where(extract("year", Statement.statement_date) == year)
        rows = (
            await self.db.execute(query.order_by(CreditCard.last_four_digits, Statement.statement_date))
        ).all()
        if not rows:
            return []
        stmt_ids = [b.statement_id for b, _, _ in rows]
        row_res = await self.db.execute(
            select(
                Transaction.statement_id,
                func.coalesce(func.sum(RewardLedger.reward_amount), Decimal("0")),
            )
            .join(RewardLedger, RewardLedger.transaction_id == Transaction.id)
            .where(
                Transaction.statement_id.in_(stmt_ids),
                RewardLedger.reward_type == "reward_points",
                RewardLedger.status == "confirmed",
            )
            .group_by(Transaction.statement_id)
        )
        row_points = {sid: Decimal(str(total)) for sid, total in row_res.all()}
        items: list[StatementPointsItem] = []
        for b, card, st in rows:
            row_pts = row_points.get(b.statement_id, Decimal("0"))
            earned = Decimal(str(b.earned_points))
            items.append(
                StatementPointsItem(
                    card_id=card.id,
                    card_label=f"{card.issuer} ••{card.last_four_digits}",
                    statement_date=st.statement_date,
                    opening_points=_dec_or_none(b.opening_points),
                    earned_points=earned,
                    disbursed_points=_dec_or_none(b.disbursed_points),
                    adjusted_points=_dec_or_none(b.adjusted_points),
                    closing_points=_dec_or_none(b.closing_points),
                    row_points=row_pts,
                    bonus_points=earned - row_pts,
                )
            )
        return items

    async def get_dashboard_summary(self, user_id: uuid.UUID) -> DashboardSummary:
        """Calculate live summary cards for the main overview."""
        today = date.today()

        # 1. Card balance & limit aggregation
        cards_res = await self.db.execute(
            select(CreditCard.issuer, CreditCard.credit_limit, CreditCard.current_balance).where(
                CreditCard.user_id == user_id,
                CreditCard.status == "active",
            )
        )
        card_rows = cards_res.all()
        cnt = len(card_rows)
        # Cards from the same issuer share one limit, so the limit is pooled per issuer group.
        total_limit = pooled_credit_limit((r.issuer, r.credit_limit) for r in card_rows)
        total_balance = sum((Decimal(str(r.current_balance)) for r in card_rows), Decimal("0"))
        total_available = max(Decimal("0"), total_limit - total_balance)
        utilization = float((total_balance / total_limit) * 100) if total_limit > 0 else 0.0

        # 2. Current Month Spend vs Previous Month Spend
        curr_yr = today.year
        curr_mo = today.month
        prev_yr = curr_yr if curr_mo > 1 else curr_yr - 1
        prev_mo = curr_mo - 1 if curr_mo > 1 else 12

        curr_spend_res = await self.db.execute(
            _with_statement(
                select(func.coalesce(func.sum(Transaction.amount), Decimal("0"))).where(
                    Transaction.user_id == user_id,
                    Transaction.txn_type == "debit",
                    Transaction.status.in_(["posted", "reconciled"]),
                    extract("year", _cycle_date()) == curr_yr,
                    extract("month", _cycle_date()) == curr_mo,
                )
            )
        )
        curr_spend = curr_spend_res.scalar_one()

        prev_spend_res = await self.db.execute(
            _with_statement(
                select(func.coalesce(func.sum(Transaction.amount), Decimal("0"))).where(
                    Transaction.user_id == user_id,
                    Transaction.txn_type == "debit",
                    Transaction.status.in_(["posted", "reconciled"]),
                    extract("year", _cycle_date()) == prev_yr,
                    extract("month", _cycle_date()) == prev_mo,
                )
            )
        )
        prev_spend = prev_spend_res.scalar_one()

        pct_change: float | None = None
        if prev_spend > 0:
            diff = float(curr_spend - prev_spend)
            pct_change = round((diff / float(prev_spend)) * 100, 1)

        # 3. Upcoming Dues
        payment_service = PaymentService(self.db)
        bills = await payment_service.get_cards_bill_status(user_id, today)

        upcoming_bills = [
            b for b in bills if 0 <= b.days_until_due <= 10 and b.remaining_balance > 0
        ]
        upcoming_dues_count = len(upcoming_bills)
        upcoming_dues_total = sum((b.remaining_balance for b in upcoming_bills), Decimal("0"))

        return DashboardSummary(
            total_outstanding=total_balance,
            total_credit_limit=total_limit,
            total_available_credit=total_available,
            overall_utilization=round(utilization, 1),
            active_cards_count=cnt,
            current_month_spend=curr_spend,
            previous_month_spend=prev_spend,
            spend_change_percentage=pct_change,
            upcoming_dues_count=upcoming_dues_count,
            upcoming_dues_total=upcoming_dues_total,
        )
