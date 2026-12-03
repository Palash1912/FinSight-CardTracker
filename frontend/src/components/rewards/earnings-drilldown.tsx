"use client";

import React from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { SectionHeader, StatChip } from "@/components/analytics/section-header";
import { MONTH_LABELS, num } from "@/components/analytics/shared";
import { useRewardDrilldown } from "@/hooks/use-analytics";
import { formatCurrency } from "@/lib/utils";
import type { RewardDrillItem } from "@/lib/types";

const fmtPts = (n: number) => `${Math.round(n).toLocaleString("en-IN")} pts`;

function fmtDate(iso: string): string {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "2-digit", month: "short" });
}

/** Reward events behind one card's earnings, for a single billing month or the whole year. */
export function EarningsDrilldown({
  cardId,
  cardLabel,
  year,
  monthIdx,
  onClear,
}: {
  cardId: string;
  cardLabel: string;
  year: number;
  /** 0-based month index, or null for the whole year. */
  monthIdx: number | null;
  onClear: () => void;
}) {
  const scope = monthIdx === null ? `${year}` : `${MONTH_LABELS[monthIdx]} ${year}`;
  const { data = [], isLoading } = useRewardDrilldown(cardId, year, monthIdx === null ? null : monthIdx + 1);

  const cashback = data.filter((i) => i.kind === "cashback").reduce((s, i) => s + num(i.amount), 0);
  const points = data.filter((i) => i.kind === "points").reduce((s, i) => s + num(i.points), 0);
  const pointsValue = data.filter((i) => i.kind === "points").reduce((s, i) => s + num(i.inr_value), 0);

  return (
    <Card className="border-border/80">
      <SectionHeader
        title={`${cardLabel} · ${scope}`}
        subtitle={
          isLoading
            ? "Loading reward events…"
            : data.length === 0
              ? "No reward events for this card in this period."
              : `${data.length} reward event${data.length === 1 ? "" : "s"} in ${scope}.`
        }
      >
        <StatChip tone="positive" label="Cashback" value={formatCurrency(cashback)} />
        <StatChip tone="info" label="Points" value={fmtPts(points)} />
        <StatChip tone="total" label="Points value" value={formatCurrency(pointsValue)} strong />
        <Button variant="ghost" size="sm" className="ml-auto h-7 text-xs" onClick={onClear}>
          Clear
        </Button>
      </SectionHeader>
      <CardContent className="overflow-x-auto p-0">
        {data.length > 0 && (
          <table className="w-full min-w-[820px] text-xs tabular-nums">
            <thead>
              <tr className="border-b border-border/60 text-muted-foreground">
                <th className="px-4 py-2 text-left font-medium">Date</th>
                <th className="px-2 py-2 text-left font-medium">Merchant</th>
                <th className="px-2 py-2 text-left font-medium">Type</th>
                <th className="px-2 py-2 text-left font-medium">Rule</th>
                <th className="px-2 py-2 text-right font-medium">Spend</th>
                <th className="px-2 py-2 text-right font-medium">Rate</th>
                <th className="px-2 py-2 text-right font-medium">Points</th>
                <th className="px-4 py-2 text-right font-medium">Value</th>
              </tr>
            </thead>
            <tbody>
              {data.map((item: RewardDrillItem, idx) => (
                <tr key={`${item.kind}-${item.transaction_id}-${idx}`} className="border-t border-border/60 hover:bg-muted/30">
                  <td className="px-4 py-2 text-muted-foreground">{fmtDate(item.transaction_date)}</td>
                  <td className="px-2 py-2 font-medium">
                    <div className="max-w-[260px] truncate" title={item.description}>
                      {item.merchant}
                    </div>
                  </td>
                  <td className="px-2 py-2">
                    {item.kind === "cashback" ? (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-200">
                        Cashback
                      </span>
                    ) : (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800 dark:bg-amber-500/20 dark:text-amber-200">
                        Points
                      </span>
                    )}
                  </td>
                  <td className="px-2 py-2 text-muted-foreground">{item.rule_name ?? "-"}</td>
                  <td className="px-2 py-2 text-right">{formatCurrency(num(item.amount))}</td>
                  <td className="px-2 py-2 text-right text-muted-foreground">
                    {item.rate !== null ? `${(num(item.rate) * 100).toFixed(2)}%` : "-"}
                  </td>
                  <td className="px-2 py-2 text-right font-semibold">
                    {item.kind === "points" ? fmtPts(num(item.points)) : "-"}
                  </td>
                  <td className="px-4 py-2 text-right">
                    {item.kind === "cashback" ? formatCurrency(num(item.amount)) : formatCurrency(num(item.inr_value))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </CardContent>
    </Card>
  );
}
