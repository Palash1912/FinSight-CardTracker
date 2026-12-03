"use client";

import React, { useState } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatementPasswords } from "@/components/statements/statement-passwords";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  useDeleteEmailConnection,
  useEmailConnections,
  useEmailImports,
  useGmailAuthUrl,
  useSandboxConnect,
  useSyncGmail,
} from "@/hooks/use-email";
import type { GmailSyncResponse } from "@/lib/types";
import {
  Mail,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  Trash2,
  Sparkles,
  ShieldCheck,
  Lock,
  Copy,
  Check,
  KeyRound,
  ExternalLink,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { cn } from "@/lib/utils";

export function GmailSyncCard() {
  const [syncResult, setSyncResult] = useState<GmailSyncResponse | null>(null);
  const [syncError, setSyncError] = useState<string | null>(null);
  const [showImports, setShowImports] = useState(false);
  const [isConnectModalOpen, setIsConnectModalOpen] = useState(false);
  const [sandboxEmail, setSandboxEmail] = useState("");
  const [copiedRedirect, setCopiedRedirect] = useState(false);
  const [showGcpSteps, setShowGcpSteps] = useState(false);
  const [syncRange, setSyncRange] = useState<"90" | "ytd">("90");

  const { data: connections = [], refetch } = useEmailConnections();
  const { data: imports = [] } = useEmailImports(20);
  const { refetch: fetchAuthUrl, isFetching: isCheckingAuth } = useGmailAuthUrl();
  const syncMutation = useSyncGmail();
  const sandboxConnectMutation = useSandboxConnect();
  const deleteMutation = useDeleteEmailConnection();

  const activeConnection = connections.length > 0 ? connections[0] : null;

  const handleConnectClick = async () => {
    try {
      const res = await fetchAuthUrl();
      if (res.data?.configured && res.data?.auth_url) {
        // Real Google Cloud OAuth client is configured -> redirect to Google
        window.location.href = res.data.auth_url;
      } else {
        // Not configured in .env -> open connection modal with Sandbox & Setup options
        setIsConnectModalOpen(true);
      }
    } catch {
      setIsConnectModalOpen(true);
    }
  };

  const handleSandboxConnect = async () => {
    try {
      await sandboxConnectMutation.mutateAsync({
        email_address: sandboxEmail.trim(),
      });
      setIsConnectModalOpen(false);
      refetch();
    } catch (err) {
      console.error("Sandbox connect failed", err);
    }
  };

  const handleCopyRedirectUri = () => {
    navigator.clipboard.writeText("http://localhost:3000/settings/gmail/callback");
    setCopiedRedirect(true);
    setTimeout(() => setCopiedRedirect(false), 2000);
  };

  // Days from Jan 1 of the current year (inclusive), capped at the API limit of 365
  const daysSinceJan1 = () => {
    const now = new Date();
    const startOfYear = new Date(now.getFullYear(), 0, 1).getTime();
    return Math.min(365, Math.floor((now.getTime() - startOfYear) / 86400000) + 1);
  };

  const handleSync = async () => {
    setSyncError(null);
    try {
      const res = await syncMutation.mutateAsync({
        connection_id: activeConnection?.id || null,
        days_back: syncRange === "ytd" ? daysSinceJan1() : 90,
      });
      setSyncResult(res);
      setTimeout(() => setSyncResult(null), 15000);
      refetch();
    } catch (err) {
      setSyncError(err instanceof Error ? err.message : "Gmail sync failed.");
    }
  };

  const handleDisconnect = async (id: string) => {
    if (confirm("Disconnect this email account? FinSight AI will stop scanning it for statements.")) {
      try {
        await deleteMutation.mutateAsync(id);
      } catch (err) {
        console.error("Failed to disconnect", err);
      }
    }
  };

  return (
    <>
      <Card className="border-border/80 bg-gradient-to-br from-card to-card/60 overflow-hidden">
        <CardHeader className="pb-3">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-rose-500/10 text-rose-500">
                <Mail className="h-5 w-5" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <CardTitle className="text-base font-semibold">
                    Automated Gmail Statement Ingestion
                  </CardTitle>
                  <Badge variant="outline" className="text-[10px] text-muted-foreground">
                    Read-Only
                  </Badge>
                </div>
                <CardDescription className="text-xs">
                  Auto-discover and ingest password-protected e-statements directly from bank emails.
                </CardDescription>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {activeConnection ? (
                <>
                  <select
                    aria-label="Sync range"
                    value={syncRange}
                    onChange={(e) => setSyncRange(e.target.value as "90" | "ytd")}
                    disabled={syncMutation.isPending}
                    className="h-8 rounded-md border border-input bg-background px-2 text-xs font-semibold"
                  >
                    <option value="90">Last 90 days</option>
                    <option value="ytd">This year</option>
                  </select>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleSync}
                    disabled={syncMutation.isPending || activeConnection.sync_status === "syncing"}
                    className="text-xs gap-1.5 h-8 font-semibold"
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${
                        syncMutation.isPending || activeConnection.sync_status === "syncing"
                          ? "animate-spin"
                          : ""
                      }`}
                    />
                    {syncMutation.isPending ? "Scanning Mailbox..." : "Sync Statements"}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleSync}
                    disabled={syncMutation.isPending}
                    className="text-xs gap-1.5 h-8 font-semibold border-dashed"
                    title="Simulate discovering e-statement in sandbox"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-amber-500" />
                    Simulate
                  </Button>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-8 w-8 text-muted-foreground hover:text-destructive"
                    onClick={() => handleDisconnect(activeConnection.id)}
                    title="Disconnect account"
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </>
              ) : (
                <div className="flex gap-2">
                  <Button
                    variant="default"
                    size="sm"
                    onClick={handleConnectClick}
                    disabled={isCheckingAuth}
                    className="text-xs gap-1.5 h-8 font-semibold"
                  >
                    {isCheckingAuth ? (
                      <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Mail className="h-3.5 w-3.5" />
                    )}
                    Connect Gmail
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={handleSync}
                    disabled={syncMutation.isPending}
                    className="text-xs gap-1.5 h-8 font-semibold border-dashed"
                    title="Test discovery workflow in sandbox environment"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-amber-500" />
                    Simulate Discovery
                  </Button>
                </div>
              )}
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-3 pt-0">
          {activeConnection && (
            <div className="flex flex-wrap items-center justify-between text-xs text-muted-foreground p-3 rounded-lg bg-muted/40 border">
              <div className="flex items-center gap-2 font-medium text-foreground">
                <ShieldCheck className="h-4 w-4 text-emerald-500" />
                <span>Connected: {activeConnection.email_address}</span>
              </div>
              <div className="flex items-center gap-3">
                <span>
                  Last scanned:{" "}
                  {activeConnection.last_synced_at
                    ? new Date(activeConnection.last_synced_at).toLocaleString("en-IN", {
                        month: "short",
                        day: "numeric",
                        hour: "2-digit",
                        minute: "2-digit",
                      })
                    : "Never"}
                </span>
                <button
                  type="button"
                  onClick={() => setShowImports(!showImports)}
                  className="text-primary hover:underline font-semibold"
                >
                  {showImports ? "Hide History" : `Discovery Log (${imports.length})`}
                </button>
              </div>
            </div>
          )}

          {/* Sync Error Banner */}
          {(syncError || syncResult?.errors.length || activeConnection?.error_message) && (
            <div className="p-3 bg-destructive/10 border border-destructive/30 rounded-lg text-xs text-destructive flex items-start gap-2">
              <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <p className="font-semibold">Gmail sync problem</p>
                {syncError && <p>{syncError}</p>}
                {syncResult?.errors.map((e) => <p key={e}>{e}</p>)}
                {!syncError && !syncResult?.errors.length && activeConnection?.error_message && (
                  <p>{activeConnection.error_message}</p>
                )}
              </div>
            </div>
          )}

          {/* Sync Result Banner */}
          {syncResult && (
            <div className="p-3 bg-emerald-500/10 border border-emerald-500/30 rounded-lg text-xs text-emerald-600 dark:text-emerald-400 flex items-start gap-2 animate-in fade-in-50">
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
              <div className="space-y-0.5">
                <p className="font-semibold">Gmail Sync Completed</p>
                <p>
                  Found {syncResult.messages_found} email(s), downloaded{" "}
                  {syncResult.attachments_downloaded} attachment(s), created{" "}
                  <span className="font-bold">{syncResult.statements_created}</span> new statement(s),{" "}
                  recorded <span className="font-bold">{syncResult.payments_recorded ?? 0}</span>{" "}
                  payment(s) and <span className="font-bold">{syncResult.credits_recorded ?? 0}</span>{" "}
                  credit(s), {syncResult.duplicates_skipped} duplicates skipped.
                </p>
              </div>
            </div>
          )}

          {/* Statement passwords: prompt for locked PDFs, then re-sync */}
          <StatementPasswords onSaved={handleSync} />

          {/* Discovery History Drawer */}
          {showImports && (
            <div className="border rounded-lg p-3 bg-background/50 space-y-2 mt-2">
              <div className="flex items-center justify-between text-xs font-semibold text-muted-foreground">
                <span>Recent Statements, Payments &amp; Credits</span>
                <span>Status</span>
              </div>
              {imports.length === 0 ? (
                <p className="text-xs text-muted-foreground text-center py-4">
                  No statement emails discovered yet. Click &quot;Sync Statements&quot; to scan.
                </p>
              ) : (
                <div className="divide-y max-h-48 overflow-y-auto">
                  {imports.map((imp) => (
                    <div key={imp.id} className="py-2 flex items-center justify-between text-xs">
                      <div className="space-y-0.5 max-w-md">
                        <div className="font-medium text-foreground truncate">{imp.subject}</div>
                        <div className="text-[11px] text-muted-foreground truncate">
                          {imp.sender} • {imp.attachment_name}
                        </div>
                        {imp.error_message && imp.status !== "skipped_duplicate" && (
                          <div className="text-[11px] text-muted-foreground truncate">
                            {imp.error_message}
                          </div>
                        )}
                      </div>
                      <Badge
                        variant={
                          imp.status === "ingested" ||
                          imp.status === "payment_recorded" ||
                          imp.status === "credit_recorded"
                            ? "default"
                            : imp.status === "skipped_duplicate" ||
                              imp.status === "covered_by_statement" ||
                              imp.status === "ignored"
                            ? "secondary"
                            : imp.status === "password_required"
                            ? "outline"
                            : "destructive"
                        }
                        className={cn(
                          "text-[10px] uppercase font-bold",
                          imp.status === "password_required" &&
                            "border-amber-500/50 text-amber-600 bg-amber-500/10 dark:text-amber-400"
                        )}
                      >
                        {imp.status === "password_required" && (
                          <Lock className="h-2.5 w-2.5 mr-1" />
                        )}
                        {imp.status.replace(/_/g, " ")}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Connect Gmail Modal */}
      <Dialog open={isConnectModalOpen} onOpenChange={setIsConnectModalOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <div className="flex items-center gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-rose-500/10 text-rose-500">
                <Mail className="h-5 w-5" />
              </div>
              <div>
                <DialogTitle className="text-lg font-bold">Connect Gmail Account</DialogTitle>
                <DialogDescription className="text-xs">
                  Automate credit card statement ingestion from your bank emails.
                </DialogDescription>
              </div>
            </div>
          </DialogHeader>

          <div className="space-y-4 pt-1">
            {/* Quick Sandbox Connect */}
            <div className="rounded-xl border border-primary/20 bg-primary/5 p-4 space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <h4 className="text-sm font-semibold text-foreground flex items-center gap-1.5">
                    <Sparkles className="h-4 w-4 text-amber-500" />
                    Instant Sandbox Connection
                  </h4>
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Connect instantly in local sandbox mode without needing Google Cloud credentials.
                  </p>
                </div>
                <Badge variant="secondary" className="text-[10px]">
                  Recommended for Testing
                </Badge>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="sandbox-email" className="text-xs font-medium">
                  Email Address
                </Label>
                <Input
                  id="sandbox-email"
                  value={sandboxEmail}
                  onChange={(e) => setSandboxEmail(e.target.value)}
                  placeholder="name@gmail.com"
                  className="h-9 text-xs"
                />
              </div>

              <Button
                size="sm"
                className="w-full text-xs font-semibold gap-1.5"
                onClick={handleSandboxConnect}
                disabled={sandboxConnectMutation.isPending || !sandboxEmail.trim()}
              >
                {sandboxConnectMutation.isPending ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-3.5 w-3.5" />
                )}
                Connect {sandboxEmail.trim() || "Account"} in Sandbox
              </Button>
            </div>

            {/* Production Setup Accordion */}
            <div className="rounded-xl border p-4 space-y-3 bg-muted/20">
              <button
                type="button"
                onClick={() => setShowGcpSteps(!showGcpSteps)}
                className="flex items-center justify-between w-full text-left"
              >
                <div className="flex items-center gap-2">
                  <KeyRound className="h-4 w-4 text-muted-foreground" />
                  <span className="text-xs font-semibold text-foreground">
                    Connect with Live Google Cloud OAuth
                  </span>
                </div>
                {showGcpSteps ? (
                  <ChevronUp className="h-4 w-4 text-muted-foreground" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-muted-foreground" />
                )}
              </button>

              {showGcpSteps && (
                <div className="space-y-2.5 text-xs text-muted-foreground pt-1 border-t">
                  <p>To use real Google Sign-In, configure your Google OAuth credentials in <code className="text-foreground font-mono">.env</code>:</p>
                  <ol className="list-decimal list-inside space-y-1.5 pl-1">
                    <li>
                      Go to{" "}
                      <a
                        href="https://console.cloud.google.com/apis/credentials"
                        target="_blank"
                        rel="noreferrer"
                        className="text-primary underline inline-flex items-center gap-0.5"
                      >
                        Google Cloud Console
                        <ExternalLink className="h-3 w-3" />
                      </a>{" "}
                      and enable the <strong>Gmail API</strong>.
                    </li>
                    <li>
                      Create an <strong>OAuth 2.0 Client ID</strong> (Web Application).
                    </li>
                    <li>
                      Add this Authorized Redirect URI:
                      <div className="flex items-center gap-1.5 mt-1 bg-muted p-1.5 rounded font-mono text-[11px] text-foreground border">
                        <span className="truncate flex-1">http://localhost:3000/settings/gmail/callback</span>
                        <Button
                          variant="ghost"
                          size="icon"
                          className="h-6 w-6 shrink-0"
                          onClick={handleCopyRedirectUri}
                          title="Copy Redirect URI"
                        >
                          {copiedRedirect ? (
                            <Check className="h-3 w-3 text-emerald-500" />
                          ) : (
                            <Copy className="h-3 w-3" />
                          )}
                        </Button>
                      </div>
                    </li>
                    <li>
                      Add to your <code className="text-foreground font-mono">.env</code> file:
                      <pre className="bg-muted p-2 rounded font-mono text-[10px] mt-1 text-foreground overflow-x-auto">
{`GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=GOCSPX-your-secret`}
                      </pre>
                    </li>
                    <li>
                      Restart the backend: <code className="font-mono text-foreground">docker compose restart backend</code>
                    </li>
                  </ol>
                </div>
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
