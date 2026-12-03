"""Deterministic financial analytics API endpoints — /api/v1/analytics."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query

from app.dependencies import CurrentUser, DbSession
from app.schemas.analytics import (
    CardMonthSpendPoint,
    CardSpendPoint,
    CategorySpendPoint,
    DashboardSummary,
    MerchantSpendPoint,
    MerchantYearPoint,
    MonthlySpendPoint,
    OverallSummary,
    RewardDrillItem,
    RewardMonthPoint,
    StatementPointsItem,
    YearOverview,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics")


def get_analytics_service(db: DbSession) -> AnalyticsService:
    return AnalyticsService(db)


AnalyticsServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]


@router.get("/summary", response_model=DashboardSummary)
async def get_dashboard_summary(
    user: CurrentUser,
    service: AnalyticsServiceDep,
) -> DashboardSummary:
    """Consolidated KPI metrics for the user overview."""
    return await service.get_dashboard_summary(user.id)


@router.get("/monthly", response_model=list[MonthlySpendPoint])
async def get_monthly_spend(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    card_id: Annotated[uuid.UUID | None, Query()] = None,
) -> list[MonthlySpendPoint]:
    """Monthly spend time-series points."""
    return await service.get_monthly_spend(user.id, card_id=card_id)


@router.get("/categories", response_model=list[CategorySpendPoint])
async def get_category_spend(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    card_id: Annotated[uuid.UUID | None, Query()] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    basis: Annotated[Literal["statement", "transaction"], Query()] = "statement",
) -> list[CategorySpendPoint]:
    """Category breakdown percentages."""
    return await service.get_category_spend(
        user.id,
        start_date=start_date,
        end_date=end_date,
        card_id=card_id,
        basis=basis,
    )


@router.get("/merchants", response_model=list[MerchantSpendPoint])
async def get_top_merchants(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    card_id: Annotated[uuid.UUID | None, Query()] = None,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    basis: Annotated[Literal["statement", "transaction"], Query()] = "statement",
) -> list[MerchantSpendPoint]:
    """Top merchant rankings by spend."""
    return await service.get_merchant_spend(
        user.id,
        limit=limit,
        card_id=card_id,
        start_date=start_date,
        end_date=end_date,
        basis=basis,
    )


@router.get("/monthly-by-card", response_model=list[CardMonthSpendPoint])
async def get_monthly_by_card(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    year: Annotated[int, Query(ge=2000, le=2100)] = date.today().year,
) -> list[CardMonthSpendPoint]:
    """Spend, refunds and count per card per month for a calendar year."""
    return await service.get_monthly_card_spend(user.id, year)


@router.get("/rewards-monthly", response_model=list[RewardMonthPoint])
async def get_monthly_rewards(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    year: Annotated[int, Query(ge=2000, le=2100)] = date.today().year,
) -> list[RewardMonthPoint]:
    """Reward points per card per billing-cycle month for a year."""
    return await service.get_monthly_reward_points(user.id, year)


@router.get("/rewards-drilldown", response_model=list[RewardDrillItem])
async def get_rewards_drilldown(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    card_id: uuid.UUID,
    year: Annotated[int, Query(ge=2000, le=2100)],
    month: Annotated[int | None, Query(ge=1, le=12)] = None,
) -> list[RewardDrillItem]:
    """Reward events (points ledger rows and cashback credits) for a card, by billing-cycle month or year."""
    return await service.get_reward_drilldown(user.id, card_id, year, month)


@router.get("/statement-points", response_model=list[StatementPointsItem])
async def get_statement_points(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
) -> list[StatementPointsItem]:
    """Statement reward-box balances per card, with points printed on rows and bonus points.

    Pass ``year`` to limit the list to statements dated in that year.
    """
    return await service.get_statement_points(user.id, year=year)


@router.get("/year-overview", response_model=YearOverview)
async def get_year_overview(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    year: Annotated[int, Query(ge=2000, le=2100)] = date.today().year,
) -> YearOverview:
    """Combined usage totals for a calendar year."""
    return await service.get_year_overview(user.id, year)


@router.get("/overall", response_model=OverallSummary)
async def get_overall(
    user: CurrentUser,
    service: AnalyticsServiceDep,
) -> OverallSummary:
    """Totals per year and across all years with statements."""
    return await service.get_overall(user.id)


@router.get("/merchant-breakdown", response_model=list[MerchantYearPoint])
async def get_merchant_breakdown(
    user: CurrentUser,
    service: AnalyticsServiceDep,
    year: Annotated[int | None, Query(ge=2000, le=2100)] = None,
    card_id: Annotated[uuid.UUID | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> list[MerchantYearPoint]:
    """Every merchant spent at in a year, with monthly totals and cards used."""
    return await service.get_merchant_breakdown(
        user.id, year, card_id=card_id, category=category, search=search
    )


@router.get("/cards", response_model=list[CardSpendPoint])
async def get_card_spend(
    user: CurrentUser,
    service: AnalyticsServiceDep,
) -> list[CardSpendPoint]:
    """Spend distribution across cards."""
    return await service.get_card_spend(user.id)
