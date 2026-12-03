"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { SectionHeader } from "@/components/analytics/section-header";
import { SpendTooltip } from "@/components/analytics/spend-tooltip";
import {
  AXIS_TICK,
  LEGEND_STYLE,
  MONTH_LABELS,
  buildCards,
  monthIndex,
  num,
} from "@/components/analytics/shared";
import { useMonthlyByCard, useMonthlyRewardPoints, useOverall } from "@/hooks/use-analytics";
import { formatCurrency } from "@/lib/utils";
import { EarningsDrilldown } from "./earnings-drilldown";

const CASHBACK_COLOR = "#10b981";
const POINTS_COLOR = "#f59e0b";

interface CellValue {
  cashback: number;
  points: number;
  pointsValue: number;
}

const emptyRow = (): CellValue[] =>
  Array.from({ length: 12 }, () => ({ cashback: 0, points: 0, pointsValue: 0 }));

/** Whole-number points with Indian grouping, e.g. 8,893. */
const fmtPts = (n: number) => `${Math.round(n).toLocaleString("en-IN")} pts`;

/** Monthly reward earnings per card (cashback from statements + points from the ledger). */
export function MonthlyEarnings({ year, onYearChange }: { year: number; onYearChange: (y: number) => void }) {
  const currentYear = new Date().getFullYear();
  // Year buttons come from the years that have statements. Current year is the fallback.
  const overall = useOverall();
  const years = useMemo(() => {
    const dataYears = (overall.data?.years ?? []).map((y) => y.year);
    const all = dataYears.length > 0 ? dataYears : [currentYear];
    return [...new Set(all)].sort((a, b) => b - a);
  }, [overall.data, currentYear]);
  // Drill-down selection: a card alone = whole year; card + month = that billing month.
  const [selectedCardId, setSelectedCardId] = useState<string | null>(null);
  const [selectedMonth, setSelectedMonth] = useState<number | null>(null);

  const clearSelection = () => {
    setSelectedCardId(null);
    setSelectedMonth(null);
  };
  const changeYear = (y: number) => {
    onYearChange(y);
    clearSelection();
  };
  const selectCard = (cardId: string) => {
    if (selectedCardId === cardId && selectedMonth === null) return clearSelection();
    setSelectedCardId(cardId);
    setSelectedMonth(null);
  };
  const selectCell = (cardId: string, month: number) => {
    if (selectedCardId === cardId && selectedMonth === month) return clearSelection();
    setSelectedCardId(cardId);
    setSelectedMonth(month);
  };

  const monthly = useMonthlyByCard(year);
  const points = useMonthlyRewardPoints(year);
  const cards = useMemo(() => buildCards(monthly.data ?? []), [monthly.data]);
  const selectedCard = cards.find((c) => c.id === selectedCardId) ?? null;

  // The drill-down sits below the matrix; bring it into view when a card or cell is picked.
  const drilldownRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (selectedCardId) {
      drilldownRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [selectedCardId, selectedMonth]);

  // card id -> 12 months of cashback (statements) and points (ledger)
  const cells = useMemo(() => {
    const map = new Map<string, CellValue[]>();
    const cell = (cardId: string, idx: number) => {
      let row = map.get(cardId);
      if (!row) {
        row = emptyRow();
        map.set(cardId, row);
      }
      return row[idx];
    };
    for (const p of monthly.data ?? []) {
      cell(p.card_id, monthIndex(p.month)).cashback += num(p.total_cashback);
    }
    for (const p of points.data ?? []) {
      const c = cell(p.card_id, monthIndex(p.month));
      c.points += num(p.points);
      c.pointsValue += num(p.points_value);
    }
    return map;
  }, [monthly.data, points.data]);

  const monthTotals = MONTH_LABELS.map((_, idx) => {
    let cashback = 0;
    let pointsValue = 0;
    let pointsCount = 0;
    for (const row of cells.values()) {
      cashback += row[idx].cashback;
      pointsValue += row[idx].pointsValue;
      pointsCount += row[idx].points;
    }
    return { cashback, pointsValue, pointsCount };
  });

  const chartData = MONTH_LABELS.map((name, idx) => ({
    name,
    cashback: monthTotals[idx].cashback,
    pointsValue: monthTotals[idx].pointsValue,
  }));

  const totalCashback = monthTotals.reduce((s, m) => s + m.cashback, 0);
  const totalPointsValue = monthTotals.reduce((s, m) => s + m.pointsValue, 0);
  const totalPoints = monthTotals.reduce((s, m) => s + m.pointsCount, 0);
  const totalRewards = totalCashback + totalPointsValue;

  const perCard = cards.map((c) => {
    const row = cells.get(c.id) ?? emptyRow();
    const total = row.reduce((s, v) => s + v.cashback + v.pointsValue, 0);
    const pts = row.reduce((s, v) => s + v.points, 0);
    return { card: c, row, total, pts };
  });
  const bestCard = [...perCard].sort((a, b) => b.total - a.total)[0];

  const monthValue = (idx: number) => monthTotals[idx].cashback + monthTotals[idx].pointsValue;
  const bestMonthIdx = monthTotals.reduce((best, _m, idx) => (monthValue(idx) > monthValue(best) ? idx : best), 0);

  // Heatmap intensity: the largest cell gets the strongest tint (kept light so figures stay readable).
  const maxCell = Math.max(1, ...perCard.flatMap(({ row }) => row.map((v) => v.cashback + v.pointsValue)));

  const isLoading = monthly.isLoading || points.isLoading;
  const isEmpty = !isLoading && totalRewards === 0 && totalPoints === 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-lg font-semibold text-foreground">Monthly earnings</h2>
          <p className="text-sm text-muted-foreground">
            Cashback received from confirmed statements, plus points from reward rules. Grouped by billing cycle.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {years.map((y) => (
            <Button key={y} size="sm" variant={y === year ? "default" : "outline"} onClick={() => changeYear(y)}>
              {y}
            </Button>
          ))}
        </div>
      </div>

      {isLoading && <p className="text-sm text-muted-foreground">Loading reward earnings…</p>}

      {isEmpty && (
        <Card className="border-border/80">
          <CardContent className="flex flex-col items-center gap-3 p-10 text-center">
            <p className="text-sm text-muted-foreground">No reward earnings recorded for {year} yet.</p>
            <p className="text-xs text-muted-foreground">
              Use Seed Bank Rules in the header, then recalculate rewards.
            </p>
          </CardContent>
        </Card>
      )}

      {!isLoading && !isEmpty && (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <KpiTile label="Total rewards" value={formatCurrency(totalRewards)} bold />
            <KpiTile label="Cashback received" value={formatCurrency(totalCashback)} />
            <KpiTile label="Points earned" value={fmtPts(totalPoints)} sub={`worth ${formatCurrency(totalPointsValue)}`} />
            <KpiTile
              label="Best card"
              value={bestCard && bestCard.total > 0 ? bestCard.card.label : "-"}
              sub={bestCard && bestCard.total > 0 ? formatCurrency(bestCard.total) : undefined}
            />
          </div>

          <Card className="border-border/80">
            <SectionHeader
              title="Rewards by month"
              subtitle={`Best month ${MONTH_LABELS[bestMonthIdx]} at ${formatCurrency(monthValue(bestMonthIdx))}`}
            />
            <CardContent className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" />
                  <XAxis dataKey="name" tick={AXIS_TICK} />
                  <YAxis
                    tickFormatter={(v) => `₹${Math.round(Number(v) / 1000)}k`}
                    tick={AXIS_TICK}
                    width={56}
                  />
                  <Tooltip
                    cursor={{ fill: "hsl(var(--muted))", fillOpacity: 0.35 }}
                    animationDuration={120}
                    content={(props) => (
                      <SpendTooltip
                        {...props}
                        labelFor={(k) => (k === "cashback" ? "Cashback" : "Points (₹ value)")}
                        totalLabel="Month total"
                      />
                    )}
                  />
                  <Legend
                    wrapperStyle={LEGEND_STYLE}
                    formatter={(v) => (v === "cashback" ? "Cashback received" : "Points (₹ value)")}
                  />
                  <Bar dataKey="cashback" stackId="r" fill={CASHBACK_COLOR} activeBar={{ fillOpacity: 0.8 }} />
                  <Bar dataKey="pointsValue" stackId="r" fill={POINTS_COLOR} activeBar={{ fillOpacity: 0.8 }} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card className="border-border/80">
            <SectionHeader
              title="Points & rewards · card × month"
              subtitle="Click a card name for its whole year, or a cell for one month. Darker cells earned more."
            />
            <CardContent className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-xs tabular-nums">
                <thead>
                  <tr className="text-muted-foreground">
                    <th className="px-2 py-2 text-left font-medium">Card</th>
                    {MONTH_LABELS.map((m) => (
                      <th key={m} className="px-2 py-2 text-right font-medium">
                        {m}
                      </th>
                    ))}
                    <th className="px-2 py-2 text-right font-semibold">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {perCard.map(({ card, row, total, pts }) => (
                    <tr
                        key={card.id}
                        className={`border-t border-border/60 hover:bg-muted/30 ${selectedCardId === card.id && selectedMonth === null ? "bg-muted/40" : ""}`}
                      >
                      <td
                        className="cursor-pointer px-2 py-2 font-medium"
                        onClick={() => selectCard(card.id)}
                      >
                        <span
                          className="mr-2 inline-block h-2.5 w-2.5 rounded-full align-middle"
                          style={{ backgroundColor: card.color }}
                        />
                        {card.label}
                      </td>
                      {row.map((v, idx) => {
                        const value = v.cashback + v.pointsValue;
                        // Light tint (max 28%) keeps the figures readable, as on Analytics.
                        const alpha = Math.round(6 + (value / maxCell) * 22);
                        return (
                          <td
                            key={idx}
                            onClick={() => selectCell(card.id, idx)}
                            className={`cursor-pointer px-2 py-2 text-right text-foreground transition-shadow ${
                              selectedCardId === card.id && selectedMonth === idx ? "ring-2 ring-inset ring-primary" : ""
                            }`}
                            style={{
                              backgroundColor:
                                value > 0
                                  ? `color-mix(in srgb, hsl(var(--primary)) ${alpha}%, transparent)`
                                  : undefined,
                            }}
                            title={`${card.label} · ${MONTH_LABELS[idx]}: ${fmtPts(v.points)} · cashback ${formatCurrency(
                              v.cashback
                            )} · points ${formatCurrency(v.pointsValue)}`}
                          >
                            {value > 0 ? (
                              <>
                                {v.points > 0 && <div className="font-semibold">{fmtPts(v.points)}</div>}
                                <div className="text-[10px] text-muted-foreground">{formatCurrency(value)}</div>
                              </>
                            ) : (
                              "-"
                            )}
                          </td>
                        );
                      })}
                      <td className="px-2 py-2 text-right font-semibold">
                        <div>{formatCurrency(total)}</div>
                        <div className="text-[10px] font-normal text-muted-foreground">{fmtPts(pts)}</div>
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-border font-semibold">
                    <td className="px-2 py-2">Month total</td>
                    {monthTotals.map((m, idx) => {
                      const value = m.cashback + m.pointsValue;
                      return (
                        <td key={idx} className="px-2 py-2 text-right">
                          {value > 0 ? (
                            <>
                              {m.pointsCount > 0 && <div>{fmtPts(m.pointsCount)}</div>}
                              <div className="text-[10px] font-normal text-muted-foreground">{formatCurrency(value)}</div>
                            </>
                          ) : (
                            "-"
                          )}
                        </td>
                      );
                    })}
                    <td className="px-2 py-2 text-right">
                      <div>{formatCurrency(totalRewards)}</div>
                      <div className="text-[10px] font-normal text-muted-foreground">{fmtPts(totalPoints)}</div>
                    </td>
                  </tr>
                </tfoot>
              </table>
            </CardContent>
          </Card>

          {selectedCard && (
            <div ref={drilldownRef} className="scroll-mt-6">
              <EarningsDrilldown
                cardId={selectedCard.id}
                cardLabel={selectedCard.label}
                year={year}
                monthIdx={selectedMonth}
                onClear={clearSelection}
              />
            </div>
          )}
        </>
      )}
    </div>
  );
}

function KpiTile({ label, value, sub, bold }: { label: string; value: string; sub?: string; bold?: boolean }) {
  return (
    <Card className="border-border/80">
      <CardContent className="p-5">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        <p className={`mt-2 text-2xl tabular-nums ${bold ? "font-bold" : "font-semibold"}`}>{value}</p>
        {sub && <p className="mt-0.5 text-xs text-muted-foreground">{sub}</p>}
      </CardContent>
    </Card>
  );
}
