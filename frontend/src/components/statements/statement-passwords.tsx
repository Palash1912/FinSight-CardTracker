"use client";

import React, { useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Lock, Trash2, KeyRound } from "lucide-react";
import { useEmailImports } from "@/hooks/use-email";
import {
  useDeleteStatementPassword,
  useSaveStatementPassword,
  useStatementPasswords,
} from "@/hooks/use-statement-passwords";

// Issuers the app accepts a statement password for (SBI Cards is deferred).
const ISSUER_LABELS: Record<string, string> = {
  icici: "ICICI Bank",
  hsbc: "HSBC",
  axis: "Axis Bank",
  hdfc: "HDFC Bank",
  scapia: "Scapia (Federal Bank)",
};

interface StatementPasswordsProps {
  /** Called after a password is saved, so the caller can re-run the Gmail sync. */
  onSaved?: () => void;
}

/**
 * Asks for statement PDF passwords when a sync could not open a file, and lists the saved ones.
 * Passwords are stored encrypted on the server and are never shown again.
 */
export function StatementPasswords({ onSaved }: StatementPasswordsProps) {
  const { data: imports = [] } = useEmailImports(50);
  const { data: saved = [] } = useStatementPasswords();
  const saveMutation = useSaveStatementPassword();
  const deleteMutation = useDeleteStatementPassword();

  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});

  // Issuers whose latest import is waiting for a password.
  const needed = useMemo(() => {
    const issuers = new Set<string>();
    for (const imp of imports) {
      if (imp.status === "password_required" && imp.issuer && ISSUER_LABELS[imp.issuer]) {
        issuers.add(imp.issuer);
      }
    }
    return Array.from(issuers);
  }, [imports]);

  const handleSave = async (issuer: string) => {
    const password = (drafts[issuer] ?? "").trim();
    if (!password) return;
    setErrors((e) => ({ ...e, [issuer]: "" }));
    try {
      await saveMutation.mutateAsync({ issuer, password });
      setDrafts((d) => ({ ...d, [issuer]: "" }));
      onSaved?.();
    } catch (err) {
      setErrors((e) => ({
        ...e,
        [issuer]: err instanceof Error ? err.message : "Could not save the password.",
      }));
    }
  };

  if (needed.length === 0 && saved.length === 0) return null;

  return (
    <div className="space-y-3">
      {needed.length > 0 && (
        <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-amber-700 dark:text-amber-400">
            <Lock className="h-3.5 w-3.5" />
            Statement password needed
          </div>
          <p className="text-[11px] text-muted-foreground">
            These statements are password-protected. Enter the password once. It is stored
            encrypted in your local database and reused for later statements from that bank.
          </p>
          {needed.map((issuer) => (
            <div key={issuer} className="space-y-1.5">
              <label htmlFor={`pwd-${issuer}`} className="text-xs font-medium">
                {ISSUER_LABELS[issuer]}
              </label>
              <div className="flex gap-2">
                <Input
                  id={`pwd-${issuer}`}
                  type="password"
                  autoComplete="off"
                  value={drafts[issuer] ?? ""}
                  onChange={(e) => setDrafts((d) => ({ ...d, [issuer]: e.target.value }))}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleSave(issuer);
                  }}
                  placeholder="Statement password"
                  className="h-9 text-xs"
                />
                <Button
                  size="sm"
                  className="h-9"
                  disabled={saveMutation.isPending || !(drafts[issuer] ?? "").trim()}
                  onClick={() => handleSave(issuer)}
                >
                  Save &amp; sync
                </Button>
              </div>
              {errors[issuer] && (
                <p className="text-[11px] text-destructive">{errors[issuer]}</p>
              )}
            </div>
          ))}
        </div>
      )}

      {saved.length > 0 && (
        <div className="rounded-lg border p-3 space-y-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-muted-foreground">
            <KeyRound className="h-3.5 w-3.5" />
            Saved statement passwords
          </div>
          <div className="divide-y">
            {saved.map((item) => (
              <div
                key={`${item.issuer}-${item.label}`}
                className="py-2 flex items-center justify-between text-xs"
              >
                <div className="flex items-center gap-2">
                  <span className="font-medium">
                    {item.issuer_label}
                    {item.label ? ` · ${item.label}` : ""}
                  </span>
                  <Badge variant="secondary" className="text-[10px]">
                    Saved
                  </Badge>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-7 text-destructive"
                  disabled={deleteMutation.isPending}
                  onClick={() => deleteMutation.mutate({ issuer: item.issuer, label: item.label })}
                  aria-label={`Remove ${item.issuer_label} password`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
