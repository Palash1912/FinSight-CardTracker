"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, KeyRound, Lock, Mail, User } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/auth/auth-shell";
import { AuthField } from "@/components/auth/auth-field";
import { AuthAlert } from "@/components/auth/auth-alert";
import { RecoveryCodePanel } from "@/components/auth/recovery-code-panel";
import { useSignup } from "@/hooks/use-auth";

export default function SignupPage() {
  const router = useRouter();
  const signup = useSignup();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const [recoveryCode, setRecoveryCode] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLocalError(null);
    if (password !== confirm) {
      setLocalError("Passwords do not match.");
      return;
    }
    try {
      const res = await signup.mutateAsync({
        email: email.trim(),
        password,
        display_name: displayName.trim() || undefined,
      });
      // Show the recovery code once before entering the app.
      setRecoveryCode(res.recovery_code);
    } catch {
      // Error message is shown from signup.error
    }
  };

  const footer = (
    <>
      Already have an account?{" "}
      <Link href="/login" className="font-semibold text-emerald-600 hover:underline dark:text-emerald-400">
        Sign in
      </Link>
    </>
  );

  if (recoveryCode) {
    return (
      <AuthShell title="You're in" subtitle="Your account is ready." footer={footer}>
        <RecoveryCodePanel
          code={recoveryCode}
          heading="Save your recovery code"
          onContinue={() => router.replace("/")}
        />
      </AuthShell>
    );
  }

  const message = localError || signup.error?.message;

  return (
    <AuthShell
      title="Create your account"
      subtitle="Your data stays in your own database. Passwords are stored only as hashes."
      footer={footer}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        <AuthField
          id="display-name"
          label="Name (optional)"
          icon={User}
          autoComplete="name"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
        />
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
          id="password"
          label="Password (8+ characters)"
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
          label="Confirm password"
          icon={KeyRound}
          type="password"
          revealable
          autoComplete="new-password"
          minLength={8}
          required
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
        />

        <AuthAlert
          tone="info"
          message="The first account you create takes over the data already in this app. Later accounts start empty."
        />

        {message && <AuthAlert message={message} />}

        <Button
          type="submit"
          disabled={signup.isPending}
          className="h-11 w-full rounded-xl bg-gradient-to-r from-emerald-500 to-indigo-600 text-white shadow-lg shadow-indigo-500/20 hover:opacity-90"
        >
          {signup.isPending ? "Creating account..." : "Create account"}
          {!signup.isPending && <ArrowRight className="ml-2 h-4 w-4" />}
        </Button>
      </form>
    </AuthShell>
  );
}
