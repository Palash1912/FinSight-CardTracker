"use client";

import React from "react";
import { CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** Accent-bar title band used by the drill-down cards. Children render as stat pills below the title. */
export function SectionHeader({
  title,
  subtitle,
  children,
}: {
  title: string;
  subtitle?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <CardHeader className="space-y-2 border-b border-border/60 bg-gradient-to-r from-transparent via-primary/5 to-primary/10 px-5 py-4">
      <div className="flex items-center gap-2">
        <span className="h-4 w-1 rounded-full bg-primary" aria-hidden />
        <CardTitle className="text-sm font-semibold tracking-tight">{title}</CardTitle>
      </div>
      {subtitle && <p className="text-xs text-muted-foreground">{subtitle}</p>}
      {children && <div className="flex flex-wrap items-center gap-2 pt-1">{children}</div>}
    </CardHeader>
  );
}

const TONES = {
  neutral: "border border-border bg-background text-foreground",
  positive: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-200",
  info: "bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-200",
  total: "bg-foreground text-background shadow-sm",
} as const;

/** A labelled figure pill, e.g. "Cashback ₹213". */
export function StatChip({
  label,
  value,
  tone = "neutral",
  strong = false,
}: {
  label: string;
  value: string;
  tone?: keyof typeof TONES;
  strong?: boolean;
}) {
  return (
    <div className={cn("flex items-baseline gap-1.5 rounded-lg px-2.5 py-1 text-xs", TONES[tone])}>
      <span className="font-medium opacity-80">{label}</span>
      <span className={cn("tabular-nums", strong ? "text-sm font-bold" : "font-semibold")}>{value}</span>
    </div>
  );
}
