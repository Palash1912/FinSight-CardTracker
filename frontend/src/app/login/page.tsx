"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, Lock, Mail } from "lucide-react";
import { Button } from "@/components/ui/button";
import { AuthShell } from "@/components/auth/auth-shell";
import { AuthField } from "@/components/auth/auth-field";
import { AuthAlert } from "@/components/auth/auth-alert";
import { useLogin } from "@/hooks/use-auth";

export default function LoginPage() {
  const router = useRouter();
  const login = useLogin();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await login.mutateAsync({ email: email.trim(), password });
      router.replace("/");
    } catch {
      // Error message is shown from login.error
    }
  };

  return (
    <AuthShell
      title="Welcome back"
      subtitle="Sign in to see your cards, statements and rewards."
      footer={
        <>
          New here?{" "}
          <Link href="/signup" className="font-semibold text-emerald-600 hover:underline dark:text-emerald-400">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={handleSubmit} className="space-y-5">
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
        <div className="space-y-2">
          <AuthField
            id="password"
            label="Password"
            icon={Lock}
            type="password"
            revealable
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
          <div className="flex justify-end">
            <Link href="/reset-password" className="text-xs font-medium text-muted-foreground hover:text-foreground hover:underline">
              Forgot password?
            </Link>
          </div>
        </div>

        {login.error && <AuthAlert message={login.error.message} />}

        <Button
          type="submit"
          disabled={login.isPending}
          className="h-11 w-full rounded-xl bg-gradient-to-r from-emerald-500 to-indigo-600 text-white shadow-lg shadow-indigo-500/20 hover:opacity-90"
        >
          {login.isPending ? "Signing in..." : "Sign in"}
          {!login.isPending && <ArrowRight className="ml-2 h-4 w-4" />}
        </Button>
      </form>
    </AuthShell>
  );
}
