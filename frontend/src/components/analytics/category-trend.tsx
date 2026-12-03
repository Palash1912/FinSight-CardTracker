"use client";

import React from "react";
import { Area, AreaChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useCategoryTrend } from "@/hooks/use-analytics";
import { SpendTooltip } from "./spend-tooltip";
import { AXIS_TICK, CARD_COLORS, LEGEND_STYLE, MONTH_LABELS, num } from "./shared";

export function CategoryTrend({ year }: { year: number }) {
  const { months, isLoading } = useCategoryTrend(year);

  const totals = new Map<string, number>();
  for (const m of months) {
    for (const c of m.data) {
      totals.set(c.category, (totals.get(c.category) ?? 0) + num(c.total_spend));
    }
  }
  const top = [...totals.entries()].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([name]) => name);

  const rows = MONTH_LABELS.map((name, i) => {
    const row: Record<string, string | number> = { name };
    for (const cat of top) row[cat] = 0;
    for (const c of months[i]?.data ?? []) {
      if (top.includes(c.category)) row[c.category] = num(c.total_spend);
    }
    return row;
  });

  return (
    <Card className="border-border/80">
      <CardHeader className="pb-2">
        <CardTitle className="text-base font-semibold">Category trend (top 6)</CardTitle>
      </CardHeader>
      <CardContent className="h-72">
        {isLoading ? (
          <p className="flex h-full items-center justify-center text-sm text-muted-foreground">Loading…</p>
        ) : top.length === 0 ? (
          <p className="flex h-full items-center justify-center text-sm text-muted-foreground">
            No categorised spend for this year.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="hsl(var(--border))" />
              <XAxis dataKey="name" tick={AXIS_TICK} />
              <YAxis
                tickFormatter={(v) => `₹${Math.round(Number(v) / 1000)}k`}
                tick={AXIS_TICK}
                width={56}
              />
              <Tooltip
                cursor={{ stroke: "hsl(var(--muted-foreground))", strokeOpacity: 0.4 }}
                animationDuration={120}
                content={(props) => <SpendTooltip {...props} totalLabel="Top 6 total" />}
              />
              <Legend wrapperStyle={LEGEND_STYLE} />
              {top.map((cat, i) => (
                <Area
                  key={cat}
                  type="monotone"
                  dataKey={cat}
                  stackId="cat"
                  stroke={CARD_COLORS[i % CARD_COLORS.length]}
                  fill={CARD_COLORS[i % CARD_COLORS.length]}
                  fillOpacity={0.5}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  );
}
