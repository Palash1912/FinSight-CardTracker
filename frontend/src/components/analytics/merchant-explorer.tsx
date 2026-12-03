"use client";

import React, { useMemo, useState } from "react";
import { Bar, BarChart, ResponsiveContainer } from "recharts";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { useCategorySpend, useMerchantBreakdown } from "@/hooks/use-analytics";
import { useTransactions } from "@/hooks/use-transactions";
import type { CardMonthSpendPoint, MerchantYearPoint } from "@/lib/types";
import { formatCurrency, formatDate } from "@/lib/utils";
import { type CardInfo, num } from "./shared";

type SortKey = "total_spend" | "merchant_name" | "transaction_count" | "average_ticket" | "last_date";

interface MerchantExplorerProps {
  /** Calendar year, or null for all years combined. */
  year: number | null;
  /** Hides the average ticket, cards, and sparkline columns for a lighter table. */
  compact?: boolean;
  cards: CardInfo[];
  points: CardMonthSpendPoint[];
  yearTotal: number;
}

export function MerchantExplorer({ year, cards, points, yearTotal, compact = false }: MerchantExplorerProps) {
  const [search, setSearch] = useState("");
  const [cardId, setCardId] = useState("");
  const [category, setCategory] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("total_spend");
  const [sortDesc, setSortDesc] = useState(true);
  const [showAll, setShowAll] = useState(false);
  const [selected, setSelected] = useState<MerchantYearPoint | null>(null);

  const breakdown = useMerchantBreakdown({
    year,
    cardId: cardId || undefined,
    category: category || undefined,
    search: search.trim() || undefined,
  });
  const categories = useCategorySpend(
    undefined,
    year ? `${year}-01-01` : undefined,
    year ? `${year}-12-31` : undefined,
    "statement"
  );

  const rows = useMemo(() => {
    const list = [...(breakdown.data ?? [])];
    // sign = -1 sorts descending (larger first); the comparator is sign * (a - b)
    const sign = sortDesc ? -1 : 1;
    const value = (m: MerchantYearPoint): number | string => {
      switch (sortKey) {
        case "merchant_name":
          return m.merchant_name.toLowerCase();
        case "transaction_count":
          return m.transaction_count;
        case "average_ticket":
          return num(m.average_ticket);
        case "last_date":
          return m.last_date;
        default:
          return num(m.total_spend);
      }
    };
    list.sort((a, b) => {
      const va = value(a);
      const vb = value(b);
      if (va < vb) return sign * -1;
      if (va > vb) return sign;
      return 0;
    });
    return list;
  }, [breakdown.data, sortKey, sortDesc]);

  const visible = showAll ? rows : rows.slice(0, 50);

  const toggleSort = (key: SortKey) => {
    if (key === sortKey) setSortDesc(!sortDesc);
    else {
      setSortKey(key);
      setSortDesc(true);
    }
  };

  const header = (label: string, key: SortKey, align: "left" | "right" = "right") => (
    <th className={`px-2 py-2 font-medium ${align === "right" ? "text-right" : "text-left"}`}>
      <button type="button" onClick={() => toggleSort(key)} className="hover:text-foreground">
        {label}
        {sortKey === key ? (sortDesc ? " ↓" : " ↑") : ""}
      </button>
    </th>
  );

  return (
    <Card className="border-border/80">
      <CardHeader className="pb-3">
        <CardTitle className="text-base font-semibold">Where did my money go</CardTitle>
        <div className="mt-2 flex flex-wrap gap-2">
          <Input
            placeholder="Search merchant…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-9 w-56"
          />
          <select
            aria-label="Filter by card"
            value={cardId}
            onChange={(e) => setCardId(e.target.value)}
            className="h-9 rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="">All cards</option>
            {cards.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by category"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="h-9 rounded-md border border-input bg-background px-3 text-sm"
          >
            <option value="">All categories</option>
            {(categories.data ?? []).map((c) => (
              <option key={c.category} value={c.category}>
                {c.category}
              </option>
            ))}
          </select>
        </div>
      </CardHeader>
      <CardContent className="overflow-x-auto">
        {breakdown.isLoading ? (
          <p className="py-6 text-center text-sm text-muted-foreground">Loading merchants…</p>
        ) : rows.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted-foreground">No merchants match these filters.</p>
        ) : (
          <table className={`w-full text-sm tabular-nums ${compact ? "min-w-[600px]" : "min-w-[820px]"}`}>
            <thead className="text-xs text-muted-foreground">
              <tr>
                {header("Merchant", "merchant_name", "left")}
                <th className="px-2 py-2 text-left font-medium">Category</th>
                {header("Spend", "total_spend")}
                <th className="px-2 py-2 text-right font-medium">{year ? "% of year" : "% of total"}</th>
                {header("Txns", "transaction_count")}
                {!compact && header("Avg ticket", "average_ticket")}
                {!compact && <th className="px-2 py-2 text-left font-medium">Cards</th>}
                {header("Last", "last_date")}
                {!compact && <th className="px-2 py-2 text-left font-medium">Monthly</th>}
              </tr>
            </thead>
            <tbody>
              {visible.map((m) => {
                const spend = num(m.total_spend);
                const share = yearTotal > 0 ? (spend / yearTotal) * 100 : 0;
                const spark = m.monthly_spend.map((v, i) => ({ i, v: num(v) }));
                return (
                  <tr
                    key={m.merchant_key}
                    onClick={() => setSelected(m)}
                    className="cursor-pointer border-t border-border/60 hover:bg-muted/30"
                  >
                    <td className="px-2 py-2 font-medium">{m.merchant_name}</td>
                    <td className="px-2 py-2">
                      <Badge variant="outline" className="text-[10px]">
                        {m.category}
                      </Badge>
                    </td>
                    <td className="px-2 py-2 text-right font-semibold">{formatCurrency(spend)}</td>
                    <td className="px-2 py-2 text-right text-muted-foreground">{share.toFixed(1)}%</td>
                    <td className="px-2 py-2 text-right">{m.transaction_count}</td>
                    {!compact && <td className="px-2 py-2 text-right">{formatCurrency(num(m.average_ticket))}</td>}
                    {!compact && <td className="px-2 py-2 text-xs text-muted-foreground">{m.cards.length}</td>}
                    <td className="px-2 py-2 whitespace-nowrap text-xs text-muted-foreground">{formatDate(m.last_date)}</td>
                    {!compact && (
                    <td className="px-2 py-2 w-24">
                          <div className="h-6 w-20">
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart data={spark}>
                                <Bar dataKey="v" fill="hsl(var(--primary))" />
                              </BarChart>
                            </ResponsiveContainer>
                          </div>
                        </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
        {rows.length > 50 && (
          <div className="pt-3 text-center">
            <Button variant="outline" size="sm" onClick={() => setShowAll(!showAll)}>
              {showAll ? "Show top 50" : `Show all ${rows.length}`}
            </Button>
          </div>
        )}
        <p className="pt-2 text-xs text-muted-foreground">
          {year !== null
            ? `Year total ${formatCurrency(yearTotal)} across ${points.length} card-months.`
            : `Total across all years ${formatCurrency(yearTotal)}.`}
        </p>
      </CardContent>

      <MerchantDialog
        merchant={selected}
        year={year}
        cards={cards}
        onClose={() => setSelected(null)}
      />
    </Card>
  );
}

function MerchantDialog({
  merchant,
  year,
  cards,
  onClose,
}: {
  merchant: MerchantYearPoint | null;
  year: number | null;
  cards: CardInfo[];
  onClose: () => void;
}) {
  const txns = useTransactions({
    merchantKey: merchant?.merchant_key,
    startDate: year ? `${year}-01-01` : undefined,
    endDate: year ? `${year}-12-31` : undefined,
    dateBasis: "statement",
    pageSize: 200,
  });

  return (
    <Dialog open={!!merchant} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle>{merchant?.merchant_name}</DialogTitle>
          <DialogDescription>
            {merchant
              ? `${formatCurrency(num(merchant.total_spend))} over ${merchant.transaction_count} transactions ${year ? `in ${year}` : "across all years"} • ${merchant.cards.join(", ")}`
              : ""}
          </DialogDescription>
        </DialogHeader>
        {merchant && (
          <div className="h-32">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={merchant.monthly_spend.map((v, i) => ({ i, v: num(v) }))}>
                <Bar dataKey="v" fill="hsl(var(--primary))" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full text-xs">
            <thead className="text-muted-foreground">
              <tr>
                <th className="py-1 text-left font-medium">Date</th>
                <th className="py-1 text-left font-medium">Card</th>
                <th className="py-1 text-left font-medium">Description</th>
                <th className="py-1 text-right font-medium">Amount</th>
              </tr>
            </thead>
            <tbody>
              {(txns.data?.items ?? []).map((t) => (
                <tr key={t.id} className="border-t border-border/60">
                  <td className="py-1.5">{formatDate(t.transaction_date)}</td>
                  <td className="py-1.5">
                    {cards.find((c) => c.id === t.card_id)?.label ?? "-"}
                  </td>
                  <td className="py-1.5 truncate max-w-xs">{t.original_description}</td>
                  <td className="py-1.5 text-right tabular-nums">{formatCurrency(num(t.amount))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </DialogContent>
    </Dialog>
  );
}
