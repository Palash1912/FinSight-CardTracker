"use client";

import { useEffect, useState, useRef, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { CheckCircle2, AlertCircle, Loader2, ArrowLeft } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { useGmailCallback } from "@/hooks/use-email";

function GmailCallbackContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const callbackMutation = useGmailCallback();

  const [status, setStatus] = useState<"processing" | "success" | "error">("processing");
  const [errorMessage, setErrorMessage] = useState<string>("");
  const executedRef = useRef(false);

  useEffect(() => {
    if (executedRef.current) return;
    executedRef.current = true;

    const code = searchParams.get("code");
    const state = searchParams.get("state") || undefined;
    const error = searchParams.get("error");

    if (error) {
      setStatus("error");
      setErrorMessage(
        error === "access_denied"
          ? "Authorization was cancelled or denied in Google."
          : `Google OAuth error: ${error}`
      );
      return;
    }

    if (!code) {
      setStatus("error");
      setErrorMessage("No authorization code was returned from Google.");
      return;
    }

    callbackMutation.mutate(
      { code, state },
      {
        onSuccess: () => {
          setStatus("success");
          setTimeout(() => {
            router.push("/statements");
          }, 1800);
        },
        onError: (err) => {
          setStatus("error");
          setErrorMessage(err.message || "Failed to exchange authorization token.");
        },
      }
    );
  }, [searchParams, callbackMutation, router]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md border-border/80 shadow-lg text-center">
        <CardHeader className="pb-4">
          {status === "processing" && (
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10 text-primary">
              <Loader2 className="h-7 w-7 animate-spin" />
            </div>
          )}
          {status === "success" && (
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500/10 text-emerald-500">
              <CheckCircle2 className="h-8 w-8" />
            </div>
          )}
          {status === "error" && (
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-destructive/10 text-destructive">
              <AlertCircle className="h-8 w-8" />
            </div>
          )}

          <CardTitle className="text-xl font-bold mt-3">
            {status === "processing" && "Connecting Your Gmail..."}
            {status === "success" && "Gmail Connected!"}
            {status === "error" && "Connection Failed"}
          </CardTitle>

          <CardDescription className="text-xs">
            {status === "processing" && "Exchanging tokens and configuring automated statement ingestion."}
            {status === "success" && "Your mailbox is now connected. Redirecting to Statements..."}
            {status === "error" && errorMessage}
          </CardDescription>
        </CardHeader>

        <CardContent className="pt-2">
          {status === "success" && (
            <Button asChild className="w-full">
              <Link href="/statements">Go to Statements</Link>
            </Button>
          )}

          {status === "error" && (
            <div className="space-y-3">
              <Button asChild variant="outline" className="w-full gap-2">
                <Link href="/statements">
                  <ArrowLeft className="h-4 w-4" />
                  Back to Statements
                </Link>
              </Button>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export default function GmailCallbackPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-background p-4">
          <Loader2 className="h-8 w-8 animate-spin text-muted-foreground" />
        </div>
      }
    >
      <GmailCallbackContent />
    </Suspense>
  );
}
