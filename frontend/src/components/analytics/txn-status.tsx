"use client";

import React from "react";
import type { Transaction } from "@/lib/types";
import { isCashbackTxn, isPaymentCreditTxn } from "@/lib/transactions";

const STYLES = {
  cashback: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-200",
  payment: "bg-sky-100 text-sky-800 dark:bg-sky-500/20 dark:text-sky-200",
  refund: "bg-violet-100 text-violet-800 dark:bg-violet-500/20 dark:text-violet-200",
  pending: "bg-amber-100 text-amber-800 dark:bg-amber-500/20 dark:text-amber-200",
  spend: "bg-muted text-foreground",
} as const;

function statusOf(t: Transaction): { label: string; style: keyof typeof STYLES } {
  if (isCashbackTxn(t)) return { label: "Cashback", style: "cashback" };
  if (isPaymentCreditTxn(t)) return { label: "Payment received", style: "payment" };
  if (t.txn_type === "credit") return { label: "Refund", style: "refund" };
  if (t.status === "pending") return { label: "Pending", style: "pending" };
  return { label: "Spend", style: "spend" };
}

/** Coloured status pill for a transaction row. */
export function TxnStatus({ tx }: { tx: Transaction }) {
  const { label, style } = statusOf(tx);
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium ${STYLES[style]}`}>
      {label}
    </span>
  );
}

const DAY_FMT = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short" });

/** "2026-10-21" -> "Wed, 21 Oct" (parsed as a local date to avoid timezone shifts). */
export function formatDayLabel(iso: string): string {
  const [y, m, d] = iso.split("-").map(Number);
  return DAY_FMT.format(new Date(y, m - 1, d));
}
