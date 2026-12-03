"""Pydantic v2 schemas for deterministic dashboard analytics."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

Money = Decimal


class MonthlySpendPoint(BaseModel):
    """Spend point in monthly time-series."""

    month: str  # YYYY-MM
    total_spend: Money
    transaction_count: int


class CategorySpendPoint(BaseModel):
    """Spend breakdown by category."""

    category: str
    total_spend: Money
    percentage: float


class MerchantSpendPoint(BaseModel):
    """Top merchant spend item."""

    merchant: str
    total_spend: Money
    transaction_count: int


class CardSpendPoint(BaseModel):
    """Spend breakdown by card."""

    card_id: uuid.UUID
    card_name: str
    issuer: str
    total_spend: Money


class DashboardSummary(BaseModel):
    """High-level summary metrics for the home dashboard."""

    total_outstanding: Money
    total_credit_limit: Money
    total_available_credit: Money
    overall_utilization: float
    active_cards_count: int
    current_month_spend: Money
    previous_month_spend: Money
    spend_change_percentage: float | None
    upcoming_dues_count: int
    upcoming_dues_total: Money


class CardMonthSpendPoint(BaseModel):
    """Spend, refunds and count for one card in one month."""

    month: str  # YYYY-MM
    card_id: uuid.UUID
    card_name: str
    issuer: str
    last_four_digits: str
    total_spend: Money
    total_credits: Money  # refunds (excludes bill payments and cashback)
    total_cashback: Money = Decimal("0")
    transaction_count: int


class RewardMonthPoint(BaseModel):
    """Reward points earned by one card in one billing-cycle month (from the reward ledger)."""

    month: str  # YYYY-MM
    card_id: uuid.UUID
    card_name: str
    issuer: str
    last_four_digits: str
    points: Money
    points_value: Money  # INR value of the points


class RewardDrillItem(BaseModel):
    """One reward event behind a card's monthly earnings: a points ledger row or a cashback credit."""

    kind: Literal["points", "cashback"]
    transaction_id: uuid.UUID | None
    transaction_date: date
    statement_date: date | None
    merchant: str
    description: str
    category: str
    amount: Money  # spend amount (points) or cashback credited (cashback)
    rule_name: str | None = None
    rate: Money | None = None  # calculated reward rate for points rows
    points: Money = Decimal("0")
    inr_value: Money = Decimal("0")


class YearOverview(BaseModel):
    """Combined usage for a calendar year across all cards."""

    year: int
    total_spend: Money
    total_credits: Money  # refunds (excludes bill payments and cashback)
    total_cashback: Money = Decimal("0")
    average_monthly_spend: Money  # over months with any spend
    highest_month: str | None
    highest_month_spend: Money
    active_cards: int
    transaction_count: int


class MerchantYearPoint(BaseModel):
    """One merchant (grouping key) aggregated over a year."""

    merchant_key: str
    merchant_name: str
    category: str
    total_spend: Money
    transaction_count: int
    average_ticket: Money
    first_date: date
    last_date: date
    cards: list[str]  # e.g. ["HSBC ••7069", "ICICI Bank ••1008"]
    monthly_spend: list[Money]  # 12 values, Jan..Dec


class StatementPointsItem(BaseModel):
    """Points balance from one statement's reward box, next to the points printed on its rows."""

    card_id: uuid.UUID
    card_label: str
    statement_date: date
    opening_points: Money | None = None  # null when the statement prints no balance
    earned_points: Money  # points earned on the statement
    disbursed_points: Money | None = None
    adjusted_points: Money | None = None
    closing_points: Money | None = None
    row_points: Money  # points printed beside purchases, counted in the app's reward totals
    bonus_points: Money  # earned but not beside a purchase (earned - row_points)


class OverallYear(BaseModel):
    """Totals for one calendar year, shown in the Overall tab."""

    year: int
    total_spend: Money
    total_credits: Money
    total_cashback: Money
    transaction_count: int
    average_monthly_spend: Money
    highest_month: str | None
    highest_month_spend: Money
    points: Money
    points_value: Money


class OverallSummary(BaseModel):
    """Combined totals across every year that has statements."""

    years: list[OverallYear]
    total_spend: Money
    total_credits: Money
    total_cashback: Money
    transaction_count: int
    total_points: Money
    total_points_value: Money
    average_per_year: Money
    highest_year: int | None

