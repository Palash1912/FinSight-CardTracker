"use client";

import React from "react";
import {
  Bar,
  BarChart,
  Cell,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { CardMonthSpendPoint } from "@/lib/types";
import { AXIS_TICK, type CardInfo, LEGEND_STYLE, MONTH_LABELS, monthIndex, num } from "./shared";
import { SpendTooltip } from "./spend-tooltip";

interface CombinedMonthlyChartProps {
  points: CardMonthSpendPoint[];
  cards: CardInfo[];
}

export function CombinedMonthlyChart({ points, cards }: CombinedMonthlyChartProps) {
  const rows = MONTH_LABELS.map((name, i) => {
    const row: Record<string, string | number> = { name };
    for (const card of cards) row[card.id] = 0;
    row.total = 0;
    for (const p of points) {
      if (monthIndex(p.month) !== i) continue;
      row[p.card_id] = num(row[p.card_id]) + num(p.total_spend);
      row.total = num(row.total) + num(p.total_spend);
    }
    return row;
  });

  const hasData = rows.some((r) => num(r.total) > 0);

  return (
    <Card className="border-border/80">
      <CardHeader className="pb-2">
        <CardTitle className="text-base font-semibold">Combined monthly spend</CardTitle>
      </CardHeader>
      <CardContent className="h-80">
        {!hasData ? (
          <p className="flex h-full items-center justify-center text-sm text-muted-foreground">
            No spend recorded for this year.
          </p>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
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
                    labelFor={(key) => cards.find((c) => c.id === key)?.label ?? key}
                  />
                )}
              />
              <Legend
                wrapperStyle={LEGEND_STYLE}
                formatter={(value) =>
                  value === "total"
                    ? "Month total"
                    : cards.find((c) => c.id === value)?.label ?? String(value)
                }
              />
              {cards.map((card) => (
                <Bar
                  key={card.id}
                  dataKey={card.id}
                  stackId="spend"
                  fill={card.color}
                  animationDuration={350}
                  activeBar={{ fillOpacity: 0.8 }}
                />
              ))}
              <Line
                dataKey="total"
                stroke="hsl(var(--foreground))"
                strokeOpacity={0.5}
                strokeWidth={1.5}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 0 }}
                animationDuration={350}
                legendType="none"
              />
            </ComposedChart>
          </ResponsiveContainer>
        )}
      </CardContent>
    </Card>
  );
}

/** Compact single-card monthly bars (used in drill-down). Click a bar to select that month. */
export function CardMonthlyBars({
  values,
  color,
  selectedIndex = null,
  onSelect,
}: {
  values: number[];
  color: string;
  selectedIndex?: number | null;
  onSelect?: (index: number | null) => void;
}) {
  const rows = MONTH_LABELS.map((name, i) => ({ name, spend: values[i] ?? 0 }));
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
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
          content={(props) => <SpendTooltip {...props} labelFor={() => "Spend"} />}
        />
        <Bar
          dataKey="spend"
          radius={[4, 4, 0, 0]}
          animationDuration={350}
          cursor={onSelect ? "pointer" : undefined}
          onClick={(_data: unknown, index: number) => {
            if (!onSelect) return;
            onSelect(index === selectedIndex ? null : index);
          }}
        >
          {rows.map((_, i) => (
            <Cell
              key={i}
              fill={color}
              fillOpacity={selectedIndex === null || selectedIndex === i ? 1 : 0.3}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
