"use client";

import React from "react";
import { Card, CardContent } from "@/components/ui/card";
import type { YearOverview } from "@/lib/types";
import { formatCurrency } from "@/lib/utils";
import { monthName, num } from "./shared";

interface YearKpisProps {
  overview: YearOverview;
  /** Previous calendar year, used for the change indicators. */
  previous?: YearOverview;
}

/** Percent change vs the previous year, or null when there is nothing to compare against. */
function percentChange(current: number, prior: number | undefined): number | null {
  if (prior === undefined || prior <= 0) return null;
  return ((current - prior) / prior) * 100;
}

export function YearKpis({ overview, previous }: YearKpisProps) {
  const spend = num(overview.total_spend);
  const cashback = num(overview.total_cashback);
  const due = spend - cashback;
  const prev = previous
    ? {
        spend: num(previous.total_spend),
        cashback: num(previous.total_cashback),
        due: num(previous.total_spend) - num(previous.total_cashback),
      }
    : undefined;

  const items: {
    key: string;
    label: string;
    value: string;
    sub?: string;
    bold?: boolean;
    delta?: number | null;
    /** Whether an increase is good news (cashback) or bad (spend). */
    upIsGood?: boolean;
  }[] = [
    {
      key: "spend",
      label: "Total spend",
      value: formatCurrency(spend),
      delta: percentChange(spend, prev?.spend),
    },
    {
      key: "avg",
      label: "Average per month",
      value: formatCurrency(num(overview.average_monthly_spend)),
    },
    {
      key: "high",
      label: "Highest month",
      value: overview.highest_month ? monthName(overview.highest_month) : "-",
      sub: overview.highest_month ? formatCurrency(num(overview.highest_month_spend)) : undefined,
    },
    {
      key: "cashback",
      label: "Cashback received",
      value: formatCurrency(cashback),
      delta: percentChange(cashback, prev?.cashback),
      upIsGood: true,
    },
    {
      key: "due",
      label: "Total due",
      value: formatCurrency(due),
      bold: true,
      delta: percentChange(due, prev?.due),
    },
    { key: "refunds", label: "Refunds", value: formatCurrency(num(overview.total_credits)) },
    { key: "txns", label: "Transactions", value: String(overview.transaction_count) },
    { key: "cards", label: "Active cards", value: String(overview.active_cards) },
  ];

  return (
    <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
      {items.map((item) => (
        <Card key={item.key} className="border-border/80">
          <CardContent className="p-5">
            <p className="text-xs font-medium text-muted-foreground">{item.label}</p>
            <p className={`mt-2 text-2xl tabular-nums ${item.bold ? "font-bold" : "font-semibold"}`}>
              {item.value}
            </p>
            {item.sub && <p className="mt-0.5 text-xs text-muted-foreground">{item.sub}</p>}
            {item.delta != null && previous && (
              <DeltaLine delta={item.delta} upIsGood={item.upIsGood ?? false} year={previous.year} />
            )}
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function DeltaLine({ delta, upIsGood, year }: { delta: number; upIsGood: boolean; year: number }) {
  const rounded = Math.round(delta);
  if (rounded === 0) {
    return <p className="mt-1 text-xs text-muted-foreground">No change vs {year}</p>;
  }
  const up = rounded > 0;
  const good = up === upIsGood;
  return (
    <p
      className={`mt-1 text-xs font-medium ${
        good ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"
      }`}
    >
      {up ? "▲" : "▼"} {Math.abs(rounded)}% vs {year}
    </p>
  );
}
