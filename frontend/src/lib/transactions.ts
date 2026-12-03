import type { Transaction } from "@/lib/types";

/** Cashback / reward credits (e.g. Flipkart or HSBC cashback), not refunds or bill payments. */
export function isCashbackTxn(tx: Pick<Transaction, "txn_type" | "original_description" | "category">): boolean {
  return (
    tx.txn_type === "credit" &&
    (/cashback/i.test(tx.original_description ?? "") || tx.category === "Rewards")
  );
}

/** Card bill payments received (BBPS / NEFT / UPI payments to the card). Mirrors the backend rule. */
export function isPaymentCreditTxn(tx: Pick<Transaction, "txn_type" | "original_description" | "category">): boolean {
  return (
    tx.txn_type === "credit" &&
    (tx.category === "Payment" || /payment|bbps/i.test(tx.original_description ?? ""))
  );
}

/** Short type label shown next to an amount: "debit", "credit", "cashback", or "payment". */
export function txnTypeLabel(tx: Pick<Transaction, "txn_type" | "original_description" | "category">): string {
  if (isCashbackTxn(tx)) return "cashback";
  if (isPaymentCreditTxn(tx)) return "payment";
  return tx.txn_type;
}
