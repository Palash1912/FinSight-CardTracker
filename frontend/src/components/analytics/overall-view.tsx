"use client";

import React, { useMemo } from "react";
import { Bar, BarChart, Cell, CartesianGrid, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { MerchantExplorer } from "@/components/analytics/merchant-explorer";
import { SpendTooltip } from "@/components/analytics/spend-tooltip";
import { useCards } from "@/hooks/use-cards";
import { useCategorySpend, useMerchantBreakdown } from "@/hooks/use-analytics";
import type { OverallSummary } from "@/lib/types";
import { formatCurrency } from "@/lib/utils";
import { AXIS_TICK, CARD_COLORS, type CardInfo, monthName, num } from "./shared";

interface OverallViewProps {
  summary: OverallSummary;
}

function Kpi({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card className="border-border/80">
      <CardContent className="p-5">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        <p className="mt-1 text-xl font-bold text-foreground">{value}</p>
        {sub && <p className="mt-1 text-[11px] text-muted-foreground">{sub}</p>}
      </CardContent>
    </Card>
  );
}

const CATEGORY_TOP_N = 6;

/** Spend by category across all years, as a donut with a legend. */
function CategoryMix() {
  const categories = useCategorySpend(undefined, undefined, undefined, "statement");
  const slices = useMemo(() => {
    const rows = (categories.data ?? [])
      .map((c) => ({ name: c.category, value: num(c.total_spend) }))
      .filter((r) => r.value > 0)
      .sort((a, b) => b.value - a.value);
    const top = rows.slice(0, CATEGORY_TOP_N);
    const rest = rows.slice(CATEGORY_TOP_N).reduce((sum, r) => sum + r.value, 0);
    const all = rest > 0 ? [...top, { name: "Other", value: rest }] : top;
    return all.map((r, i) => ({ ...r, color: CARD_COLORS[i % CARD_COLORS.length] }));
  }, [categories.data]);
  const total = slices.reduce((sum, r) => sum + r.value, 0);

  return (
    <Card className="border-border/80">
      <CardHeader className="pb-3">
        <CardTitle className="text-base font-semibold">Spend by category, all years</CardTitle>
      </CardHeader>
      <CardContent>
        {categories.isLoading ? (
          <p className="py-6 text-center text-sm text-muted-foreground">Loading categories…</p>
        ) : slices.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted-foreground">No category spend yet.</p>
        ) : (
          <div className="grid items-center gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="mx-auto h-64 w-full max-w-xs">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={slices} dataKey="value" nameKey="name" innerRadius="52%" outerRadius="90%" paddingAngle={1}>
                    {slices.map((d) => (
                      <Cell key={d.name} fill={d.color} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(value) => formatCurrency(num(value as number))} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <ul className="space-y-2.5 text-sm">
              {slices.map((d) => (
                <li key={d.name} className="flex items-center justify-between gap-3">
                  <span className="flex min-w-0 items-center gap-2">
                    <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: d.color }} />
                    <span className="truncate">{d.name}</span>
                  </span>
                  <span className="shrink-0 tabular-nums text-muted-foreground">
                    {formatCurrency(d.value)} · {total > 0 ? Math.round((d.value / total) * 100) : 0}%
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Top merchants across all years, ranked by spend. */
function TopMerchants({ total }: { total: number }) {
  const breakdown = useMerchantBreakdown({ year: null });
  const top = useMemo(
    () =>
      [...(breakdown.data ?? [])]
        .sort((a, b) => num(b.total_spend) - num(a.total_spend))
        .slice(0, 20),
    [breakdown.data]
  );
  const max = top.length > 0 ? num(top[0].total_spend) : 0;

  return (
    <Card className="border-border/80">
      <CardHeader className="pb-3">
        <CardTitle className="text-base font-semibold">Top 20 merchants, all years</CardTitle>
      </CardHeader>
      <CardContent>
        {breakdown.isLoading ? (
          <p className="py-6 text-center text-sm text-muted-foreground">Loading merchants…</p>
        ) : top.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted-foreground">No merchant spend yet.</p>
        ) : (
          <ol className="divide-y divide-border/60">
            {top.map((m, i) => {
              const spend = num(m.total_spend);
              const share = total > 0 ? (spend / total) * 100 : 0;
              return (
                <li key={m.merchant_key} className="grid grid-cols-[2rem_minmax(0,1fr)_7rem] items-center gap-4 py-2.5">
                  <span className="text-xs tabular-nums text-muted-foreground">{i + 1}</span>
                  <div className="min-w-0">
                    <div className="flex items-baseline gap-2">
                      <span className="truncate text-sm font-medium">{m.merchant_name}</span>
                      <span className="shrink-0 text-[11px] text-muted-foreground">{m.category}</span>
                    </div>
                    <div className="mt-1.5 h-1 w-full rounded-full bg-muted">
                      <div
                        className="h-1 rounded-full bg-primary"
                        style={{ width: `${max > 0 ? (spend / max) * 100 : 0}%` }}
                      />
                    </div>
                  </div>
                  <div className="text-right text-sm tabular-nums">
                    <div className="font-semibold">{formatCurrency(spend)}</div>
                    <div className="text-[11px] text-muted-foreground">{share.toFixed(1)}%</div>
                  </div>
                </li>
              );
            })}
          </ol>
        )}
      </CardContent>
    </Card>
  );
}

/** All years combined: headline totals, spend per year, a per-year table, and merchants. */
export function OverallView({ summary }: OverallViewProps) {
  const years = summary.years;
  const cardsQuery = useCards(false);
  const cards: CardInfo[] = useMemo(
    () =>
      (cardsQuery.data ?? [])
        .slice()
        .sort((a, b) => a.issuer.localeCompare(b.issuer) || a.last_four_digits.localeCompare(b.last_four_digits))
        .map((c, i) => ({
          id: c.id,
          label: `${c.issuer} ••${c.last_four_digits}`,
          color: CARD_COLORS[i % CARD_COLORS.length],
        })),
    [cardsQuery.data]
  );
  const chartData = years.map((y) => ({
    year: String(y.year),
    spend: num(y.total_spend),
  }));
  const totalDue = num(summary.total_spend) - num(summary.total_cashback);

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi
          label="Total spend, all years"
          value={formatCurrency(summary.total_spend)}
          sub={`${years.length} years with statements`}
        />
        <Kpi
          label="Average per year"
          value={formatCurrency(summary.average_per_year)}
          sub={summary.highest_year ? `Highest year ${summary.highest_year}` : undefined}
        />
        <Kpi
          label="Cashback received"
          value={formatCurrency(summary.total_cashback)}
          sub={`Total due after cashback ${formatCurrency(totalDue)}`}
        />
        <Kpi
          label="Points earned"
          value={`${Math.round(num(summary.total_points)).toLocaleString("en-IN")} pts`}
          sub={`Worth ${formatCurrency(summary.total_points_value)}`}
        />
      </div>

      <Card className="border-border/80">
        <CardContent className="p-5">
          <h3 className="text-sm font-semibold text-foreground">Spend by year</h3>
          <p className="mb-4 text-xs text-muted-foreground">Confirmed statements, card bill payments excluded.</p>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="currentColor" opacity={0.1} />
                <XAxis dataKey="year" tick={AXIS_TICK} tickLine={false} axisLine={false} />
                <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip
                  cursor={{ fill: "currentColor", opacity: 0.05 }}
                  content={(props) => <SpendTooltip {...props} labelFor={() => "Spend"} totalLabel="Total" />}
                />
                <Bar dataKey="spend" name="Spend" fill="#6366f1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      <CategoryMix />
      <TopMerchants total={num(summary.total_spend)} />
      <MerchantExplorer
        year={null}
        cards={cards}
        points={[]}
        yearTotal={num(summary.total_spend)}
        compact
      />

      <Card className="border-border/80">
        <CardContent className="overflow-x-auto p-0">
          <table className="w-full text-sm">
            <thead className="border-b text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-3 text-left font-medium">Year</th>
                <th className="px-4 py-3 text-right font-medium">Spend</th>
                <th className="px-4 py-3 text-right font-medium">Cashback</th>
                <th className="px-4 py-3 text-right font-medium">Due</th>
                <th className="px-4 py-3 text-right font-medium">Points</th>
                <th className="px-4 py-3 text-right font-medium">Transactions</th>
                <th className="px-4 py-3 text-right font-medium">Avg / month</th>
                <th className="px-4 py-3 text-right font-medium">Highest month</th>
              </tr>
            </thead>
            <tbody>
              {years.map((y) => (
                <tr key={y.year} className="border-b last:border-0">
                  <td className="px-4 py-3 font-semibold">{y.year}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatCurrency(y.total_spend)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatCurrency(y.total_cashback)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {formatCurrency(num(y.total_spend) - num(y.total_cashback))}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {Math.round(num(y.points)).toLocaleString("en-IN")}
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">{y.transaction_count.toLocaleString("en-IN")}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{formatCurrency(y.average_monthly_spend)}</td>
                  <td className="px-4 py-3 text-right text-muted-foreground">
                    {y.highest_month ? `${monthName(y.highest_month)} · ${formatCurrency(y.highest_month_spend)}` : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
