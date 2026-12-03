"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, KeyRound, Lock, Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/auth/auth-shell";
import { AuthField } from "@/components/auth/auth-field";
import { AuthAlert } from "@/components/auth/auth-alert";
import { RecoveryCodePanel } from "@/components/auth/recovery-code-panel";
import { useResetPassword } from "@/hooks/use-auth";

export default function ResetPasswordPage() {
  const router = useRouter();
  const reset = useResetPassword();
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [newCode, setNewCode] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (password !== confirm) {
      setLocalError("Passwords do not match.");
      return;
    }
    try {
      const res = await reset.mutateAsync({
        email: email.trim(),
        recovery_code: code,
        new_password: password,
      });
      // Every older session is now signed out. Show the new code before continuing.
      setNewCode(res.recovery_code);
    } catch {
      // Error message is shown from reset.error
    }
  };

  const footer = (
    <Link href="/login" className="font-semibold text-emerald-600 hover:underline dark:text-emerald-400">
      Back to sign in
    </Link>
  );

  if (newCode) {
    return (
      <AuthShell title="Password changed" subtitle="Your old recovery code no longer works." footer={footer}>
        <RecoveryCodePanel
          code={newCode}
          heading="Save your new recovery code"
          onContinue={() => router.replace("/")}
        />
      </AuthShell>
    );
  }

  const message = localError || reset.error?.message;

  return (
    <AuthShell
      title="Reset your password"
      subtitle="Enter the recovery code you saved when you signed up. This signs out every session."
      footer={footer}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <AuthField
          id="email"
          label="Email"
          icon={Mail}
          type="email"
          autoComplete="email"
          placeholder="you@example.com"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <AuthField
          id="code"
          label="Recovery code"
          icon={KeyRound}
          autoComplete="off"
          spellCheck={false}
          placeholder="XXXX-XXXX-XXXX-XXXX"
          required
          value={code}
          onChange={(e) => setCode(e.target.value)}
        />
        <AuthField
          id="password"
          label="New password (8+ characters)"
          icon={Lock}
          type="password"
          revealable
          autoComplete="new-password"
          minLength={8}
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <AuthField
          id="confirm"
          label="Confirm new password"
          icon={Lock}
          type="password"
          revealable
          autoComplete="new-password"
          minLength={8}
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />

        {message && <AuthAlert message={message} />}

        <Button
          type="submit"
          disabled={reset.isPending}
          className="h-11 w-full rounded-xl bg-gradient-to-r from-emerald-500 to-indigo-600 text-white shadow-lg shadow-indigo-500/20 hover:opacity-90"
        >
          {reset.isPending ? "Resetting..." : "Set new password"}
          {!reset.isPending && <ArrowRight className="ml-2 h-4 w-4" />}
        </Button>
      </form>
    </AuthShell>
  );
}
