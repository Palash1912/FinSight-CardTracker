"use client";

import type { ReactNode } from "react";
import { TrendingUp } from "lucide-react";

/** Shared layout for sign in, sign up and password reset: branded background and a glass card. */
export function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <main className="relative min-h-screen overflow-hidden bg-background">
      {/* Soft colour glows behind the card */}
      <div aria-hidden className="pointer-events-none absolute inset-0">
        <div className="absolute -left-32 -top-32 h-[28rem] w-[28rem] rounded-full bg-emerald-500/25 blur-3xl" />
        <div className="absolute -right-32 top-1/4 h-[28rem] w-[28rem] rounded-full bg-indigo-500/25 blur-3xl" />
        <div className="absolute -bottom-40 left-1/3 h-[26rem] w-[26rem] rounded-full bg-fuchsia-500/15 blur-3xl" />
      </div>

      <div className="relative flex min-h-screen items-center justify-center p-4 sm:p-6">
        <div className="w-full max-w-md">
          <div className="mb-6 flex flex-col items-center gap-3 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-gradient-to-br from-emerald-400 via-teal-500 to-indigo-600 shadow-xl shadow-emerald-500/30">
              <TrendingUp className="h-7 w-7 text-white" />
            </div>
            <p className="text-sm font-semibold tracking-[0.2em] text-muted-foreground uppercase">
              FinSight AI
            </p>
          </div>

          <div className="rounded-3xl border border-white/10 bg-card/70 p-7 shadow-2xl shadow-black/10 backdrop-blur-xl sm:p-8">
            <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
            <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{subtitle}</p>
            <div className="mt-6">{children}</div>
          </div>

          {footer && <div className="mt-6 text-center text-sm text-muted-foreground">{footer}</div>}
        </div>
      </div>
    </main>
  );
}
