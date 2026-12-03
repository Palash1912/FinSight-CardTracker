"use client";

import { Card, CardContent } from "@/components/ui/card";
import { useStatementPoints } from "@/hooks/use-analytics";
import { formatDate } from "@/lib/utils";

const pts = (value: string | number) => `${Math.round(Number(value)).toLocaleString("en-IN")}`;
/** Shows a dash when the statement does not print this figure. */
const ptsOrDash = (value: string | number | null) => (value === null ? "—" : pts(value));

/** Points balance from each statement's reward box, next to the points counted from purchases. */
export function StatementPoints({ year }: { year: number }) {
  const { data, isLoading } = useStatementPoints(year);
  const items = data ?? [];

  return (
    <Card className="border-border/80">
      <div className="px-5 pt-5 pb-3">
        <h3 className="text-sm font-semibold text-foreground">Statement points balance</h3>
        <p className="mt-1 text-xs text-muted-foreground">
          The reward box on each statement. Bonus points are earned without a purchase, so the
          purchase totals above do not include them. Scapia statements print only the points
          earned, so their balance columns show a dash.
        </p>
      </div>
      <CardContent>
        {isLoading ? (
          <p className="py-6 text-center text-sm text-muted-foreground">Loading statement points…</p>
        ) : items.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted-foreground">
            No statement reward boxes for {year}. Only statements with a reward box appear here.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border text-xs text-muted-foreground">
                <tr>
                  <th className="px-2 py-2 text-left font-medium">Card</th>
                  <th className="px-2 py-2 text-left font-medium">Statement</th>
                  <th className="px-2 py-2 text-right font-medium">Opening</th>
                  <th className="px-2 py-2 text-right font-medium">Earned</th>
                  <th className="px-2 py-2 text-right font-medium">Adjusted</th>
                  <th className="px-2 py-2 text-right font-medium">Closing</th>
                  <th className="px-2 py-2 text-right font-medium">On purchases</th>
                  <th className="px-2 py-2 text-right font-medium">Bonus only</th>
                </tr>
              </thead>
              <tbody>
                {items.map((it) => (
                  <tr key={`${it.card_id}-${it.statement_date}`} className="border-b border-border/50">
                    <td className="px-2 py-2 font-medium">{it.card_label}</td>
                    <td className="px-2 py-2 text-muted-foreground">{formatDate(it.statement_date)}</td>
                    <td className="px-2 py-2 text-right tabular-nums">{ptsOrDash(it.opening_points)}</td>
                    <td className="px-2 py-2 text-right tabular-nums">{pts(it.earned_points)}</td>
                    <td className="px-2 py-2 text-right tabular-nums">
                      {it.disbursed_points === null || it.adjusted_points === null
                        ? "—"
                        : Number(it.disbursed_points) + Number(it.adjusted_points) > 0
                          ? `−${pts(Number(it.disbursed_points) + Number(it.adjusted_points))}`
                          : "0"}
                    </td>
                    <td className="px-2 py-2 text-right font-semibold tabular-nums">
                      {ptsOrDash(it.closing_points)}
                    </td>
                    <td className="px-2 py-2 text-right tabular-nums">{pts(it.row_points)}</td>
                    <td className="px-2 py-2 text-right tabular-nums text-amber-600 dark:text-amber-400">
                      {Number(it.bonus_points) > 0 ? `+${pts(it.bonus_points)}` : "0"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
