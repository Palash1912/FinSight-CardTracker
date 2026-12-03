"use client";

import React from "react";
import { formatCurrency } from "@/lib/utils";
import { num } from "./shared";

interface TooltipEntry {
  dataKey?: string | number;
  name?: string | number;
  value?: string | number | readonly (string | number)[];
  color?: string;
}

interface SpendTooltipProps {
  active?: boolean;
  payload?: readonly TooltipEntry[];
  label?: string | number;
  /** Maps a dataKey to a human label (card name). */
  labelFor?: (key: string) => string;
  /** Footer label; the total is the "total" series if present, otherwise the sum of listed rows. */
  totalLabel?: string;
}

/** Tooltip for monthly spend: lists only series with a value that month, total last. */
export function SpendTooltip({
  active,
  payload,
  label,
  labelFor,
  totalLabel = "Month total",
}: SpendTooltipProps) {
  if (!active || !payload?.length) return null;

  const rows = payload
    .filter((e) => num(e.value as string | number) > 0 && e.dataKey !== "total")
    .map((e) => ({
      key: String(e.dataKey),
      color: e.color,
      value: num(e.value as string | number),
    }))
    .sort((a, b) => b.value - a.value);

  const totalEntry = payload.find((e) => e.dataKey === "total");
  const total = totalEntry
    ? num(totalEntry.value as string | number)
    : rows.reduce((sum, r) => sum + r.value, 0);

  return (
    <div className="min-w-[190px] rounded-lg border border-border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-lg">
      <p className="mb-1.5 font-semibold">{label}</p>
      <ul className="space-y-1">
        {rows.map((r) => (
          <li key={r.key} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted-foreground">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: r.color }} />
              {labelFor ? labelFor(r.key) : r.key}
            </span>
            <span className="tabular-nums">{formatCurrency(r.value)}</span>
          </li>
        ))}
      </ul>
      {rows.length > 0 && (
        <div className="mt-2 flex items-center justify-between gap-4 border-t border-border pt-1.5 font-semibold">
          <span>{totalLabel}</span>
          <span className="tabular-nums">{formatCurrency(total)}</span>
        </div>
      )}
    </div>
  );
}
