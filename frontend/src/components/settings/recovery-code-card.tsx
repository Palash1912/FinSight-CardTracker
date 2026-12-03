"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRegenerateRecoveryCode } from "@/hooks/use-auth";
import { Copy, KeyRound } from "lucide-react";

/** Settings section to replace the recovery code used by "forgot password". */
export function RecoveryCodeCard() {
  const regenerate = useRegenerateRecoveryCode();
  const [password, setPassword] = useState("");
  const [newCode, setNewCode] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const handleRegenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await regenerate.mutateAsync({ password });
      setNewCode(res.recovery_code);
      setPassword("");
      setCopied(false);
    } catch {
      // Error message is shown from regenerate.error
    }
  };

  return (
    <Card>
      <CardHeader>
        <div className="flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-muted-foreground" />
          <CardTitle className="text-base font-semibold">Recovery code</CardTitle>
        </div>
        <CardDescription className="text-xs">
          Used to reset your password if you forget it. Generating a new code makes the old one stop
          working.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {newCode ? (
          <div className="space-y-3">
            <p className="text-xs text-muted-foreground">
              Save this code now. It is shown once and cannot be retrieved later.
            </p>
            <code className="block rounded-md border bg-background p-3 text-center font-mono text-base tracking-wider">
              {newCode}
            </code>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={async () => {
                  await navigator.clipboard.writeText(newCode);
                  setCopied(true);
                }}
              >
                <Copy className="mr-2 h-4 w-4" />
                {copied ? "Copied" : "Copy code"}
              </Button>
              <Button variant="ghost" size="sm" onClick={() => setNewCode(null)}>
                Done
              </Button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleRegenerate} className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="current-password">Current password</Label>
              <Input
                id="current-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {regenerate.error && (
              <p role="alert" className="text-xs text-destructive">
                {regenerate.error.message}
              </p>
            )}
            <Button type="submit" size="sm" disabled={regenerate.isPending || !password}>
              {regenerate.isPending ? "Generating..." : "Generate new recovery code"}
            </Button>
          </form>
        )}
      </CardContent>
    </Card>
  );
}
