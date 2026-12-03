"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { Sidebar } from "@/components/layout/sidebar";
import { Header } from "@/components/layout/header";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { CardDrilldown } from "@/components/analytics/card-drilldown";
import { CardMonthMatrix } from "@/components/analytics/card-month-matrix";
import { CategoryTrend } from "@/components/analytics/category-trend";
import { CombinedMonthlyChart } from "@/components/analytics/combined-monthly-chart";
import { MerchantExplorer } from "@/components/analytics/merchant-explorer";
import { OverallView } from "@/components/analytics/overall-view";
import { YearKpis } from "@/components/analytics/year-kpis";
import { buildCards, num } from "@/components/analytics/shared";
import { useMonthlyByCard, useOverall, useYearOverview } from "@/hooks/use-analytics";

export default function AnalyticsPage() {
  const currentYear = new Date().getFullYear();
  // Year buttons come from the years that have statements. Current year is the fallback.
  const [year, setYear] = useState(currentYear);
  // "Overall" shows combined totals for every year instead of one year.
  const [showOverall, setShowOverall] = useState(false);
  const overall = useOverall();
  const years = useMemo(() => {
    const dataYears = (overall.data?.years ?? []).map((y) => y.year);
    const all = dataYears.length > 0 ? dataYears : [currentYear];
    return [...new Set(all)].sort((a, b) => b - a);
  }, [overall.data, currentYear]);
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  // 0-based month index; null = whole year for the selected card.
  const [selectedMonth, setSelectedMonth] = useState<number | null>(null);

  const monthly = useMonthlyByCard(year);
  const overview = useYearOverview(year);
  const previousOverview = useYearOverview(year - 1);
  const points = useMemo(() => monthly.data ?? [], [monthly.data]);
  const cards = useMemo(() => buildCards(points), [points]);

  // Default drill-down card: the one with the highest spend this year
  const defaultCardId = useMemo(() => {
    const totals = new Map<string, number>();
    for (const p of points) totals.set(p.card_id, (totals.get(p.card_id) ?? 0) + num(p.total_spend));
    let best: string | null = null;
    let bestTotal = -1;
    for (const [id, total] of totals) {
      if (total > bestTotal) {
        best = id;
        bestTotal = total;
      }
    }
    return best;
  }, [points]);

  const activeCard = cards.find((c) => c.id === (selectedCardId ?? defaultCardId)) ?? cards[0];
  const isLoading = monthly.isLoading || overview.isLoading;
  const isEmpty = !isLoading && (overview.data?.transaction_count ?? 0) === 0;

  return (
    <div className="flex h-screen overflow-hidden bg-background">
      <Sidebar />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Header title="Analytics" />
        <main className="flex-1 overflow-y-auto p-4 md:p-6 lg:p-8">
          <div className="mx-auto max-w-7xl space-y-6">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-foreground">Spending analytics</h1>
                <p className="text-sm text-muted-foreground">
                  Confirmed statements only. Spend excludes card bill payments.
                </p>
              </div>
              <div className="flex items-center gap-2">
                {years.map((y) => (
                  <Button
                    key={y}
                    size="sm"
                    variant={!showOverall && y === year ? "default" : "outline"}
                    onClick={() => {
                      setYear(y);
                      setShowOverall(false);
                      setSelectedCardId(null);
                      setSelectedMonth(null);
                    }}
                  >
                    {y}
                  </Button>
                ))}
                <Button
                  size="sm"
                  variant={showOverall ? "default" : "outline"}
                  onClick={() => setShowOverall(true)}
                >
                  Overall
                </Button>
              </div>
            </div>

            {showOverall &&
              (overall.data ? (
                <OverallView summary={overall.data} />
              ) : (
                <p className="text-sm text-muted-foreground">Loading overall totals…</p>
              ))}

            {!showOverall && isLoading && <p className="text-sm text-muted-foreground">Loading analytics…</p>}

            {!showOverall && isEmpty && (
              <Card className="border-border/80">
                <CardContent className="flex flex-col items-center gap-3 p-10 text-center">
                  <p className="text-sm text-muted-foreground">
                    No confirmed transactions for {year} yet.
                  </p>
                  <Link href="/statements" className="text-sm font-medium text-primary underline">
                    Review and confirm statements
                  </Link>
                </CardContent>
              </Card>
            )}

            {!showOverall && !isLoading && !isEmpty && overview.data && (
              <>
                <YearKpis overview={overview.data} previous={previousOverview.data} />
                <CombinedMonthlyChart points={points} cards={cards} />
                <CardMonthMatrix
                  points={points}
                  cards={cards}
                  selectedCardId={activeCard?.id ?? null}
                  selectedMonth={selectedMonth}
                  onSelectCard={(id) => {
                    setSelectedCardId(id);
                    setSelectedMonth(null);
                  }}
                  onSelectCell={(id, month) => {
                    setSelectedCardId(id);
                    setSelectedMonth(month);
                  }}
                />
                {activeCard && (
                  <CardDrilldown
                    year={year}
                    card={activeCard}
                    points={points}
                    cards={cards}
                    selectedMonth={selectedMonth}
                    onSelectCard={(id) => {
                      setSelectedCardId(id);
                      setSelectedMonth(null);
                    }}
                    onSelectMonth={(month) => setSelectedMonth(month)}
                  />
                )}
                <CategoryTrend year={year} />
                <MerchantExplorer
                  year={year}
                  cards={cards}
                  points={points}
                  yearTotal={num(overview.data.total_spend)}
                />
              </>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
