import type { CardMonthSpendPoint } from "@/lib/types";

/** Shared look for chart axis labels so they match the page typography. */
export const AXIS_TICK = {
  fontSize: 12,
  fill: "hsl(var(--muted-foreground))",
};

export const LEGEND_STYLE = {
  fontSize: 12,
  color: "hsl(var(--muted-foreground))",
};

export const MONTH_LABELS = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

/** Stable palette: a card keeps its colour across every chart on the page. */
export const CARD_COLORS = [
  "#3b82f6", // blue
  "#10b981", // emerald
  "#f59e0b", // amber
  "#8b5cf6", // purple
  "#ec4899", // pink
  "#06b6d4", // cyan
  "#f97316", // orange
  "#64748b", // slate
];

export interface CardInfo {
  id: string;
  label: string;
  color: string;
}

export function cardLabel(p: Pick<CardMonthSpendPoint, "issuer" | "last_four_digits">): string {
  return `${p.issuer} ••${p.last_four_digits}`;
}

/** Unique cards from monthly points, sorted by label, each with a fixed colour. */
export function buildCards(points: CardMonthSpendPoint[]): CardInfo[] {
  const seen = new Map<string, CardInfo>();
  for (const p of points) {
    if (!seen.has(p.card_id)) {
      seen.set(p.card_id, { id: p.card_id, label: cardLabel(p), color: "" });
    }
  }
  return [...seen.values()]
    .sort((a, b) => a.label.localeCompare(b.label))
    .map((c, i) => ({ ...c, color: CARD_COLORS[i % CARD_COLORS.length] }));
}

export function num(value: string | number | null | undefined): number {
  const n = typeof value === "number" ? value : Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
}

/** "2026-03" -> 2 (zero-based month index). */
export function monthIndex(month: string): number {
  return Number(month.slice(5, 7)) - 1;
}

export function monthName(month: string | null): string {
  if (!month) return "-";
  return `${MONTH_LABELS[monthIndex(month)]} ${month.slice(0, 4)}`;
}
