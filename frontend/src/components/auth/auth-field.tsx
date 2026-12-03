"use client";

import { useState, type InputHTMLAttributes } from "react";
import type { LucideIcon } from "lucide-react";
import { Eye, EyeOff } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface AuthFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  id: string;
  label: string;
  icon: LucideIcon;
  /** Adds a show/hide button. Use for password fields. */
  revealable?: boolean;
}

/** Labelled input with a leading icon, used on the auth pages. */
export function AuthField({ label, icon: Icon, revealable = false, type = "text", ...input }: AuthFieldProps) {
  const [revealed, setRevealed] = useState(false);
  const inputType = revealable && revealed ? "text" : type;

  return (
    <div className="space-y-1.5">
      <Label htmlFor={input.id} className="text-xs font-medium text-muted-foreground">
        {label}
      </Label>
      <div className="relative">
        <Icon className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          {...input}
          type={inputType}
          className="h-11 rounded-xl border-border bg-background shadow-sm pl-10 pr-10 transition-colors focus-visible:border-emerald-500/60 focus-visible:ring-emerald-500/20"
        />
        {revealable && (
          <button
            type="button"
            onClick={() => setRevealed((r) => !r)}
            aria-label={revealed ? "Hide password" : "Show password"}
            className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-lg p-1.5 text-muted-foreground transition-colors hover:text-foreground"
          >
            {revealed ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        )}
      </div>
    </div>
  );
}
