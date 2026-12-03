import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { format, parseISO } from "date-fns";

/**
 * Merge Tailwind CSS classes with clsx and tailwind-merge.
 * Handles conditional classes and resolves conflicts.
 */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Format a number or decimal string as currency.
 * Defaults to Indian Rupee (INR) formatting.
 */
export function formatCurrency(amount: number | string, currency: string = "INR"): string {
  const num = typeof amount === "string" ? parseFloat(amount) || 0 : amount;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(num);
}

/**
 * Total credit limit across cards. Cards from the same issuer share one limit, so each
 * issuer group (first word of the issuer, lowercased) counts once at its largest limit.
 * Mirrors backend/app/services/credit_limits.py.
 */
export function pooledCreditLimit(
  cards: { issuer: string; credit_limit: string | number }[]
): number {
  const byGroup = new Map<string, number>();
  for (const c of cards) {
    const key = (c.issuer.trim().toLowerCase().split(/\s+/)[0]) ?? "";
    const limit = typeof c.credit_limit === "string" ? parseFloat(c.credit_limit) || 0 : c.credit_limit;
    byGroup.set(key, Math.max(byGroup.get(key) ?? 0, limit));
  }
  let total = 0;
  for (const v of byGroup.values()) total += v;
  return total;
}

/**
 * Format a date to a human-readable string.
 * Accepts Date objects or ISO date strings.
 */
export function formatDate(date: Date | string): string {
  const d = typeof date === "string" ? parseISO(date) : date;
  return format(d, "dd MMM yyyy");
}
