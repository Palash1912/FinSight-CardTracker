"use client";

import { AlertCircle, Info } from "lucide-react";

export function AuthAlert({ message, tone = "error" }: { message: string; tone?: "error" | "info" }) {
  const isError = tone === "error";
  const Icon = isError ? AlertCircle : Info;
  return (
    <div
      role={isError ? "alert" : "status"}
      className={
        isError
          ? "flex items-start gap-2.5 rounded-xl border border-destructive/30 bg-destructive/10 p-3 text-sm text-destructive"
          : "flex items-start gap-2.5 rounded-xl border border-indigo-500/30 bg-indigo-500/10 p-3 text-sm text-indigo-700 dark:text-indigo-300"
      }
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <p>{message}</p>
    </div>
  );
}
