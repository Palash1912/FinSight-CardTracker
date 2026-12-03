"use client";

import React, { useMemo } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useCategorySpend, useMerchantBreakdown } from "@/hooks/use-analytics";
import { useTransactions } from "@/hooks/use-transactions";
import { isCashbackTxn, isPaymentCreditTxn } from "@/lib/transactions";
import type { CardMonthSpendPoint, Transaction } from "@/lib/types";
import { formatCurrency } from "@/lib/utils";
import { CardMonthlyBars } from "./combined-monthly-chart";
import { SectionHeader, StatChip } from "./section-header";
import { TxnStatus, formatDayLabel } from "./txn-status";
import { type CardInfo, CARD_COLORS, MONTH_LABELS, monthIndex, num } from "./shared";

interface CardDrilldownProps {
  year: number;
  card: CardInfo;
  points: CardMonthSpendPoint[];
  cards: CardInfo[];
  /** 0-based month index, or null for the whole year. */
  selectedMonth: number | null;
  onSelectCard: (cardId: string) => void;
  onSelectMonth: (month: number | null) => void;
}

const pad = (n: number) => String(n).padStart(2, "0");

/** First and last ISO date of a 0-based month in a year. */
function monthRange(year: number, month: number): { start: string; end: string } {
  const last = new Date(year, month + 1, 0).getDate();
  return {
    start: `${year}-${pad(month + 1)}-01`,
    end: `${year}-${pad(month + 1)}-${pad(last)}`,
  };
}

const isSpend = (t: Transaction) =>
  t.txn_type === "debit" && (t.status === "posted" || t.status === "reconciled");

export function CardDrilldown({
  year,
  card,
  points,
  cards,
  selectedMonth,
  onSelectCard,
  onSelectMonth,
}: CardDrilldownProps) {
  const monthly = Array.from({ length: 12 }, () => 0);
  for (const p of points) {
    if (p.card_id === card.id) monthly[monthIndex(p.month)] += num(p.total_spend);
  }

  const range =
    selectedMonth === null
      ? { start: `${year}-01-01`, end: `${year}-12-31` }
      : monthRange(year, selectedMonth);
  const monthLabel = selectedMonth === null ? `${year}` : `${MONTH_LABELS[selectedMonth]} ${year}`;

  const categories = useCategorySpend(card.id, range.start, range.end, "statement");
  const yearMerchants = useMerchantBreakdown({ year, cardId: card.id });
  const txns = useTransactions(
    {
      cardId: card.id,
      startDate: range.start,
      endDate: range.end,
      dateBasis: "statement",
      pageSize: 200,
    },
    { enabled: selectedMonth !== null }
  );

  // Month view: merchants computed from that month's transactions. Year view: server breakdown.
  const topMerchants = useMemo(() => {
    if (selectedMonth === null) {
      return (yearMerchants.data ?? []).slice(0, 10).map((m) => ({
        key: m.merchant_key,
        name: m.merchant_name,
        category: m.category,
        total: num(m.total_spend),
        count: m.transaction_count,
      }));
    }
    const byKey = new Map<string, { key: string; name: string; category: string; total: number; count: number }>();
    for (const t of (txns.data?.items ?? []).filter(isSpend)) {
      const name = t.merchant_name || t.cleaned_description;
      const key = t.merchant_key || name.toUpperCase();
      const row = byKey.get(key) ?? { key, name, category: t.category, total: 0, count: 0 };
      row.total += num(t.amount);
      row.count += 1;
      byKey.set(key, row);
    }
    return [...byKey.values()].sort((a, b) => b.total - a.total).slice(0, 10);
  }, [selectedMonth, yearMerchants.data, txns.data]);

  const donut = (categories.data ?? []).map((c, i) => ({
    name: c.category,
    value: num(c.total_spend),
    color: CARD_COLORS[i % CARD_COLORS.length],
  }));

  const items = txns.data?.items ?? [];
  const sortedItems = [...items].sort((a, b) => b.transaction_date.localeCompare(a.transaction_date));
  const monthSpend = items.filter(isSpend).reduce((s, t) => s + num(t.amount), 0);
  const isCashback = isCashbackTxn;
  const monthCashback = items
    .filter(isCashback)
    .reduce((s, t) => s + num(t.amount), 0);
  const monthPayments = items
    .filter(isPaymentCreditTxn)
    .reduce((s, t) => s + num(t.amount), 0);
  const monthCredits = items
    .filter((t) => t.txn_type === "credit" && !isCashback(t) && !isPaymentCreditTxn(t))
    .reduce((s, t) => s + num(t.amount), 0);

  // One-line takeaways shown under each section title.
  const yearTotal = monthly.reduce((sum, v) => sum + v, 0);
  const peakIdx = monthly.indexOf(Math.max(...monthly));
  const activeMonths = monthly.filter((v) => v > 0);
  const monthInsight =
    yearTotal > 0
      ? `Peak ${MONTH_LABELS[peakIdx]} at ${formatCurrency(monthly[peakIdx])} · avg ${formatCurrency(
          yearTotal / activeMonths.length
        )} per active month`
      : "No spend recorded this year";

  const catTotal = donut.reduce((sum, d) => sum + d.value, 0);
  const catInsight =
    donut[0] && catTotal > 0
      ? `${donut[0].name} is ${Math.round((donut[0].value / catTotal) * 100)}% of ${monthLabel} spend`
      : monthLabel;

  const merchInsight =
    topMerchants[0] && catTotal > 0
      ? `${topMerchants[0].name} is ${Math.round((topMerchants[0].total / catTotal) * 100)}% of ${monthLabel} spend`
      : undefined;

  // Spend per day (month view), used for day headers and the biggest-day summary.
  const dayTotals = new Map<string, number>();
  for (const t of sortedItems) {
    if (!isSpend(t)) continue;
    dayTotals.set(t.transaction_date, (dayTotals.get(t.transaction_date) ?? 0) + num(t.amount));
  }
  const biggestDay = [...dayTotals.entries()].sort((a, b) => b[1] - a[1])[0];
  const txnSubtitle =
    selectedMonth !== null && items.length > 0
      ? [
          `${items.length} transactions`,
          biggestDay
            ? `biggest day ${formatDayLabel(biggestDay[0])} (${formatCurrency(biggestDay[1])})`
            : null,
          (txns.data?.total ?? 0) > items.length
            ? `showing first ${items.length} of ${txns.data?.total}`
            : null,
        ]
          .filter(Boolean)
          .join(" · ")
      : undefined;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-sm text-muted-foreground">Drill into:</span>
        {cards.map((c) => (
          <button
            key={c.id}
            type="button"
            onClick={() => onSelectCard(c.id)}
            className={`rounded-full border px-3 py-1 text-xs ${
              c.id === card.id ? "border-primary bg-primary/10 font-semibold" : "border-border"
            }`}
          >
            <span
              className="mr-1.5 inline-block h-2 w-2 rounded-full"
              style={{ backgroundColor: c.color }}
            />
            {c.label}
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-md border border-border/70 bg-muted/30 px-3 py-2 text-sm">
        <span>
          Showing <span className="font-semibold">{card.label}</span> · {monthLabel}
        </span>
        {selectedMonth !== null && (
          <Button size="sm" variant="outline" onClick={() => onSelectMonth(null)}>
            Whole year
          </Button>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="border-border/80 lg:col-span-2">
          <SectionHeader
            title={`${card.label} by month`}
            subtitle={`${monthInsight} · click a bar to select a month`}
          />
          <CardContent className="h-64">
            <CardMonthlyBars
              values={monthly}
              color={card.color}
              selectedIndex={selectedMonth}
              onSelect={onSelectMonth}
            />
          </CardContent>
          <CardContent className="pt-0">
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-4 xl:grid-cols-6">
              {MONTH_LABELS.map((m, i) => {
                const prev = i > 0 ? monthly[i - 1] : 0;
                const change = prev > 0 && monthly[i] > 0 ? ((monthly[i] - prev) / prev) * 100 : null;
                const selected = selectedMonth === i;
                return (
                  <button
                    key={m}
                    type="button"
                    onClick={() => onSelectMonth(selected ? null : i)}
                    className={`rounded-md border px-3 py-2 text-left transition-colors ${
                      selected
                        ? "border-primary bg-primary/10"
                        : "border-border/70 bg-card hover:bg-muted/40"
                    }`}
                  >
                    <p className="text-xs font-medium text-muted-foreground">{m}</p>
                    <p
                      className={`mt-0.5 text-sm tabular-nums ${
                        monthly[i] > 0 ? "font-semibold text-foreground" : "text-muted-foreground"
                      }`}
                    >
                      {monthly[i] > 0 ? formatCurrency(monthly[i]) : "—"}
                    </p>
                    <p className="mt-0.5 min-h-[1rem] text-xs">
                      {change === null ? null : (
                        <span
                          className={`tabular-nums ${
                            change > 0
                              ? "text-red-600 dark:text-red-400"
                              : "text-emerald-600 dark:text-emerald-400"
                          }`}
                        >
                          {change > 0 ? "▲" : "▼"} {Math.abs(change).toFixed(0)}% vs prev
                        </span>
                      )}
                    </p>
                  </button>
                );
              })}
            </div>
          </CardContent>
        </Card>

        <Card className="border-border/80">
          <SectionHeader title="Categories" subtitle={catInsight} />
          <CardContent className="flex h-[360px] flex-col gap-3">
            {donut.length === 0 ? (
              <p className="flex h-full items-center justify-center text-sm text-muted-foreground">
                No categorised spend.
              </p>
            ) : (
              <>
                <div className="min-h-0 flex-1">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={donut}
                        dataKey="value"
                        nameKey="name"
                        innerRadius="52%"
                        outerRadius="90%"
                        paddingAngle={1}
                      >
                        {donut.map((d) => (
                          <Cell key={d.name} fill={d.color} />
                        ))}
                      </Pie>
                      <Tooltip formatter={(value) => formatCurrency(num(value as number))} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <ul className="space-y-1 text-xs">
                  {donut.slice(0, 4).map((d) => (
                    <li key={d.name} className="flex items-center justify-between gap-2">
                      <span className="flex min-w-0 items-center gap-2">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: d.color }} />
                        <span className="truncate">{d.name}</span>
                      </span>
                      <span className="tabular-nums text-muted-foreground">
                        {catTotal > 0 ? `${Math.round((d.value / catTotal) * 100)}%` : "—"}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="border-border/80">
        <SectionHeader title={`Top merchants on ${card.label} · ${monthLabel}`} subtitle={merchInsight} />
        <CardContent>
          {topMerchants.length === 0 ? (
            <p className="text-sm text-muted-foreground">No merchant spend on this card.</p>
          ) : (
            <table className="w-full text-sm">
              <tbody>
                {topMerchants.map((m) => (
                  <tr key={m.key} className="border-t border-border/60">
                    <td className="py-2 font-medium">{m.name}</td>
                    <td className="py-2 text-muted-foreground">{m.category}</td>
                    <td className="py-2 text-right tabular-nums">{formatCurrency(m.total)}</td>
                    <td className="py-2 text-right text-muted-foreground">{m.count} txns</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <Card className="border-border/80">
        <SectionHeader
          title={`Transactions · ${card.label} · ${monthLabel}`}
          subtitle={txnSubtitle}
        >
          {selectedMonth !== null && items.length > 0 && (
            <>
              <StatChip label="Spend" value={formatCurrency(monthSpend)} />
              {monthCashback > 0 && (
                <StatChip tone="positive" label="Cashback" value={formatCurrency(monthCashback)} />
              )}
              <StatChip
                tone="total"
                strong
                label="Total due"
                value={formatCurrency(monthSpend - monthCashback)}
              />
              {monthPayments > 0 && (
                <StatChip tone="info" label="Payments received" value={formatCurrency(monthPayments)} />
              )}
              {monthCredits > 0 && (
                <StatChip label="Refunds" value={formatCurrency(monthCredits)} />
              )}
            </>
          )}
        </SectionHeader>
        <CardContent>
          {selectedMonth === null ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              Click a month above or on the chart to see its transactions.
            </p>
          ) : txns.isLoading ? (
            <p className="py-6 text-center text-sm text-muted-foreground">Loading transactions…</p>
          ) : sortedItems.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No transactions on this card in {monthLabel}.
            </p>
          ) : (
            <div className="max-h-[480px] overflow-auto">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-card text-xs text-muted-foreground">
                  <tr className="border-b border-border">
                    <th className="px-2 py-2 text-left font-medium">Date</th>
                    <th className="px-2 py-2 text-left font-medium">Merchant</th>
                    <th className="px-2 py-2 text-left font-medium">Card used</th>
                    <th className="px-2 py-2 text-left font-medium">Category</th>
                    <th className="px-2 py-2 text-left font-medium">Status</th>
                    <th className="px-2 py-2 text-right font-medium">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {sortedItems.flatMap((t, idx) => {
                    const credit = t.txn_type === "credit";
                    const newDay = idx === 0 || sortedItems[idx - 1].transaction_date !== t.transaction_date;
                    const dayRow = newDay ? (
                      <tr key={`day-${t.transaction_date}`} className="bg-muted/40">
                        <td colSpan={6} className="px-2 py-1.5 text-xs font-semibold text-foreground">
                          {formatDayLabel(t.transaction_date)}
                          <span className="ml-2 font-normal text-muted-foreground">
                            spend {formatCurrency(dayTotals.get(t.transaction_date) ?? 0)}
                          </span>
                        </td>
                      </tr>
                    ) : null;
                    const row = (
                      <tr key={t.id} className="border-b border-border/50 transition-colors hover:bg-muted/30">
                        <td className="whitespace-nowrap px-2 py-2 pl-5 tabular-nums text-muted-foreground">
                          {t.transaction_date.slice(5)}
                        </td>
                        <td className="px-2 py-2">
                          <p className="font-medium">{t.merchant_name || t.cleaned_description}</p>
                          {t.merchant_name && t.original_description && (
                            <p className="max-w-[420px] truncate text-xs text-muted-foreground">
                              {t.original_description}
                            </p>
                          )}
                        </td>
                        <td className="whitespace-nowrap px-2 py-2 tabular-nums text-muted-foreground">
                          ••{t.card_last_four ?? card.label.split("••").pop()}
                        </td>
                        <td className="px-2 py-2 text-muted-foreground">{t.category}</td>
                        <td className="px-2 py-2">
                          <TxnStatus tx={t} />
                        </td>
                        <td
                          className={`whitespace-nowrap px-2 py-2 text-right font-medium tabular-nums ${
                            credit ? "text-emerald-600 dark:text-emerald-400" : ""
                          }`}
                        >
                          {credit ? "+" : ""}
                          {formatCurrency(num(t.amount))}
                        </td>
                      </tr>
                    );
                    return dayRow ? [dayRow, row] : [row];
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
