"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Check, Copy, ShieldAlert, ArrowRight } from "lucide-react";

/** Shows a recovery code once, with copy and continue actions. Used at signup and after reset. */
export function RecoveryCodePanel({
  code,
  heading,
  onContinue,
}: {
  code: string;
  heading: string;
  onContinue: () => void;
}) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
    } catch {
      // Clipboard can be blocked; the code is still on screen to copy by hand.
    }
  };

  return (
    <div className="space-y-5">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold tracking-tight">{heading}</h2>
        <p className="text-sm text-muted-foreground">
          This is the only way to reset your password. It is shown once and cannot be retrieved
          later.
        </p>
      </div>

      <div className="flex items-start gap-2.5 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-sm text-amber-800 dark:text-amber-300">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
        <p>Store it in a password manager or write it down somewhere safe.</p>
      </div>

      <div className="relative overflow-hidden rounded-2xl border-2 border-dashed border-emerald-500/40 bg-gradient-to-br from-emerald-500/10 to-indigo-500/10 p-5 text-center">
        <p className="font-mono text-lg font-semibold tracking-[0.18em] sm:text-xl">{code}</p>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Button variant="outline" className="h-11 rounded-xl" onClick={copy}>
          {copied ? <Check className="mr-2 h-4 w-4" /> : <Copy className="mr-2 h-4 w-4" />}
          {copied ? "Copied" : "Copy code"}
        </Button>
        <Button className="h-11 rounded-xl bg-gradient-to-r from-emerald-500 to-indigo-600 text-white hover:opacity-90" onClick={onContinue}>
          Continue
          <ArrowRight className="ml-2 h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}
