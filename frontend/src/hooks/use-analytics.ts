import { useQueries, useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { StatementPointsItem } from "@/lib/types";
import type {
  RewardDrillItem,
  CardMonthSpendPoint,
  CardSpendPoint,
  CategorySpendPoint,
  DashboardSummary,
  MerchantSpendPoint,
  MerchantYearPoint,
  MonthlySpendPoint,
  OverallSummary,
  RewardMonthPoint,
  YearOverview,
} from "@/lib/types";

export const ANALYTICS_QUERY_KEY = ["analytics"];

/**
 * "statement": bucket charges by the billing cycle (statement they appear on).
 * "transaction": bucket by the calendar date of the charge.
 */
export type DateBasis = "statement" | "transaction";

/**
 * Hook to fetch high-level dashboard metrics.
 */
export function useDashboardSummary() {
  return useQuery<DashboardSummary>({
    queryKey: [...ANALYTICS_QUERY_KEY, "summary"],
    queryFn: () => api.get<DashboardSummary>("/analytics/summary"),
  });
}

/**
 * Hook to fetch monthly spend trend.
 */
export function useMonthlySpend(cardId?: string) {
  const qs = cardId ? `?card_id=${cardId}` : "";
  return useQuery<MonthlySpendPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "monthly", cardId],
    queryFn: () => api.get<MonthlySpendPoint[]>(`/analytics/monthly${qs}`),
  });
}

/**
 * Hook to fetch category spend breakdown.
 */
export function useCategorySpend(
  cardId?: string,
  startDate?: string,
  endDate?: string,
  basis: DateBasis = "statement"
) {
  const params = new URLSearchParams();
  if (cardId) params.set("card_id", cardId);
  if (startDate) params.set("start_date", startDate);
  if (endDate) params.set("end_date", endDate);
  params.set("basis", basis);
  const qs = params.toString() ? `?${params.toString()}` : "";

  return useQuery<CategorySpendPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "categories", { cardId, startDate, endDate, basis }],
    queryFn: () => api.get<CategorySpendPoint[]>(`/analytics/categories${qs}`),
  });
}

/**
 * Hook to fetch top merchants by spend.
 */
export function useTopMerchants(limit: number = 10, cardId?: string) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (cardId) params.set("card_id", cardId);

  return useQuery<MerchantSpendPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "merchants", { limit, cardId }],
    queryFn: () =>
      api.get<MerchantSpendPoint[]>(`/analytics/merchants?${params.toString()}`),
  });
}

/**
 * Hook to fetch card spend distribution.
 */
export function useCardSpend() {
  return useQuery<CardSpendPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "cards"],
    queryFn: () => api.get<CardSpendPoint[]>("/analytics/cards"),
  });
}

/** Per-card spend, refunds and count for every month of a year. */
export function useMonthlyByCard(year: number) {
  return useQuery<CardMonthSpendPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "monthly-by-card", year],
    queryFn: () => api.get<CardMonthSpendPoint[]>(`/analytics/monthly-by-card?year=${year}`),
  });
}

/** Reward points per card per billing-cycle month for a year (from the reward ledger). */
export function useMonthlyRewardPoints(year: number) {
  return useQuery<RewardMonthPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "rewards-monthly", year],
    queryFn: () => api.get<RewardMonthPoint[]>(`/analytics/rewards-monthly?year=${year}`),
  });
}

/** Reward events behind a card's earnings: a month (1-12) or the whole year when month is null. */
export function useRewardDrilldown(cardId: string | null, year: number, month: number | null) {
  return useQuery<RewardDrillItem[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "rewards-drilldown", cardId, year, month],
    queryFn: () =>
      api.get<RewardDrillItem[]>(
        `/analytics/rewards-drilldown?card_id=${cardId}&year=${year}${month ? `&month=${month}` : ""}`
      ),
    enabled: !!cardId,
  });
}

/** Statement reward-box balances per card, with the points printed on each statement's rows. */
export function useStatementPoints(year?: number) {
  const qs = year ? `?year=${year}` : "";
  return useQuery<StatementPointsItem[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "statement-points", year ?? "all"],
    queryFn: () => api.get<StatementPointsItem[]>(`/analytics/statement-points${qs}`),
  });
}

/** Combined totals for a calendar year. */
export function useYearOverview(year: number) {
  return useQuery<YearOverview>({
    queryKey: [...ANALYTICS_QUERY_KEY, "year-overview", year],
    queryFn: () => api.get<YearOverview>(`/analytics/year-overview?year=${year}`),
  });
}

export interface MerchantBreakdownFilters {
  /** Calendar year; null or undefined means all years. */
  year?: number | null;
  cardId?: string;
  category?: string;
  search?: string;
}

/** Every merchant spent at in a year, with monthly totals and cards used. */
export function useMerchantBreakdown(filters: MerchantBreakdownFilters) {
  const params = new URLSearchParams();
  if (filters.year) params.set("year", String(filters.year));
  if (filters.cardId) params.set("card_id", filters.cardId);
  if (filters.category) params.set("category", filters.category);
  if (filters.search) params.set("search", filters.search);

  return useQuery<MerchantYearPoint[]>({
    queryKey: [...ANALYTICS_QUERY_KEY, "merchant-breakdown", filters],
    queryFn: () => api.get<MerchantYearPoint[]>(`/analytics/merchant-breakdown?${params}`),
  });
}

function lastDayOfMonth(year: number, month: number): number {
  return new Date(year, month, 0).getDate();
}

/** Category spend for each month of a year (12 requests), used for the category trend. */
export function useCategoryTrend(year: number) {
  const pad = (n: number) => String(n).padStart(2, "0");
  const results = useQueries({
    queries: Array.from({ length: 12 }, (_, i) => {
      const month = i + 1;
      const start = `${year}-${pad(month)}-01`;
      const end = `${year}-${pad(month)}-${pad(lastDayOfMonth(year, month))}`;
      return {
        queryKey: [...ANALYTICS_QUERY_KEY, "categories", { cardId: undefined, startDate: start, endDate: end, basis: "statement" }],
        queryFn: () =>
          api.get<CategorySpendPoint[]>(
            `/analytics/categories?start_date=${start}&end_date=${end}&basis=statement`
          ),
      };
    }),
  });
  return {
    isLoading: results.some((r) => r.isLoading),
    months: results.map((r, i) => ({ month: i + 1, data: r.data ?? [] })),
  };
}

/** Totals per year and across all years (Analytics "Overall" tab). */
export function useOverall() {
  return useQuery<OverallSummary>({
    queryKey: [...ANALYTICS_QUERY_KEY, "overall"],
    queryFn: () => api.get<OverallSummary>("/analytics/overall"),
  });
}

