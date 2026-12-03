"use client";

import React, { useState } from "react";
import type { CardBillStatus, CreditCard } from "@/lib/types";
import { CardVisual } from "@/components/cards/card-visual";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { formatCurrency, formatDate } from "@/lib/utils";
import { useArchiveCard } from "@/hooks/use-cards";
import { Edit2, Archive, CheckCircle2 } from "lucide-react";

interface CardSummaryCardProps {
  card: CreditCard;
  /** Live bill for this card (from /payments/bills). Drives the paid / due status. */
  bill?: CardBillStatus;
  /** The card whose statement bills this card, when it is not billed on its own. */
  billedWith?: CreditCard | null;
  /** Cards that are billed on this card's statement. */
  sharesBillWith?: CreditCard[];
  onEdit: (card: CreditCard) => void;
}

function cardTag(c: CreditCard): string {
  return `••${c.last_four_digits}`;
}

const DAY_MS = 1000 * 60 * 60 * 24;

function daysUntil(dateStr: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const target = new Date(dateStr);
  target.setHours(0, 0, 0, 0);
  return Math.round((target.getTime() - today.getTime()) / DAY_MS);
}

function utilizationColor(util: number): string {
  if (util > 70) return "bg-rose-500";
  if (util > 30) return "bg-amber-500";
  return "bg-emerald-500";
}

function StatusPill({
  bill,
  balance,
  dueDays,
}: {
  bill?: CardBillStatus;
  balance: number;
  dueDays: number;
}) {
  if (bill?.status === "PAID" || (!bill && balance <= 0)) {
    return (
      <Badge
        variant="outline"
        className="gap-1 border-emerald-500/40 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
      >
        <CheckCircle2 className="h-3 w-3" />
        Paid
      </Badge>
    );
  }
  if (bill?.is_overdue) {
    return <Badge variant="destructive">Overdue</Badge>;
  }
  if (bill?.status === "PARTIALLY_PAID") {
    return (
      <Badge variant="outline" className="border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400">
        Partly paid
      </Badge>
    );
  }
  if (balance <= 0) {
    return null;
  }
  return (
    <Badge
      variant="outline"
      className={
        dueDays <= 5
          ? "border-amber-500/40 bg-amber-500/10 text-amber-600 dark:text-amber-400"
          : "text-muted-foreground"
      }
    >
      {dueDays <= 0 ? "Due today" : `Due in ${dueDays}d`}
    </Badge>
  );
}

export function CardSummaryCard({ card, bill, billedWith, sharesBillWith = [], onEdit }: CardSummaryCardProps) {
  const archiveCard = useArchiveCard();
  const [confirmArchive, setConfirmArchive] = useState(false);

  const limit = parseFloat(card.credit_limit) || 0;
  const balance = parseFloat(card.current_balance) || 0;
  const available = parseFloat(card.available_credit) || limit - balance;
  const utilization = limit > 0 ? (balance / limit) * 100 : 0;

  // Prefer the live bill's dates; fall back to the card record when no statement exists.
  const statementDate = bill?.statement_date ?? card.current_statement_date ?? null;
  const dueDate = bill?.due_date ?? card.current_due_date ?? null;
  const dueDays = dueDate ? daysUntil(dueDate) : daysUntil(card.next_due_date);
  // One short line for linked billing cards; the full wording lives in the title tooltip.
  let linkLine: string | null = null;
  let linkTitle: string | undefined;
  if (billedWith) {
    linkLine = `Billed on ${cardTag(billedWith)}`;
    linkTitle = `This card is billed on the single statement of ${billedWith.issuer} ${cardTag(billedWith)}.`;
  } else if (sharesBillWith.length > 0) {
    linkLine = `Statement shared with ${sharesBillWith.map(cardTag).join(", ")}`;
    linkTitle = `One statement covers this card and ${sharesBillWith.map(cardTag).join(", ")}.`;
  }

  const handleArchive = async () => {
    try {
      await archiveCard.mutateAsync(card.id);
      setConfirmArchive(false);
    } catch (err) {
      console.error("Failed to archive card:", err);
    }
  };

  return (
    <Card className="flex h-full flex-col overflow-hidden border-border/80 transition-shadow duration-200 hover:shadow-md">
      <CardHeader className="p-5 pb-2">
        <div className="flex justify-center">
          <CardVisual
            issuer={card.issuer}
            cardName={card.card_name}
            network={card.network}
            lastFourDigits={card.last_four_digits}
            status={card.status}
          />
        </div>
      </CardHeader>

      <CardContent className="flex flex-1 flex-col gap-3 px-5 py-2">
        {/* Status: payment state, statement date, linked billing */}
        <div className="space-y-1.5" title={linkTitle}>
          <div className="flex items-center justify-between gap-2">
            <StatusPill bill={bill} balance={balance} dueDays={dueDays} />
            <span className="text-[11px] text-muted-foreground">
              Statement {statementDate ? formatDate(statementDate) : "—"}
            </span>
          </div>
          {linkLine && <p className="text-[11px] text-muted-foreground">{linkLine}</p>}
        </div>

        {/* Balance: outstanding, utilization, and available credit in one block */}
        <div className="space-y-2">
          <div className="flex items-baseline justify-between">
            <span className="text-xs text-muted-foreground">Outstanding</span>
            <span className="text-lg font-bold text-foreground">{formatCurrency(balance)}</span>
          </div>
          <Progress
            value={Math.min(Math.max(utilization, 0), 100)}
            indicatorClassName={utilizationColor(utilization)}
            className="h-1.5"
          />
          <p className="text-[11px] text-muted-foreground">
            {formatCurrency(available)} available of {formatCurrency(limit)}
          </p>
        </div>

        {/* Next due date (or Settled when the current bill is paid) */}
        <div className="mt-auto grid grid-cols-2 gap-3 rounded-xl bg-muted/40 px-3 py-2.5 text-xs">
          <div className="space-y-0.5">
            <div className="text-[11px] text-muted-foreground">Next statement</div>
            <div className="font-semibold text-foreground">
              {card.next_statement_date ? formatDate(card.next_statement_date) : "—"}
            </div>
          </div>
          <div className="space-y-0.5 text-right">
            <div className="text-[11px] text-muted-foreground">Next due</div>
            <div className="font-semibold text-foreground">
              {card.next_due_date ? formatDate(card.next_due_date) : "—"}
            </div>
          </div>
        </div>

        {/* Actions: icon buttons, or inline archive confirmation */}
        <div className="-mx-1 flex items-center justify-end gap-1 pb-1">
          {confirmArchive ? (
            <>
              <span className="mr-auto text-xs font-medium text-destructive">Archive this card?</span>
              <Button size="sm" variant="outline" className="h-7 px-2 text-xs" onClick={() => setConfirmArchive(false)}>
                Cancel
              </Button>
              <Button
                size="sm"
                variant="destructive"
                className="h-7 px-2 text-xs"
                onClick={handleArchive}
                disabled={archiveCard.isPending}
              >
                {archiveCard.isPending ? "Archiving…" : "Confirm"}
              </Button>
            </>
          ) : (
            <>
              <Button
                variant="ghost"
                size="icon"
                className="h-8 w-8 text-muted-foreground hover:text-foreground"
                onClick={() => onEdit(card)}
                aria-label="Edit card"
                title="Edit card"
              >
                <Edit2 className="h-3.5 w-3.5" />
              </Button>
              {card.status === "active" && (
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-8 w-8 text-muted-foreground hover:text-destructive"
                  onClick={() => setConfirmArchive(true)}
                  aria-label="Archive card"
                  title="Archive card"
                >
                  <Archive className="h-3.5 w-3.5" />
                </Button>
              )}
            </>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
