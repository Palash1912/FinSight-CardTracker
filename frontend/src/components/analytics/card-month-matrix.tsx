"use client";

import React from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { CardMonthSpendPoint } from "@/lib/types";

/** Always two decimals (e.g. 16,738.00) so every heatmap value reads the same. */
function formatExact(amount: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(amount);
}
import { type CardInfo, MONTH_LABELS, monthIndex, num } from "./shared";

interface CardMonthMatrixProps {
  points: CardMonthSpendPoint[];
  cards: CardInfo[];
  selectedCardId: string | null;
  selectedMonth: number | null;
  onSelectCard: (cardId: string) => void;
  onSelectCell: (cardId: string, month: number) => void;
}

export function CardMonthMatrix({
  points,
  cards,
  selectedCardId,
  selectedMonth,
  onSelectCard,
  onSelectCell,
}: CardMonthMatrixProps) {
  const cell = (cardId: string, month: number) =>
    points
      .filter((p) => p.card_id === cardId && monthIndex(p.month) === month)
      .reduce((sum, p) => sum + num(p.total_spend), 0);

  const cardTotal = (cardId: string) =>
    points.filter((p) => p.card_id === cardId).reduce((s, p) => s + num(p.total_spend), 0);

  const monthTotal = (month: number) => cards.reduce((s, c) => s + cell(c.id, month), 0);

  const grandTotal = cards.reduce((s, c) => s + cardTotal(c.id), 0);
  const maxCell = Math.max(1, ...cards.flatMap((c) => MONTH_LABELS.map((_, m) => cell(c.id, m))));

  return (
    <Card className="border-border/80">
      <CardHeader className="pb-2">
        <CardTitle className="text-base font-semibold">Card × month</CardTitle>
        <p className="text-xs text-muted-foreground">
          Click a month to see its categories, merchants and transactions. Click a card name to see
          the whole year.
        </p>
      </CardHeader>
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
            {cards.map((card) => {
              const selected = card.id === selectedCardId;
              return (
                <tr
                  key={card.id}
                  onClick={() => onSelectCard(card.id)}
                  className={`cursor-pointer border-t border-border/60 hover:bg-muted/30 ${
                    selected ? "bg-muted/40" : ""
                  }`}
                >
                  <td className="px-2 py-2 font-medium">
                    <span
                      className="mr-2 inline-block h-2.5 w-2.5 rounded-full align-middle"
                      style={{ backgroundColor: card.color }}
                    />
                    {card.label}
                  </td>
                  {MONTH_LABELS.map((_, m) => {
                    const v = cell(card.id, m);
                    // Keep the tint light (max 28%) so the figures stay readable on any card.
                    const alpha = Math.round(6 + (v / maxCell) * 22);
                    const isSelectedCell = selected && selectedMonth === m;
                    return (
                      <td
                        key={m}
                        onClick={(e) => {
                          e.stopPropagation();
                          onSelectCell(card.id, m);
                        }}
                        className={`cursor-pointer px-2 py-2 text-right text-foreground transition-shadow ${
                          isSelectedCell ? "font-semibold ring-2 ring-inset ring-primary" : ""
                        }`}
                        style={{
                          backgroundColor:
                            v > 0
                              ? `color-mix(in srgb, hsl(var(--primary)) ${alpha}%, transparent)`
                              : undefined,
                        }}
                        title={`${card.label} · ${MONTH_LABELS[m]}: ${formatExact(v)}`}
                      >
                        {v > 0 ? formatExact(v).replace("₹", "") : "-"}
                      </td>
                    );
                  })}
                  <td className="px-2 py-2 text-right font-semibold">
                    {formatExact(cardTotal(card.id))}
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="border-t-2 border-border font-semibold">
              <td className="px-2 py-2">Month total</td>
              {MONTH_LABELS.map((_, m) => (
                <td key={m} className="px-2 py-2 text-right">
                  {monthTotal(m) > 0 ? formatExact(monthTotal(m)).replace("₹", "") : "-"}
                </td>
              ))}
              <td className="px-2 py-2 text-right">{formatExact(grandTotal)}</td>
            </tr>
          </tfoot>
        </table>
      </CardContent>
    </Card>
  );
}
