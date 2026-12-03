"use client";

import React, { useState, useRef, useEffect, useMemo } from "react";
import { useRouter } from "next/navigation";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { useCards } from "@/hooks/use-cards";
import { useUploadStatement } from "@/hooks/use-statements";
import { useSaveStatementPassword } from "@/hooks/use-statement-passwords";
import { CardFormDialog } from "@/components/cards/card-form-dialog";
import {
  FileUp,
  FileText,
  CheckCircle2,
  AlertCircle,
  Loader2,
  Lock,
  Eye,
  EyeOff,
  HelpCircle,
  ShieldCheck,
  CreditCard as CreditCardIcon,
  Plus,
} from "lucide-react";
import { cn } from "@/lib/utils";

interface UploadDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  preselectedCardId?: string;
}

/** Issuer key the backend stores statement passwords under. Null for banks we don't save for. */
function issuerKeyForCard(cardIssuer?: string): string | null {
  const issuer = (cardIssuer || "").toLowerCase();
  if (issuer.includes("icici")) return "icici";
  if (issuer.includes("hsbc")) return "hsbc";
  if (issuer.includes("axis")) return "axis";
  if (issuer.includes("hdfc")) return "hdfc";
  if (issuer.includes("scapia") || issuer.includes("federal")) return "scapia";
  return null;
}

function getPasswordHint(cardIssuer?: string): string {
  if (!cardIssuer) {
    return "Most Indian bank statements are password-protected using the first 4 letters of your name + date & month of birth (DDMM) or your PAN / card digits.";
  }
  const issuerLower = cardIssuer.toLowerCase();
  if (issuerLower.includes("hdfc")) {
    return "HDFC format: First 4 letters of name in lowercase + DDMM of birth date (e.g. abcd0101) or PAN (10 uppercase characters).";
  }
  if (issuerLower.includes("icici")) {
    return "ICICI format: First 4 letters of name in lowercase + DDMM of birth date (e.g. abcd0101 or wxyz1212).";
  }
  if (issuerLower.includes("sbi")) {
    return "SBI Card format: Date of birth (DDMMYYYY) or DDMM + last 4 digits of card.";
  }
  if (issuerLower.includes("axis")) {
    return "Axis Bank format: First 4 letters of name in UPPERCASE + last 4 digits of card (e.g. ABCD1234).";
  }
  if (issuerLower.includes("hsbc")) {
    return "HSBC format: First 4 letters of name in lowercase + DDMM of birth date.";
  }
  if (issuerLower.includes("kotak")) {
    return "Kotak format: First 4 letters of name in lowercase + DDMM of birth date.";
  }
  if (issuerLower.includes("amex") || issuerLower.includes("american")) {
    return "Amex format: First 5 letters of name in uppercase or DOB.";
  }
  return "Common formats: first 4 letters of name + birth date (DDMM), PAN, or last 4 digits of card.";
}

export function UploadStatementDialog({
  open,
  onOpenChange,
  preselectedCardId,
}: UploadDialogProps) {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const passwordInputRef = useRef<HTMLInputElement>(null);
  const { data: cards } = useCards();
  const uploadMutation = useUploadStatement();
  const savePasswordMutation = useSaveStatementPassword();

  const [selectedCardId, setSelectedCardId] = useState<string>(preselectedCardId || "");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [pdfPassword, setPdfPassword] = useState<string>("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberPassword, setRememberPassword] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [passwordError, setPasswordError] = useState(false);
  const [cardDialogOpen, setCardDialogOpen] = useState(false);

  const activeCards = useMemo(
    () => cards?.filter((c) => c.status === "active") || [],
    [cards]
  );

  const selectedCard = useMemo(
    () => activeCards.find((c) => c.id === selectedCardId),
    [activeCards, selectedCardId]
  );

  // Each upload starts empty. Saved passwords are applied by the server, not the browser.
  useEffect(() => {
    setPdfPassword("");
    setRememberPassword(false);
  }, [selectedCardId, open]);

  const handleFileChange = (file: File | null) => {
    setErrorMessage(null);
    setPasswordError(false);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErrorMessage("Only PDF statement documents are supported.");
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      setErrorMessage("File size exceeds the 50 MB limit.");
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileChange(e.dataTransfer.files[0]);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setErrorMessage("Please select a PDF statement file.");
      return;
    }

    try {
      setErrorMessage(null);
      setPasswordError(false);

      const result = await uploadMutation.mutateAsync({
        file: selectedFile,
        cardId: selectedCardId || undefined,
        pdfPassword: pdfPassword || undefined,
      });

      // Store the password encrypted in the database for this bank, if asked to.
      // The statement is already imported, so a failed save only means it is not remembered.
      const issuerKey = issuerKeyForCard(selectedCard?.issuer);
      if (rememberPassword && pdfPassword && issuerKey) {
        await savePasswordMutation.mutateAsync({ issuer: issuerKey, password: pdfPassword })
          .catch(() => undefined);
      }

      onOpenChange(false);
      // Navigate to review screen
      router.push(`/statements/${result.id}/review`);
    } catch (err: unknown) {
      const message =
        err instanceof Error ? err.message : "Failed to upload statement. Please try again.";
      setErrorMessage(message);

      // If the error relates to password, highlight and focus password input
      const isPasswordIssue =
        message.toLowerCase().includes("password") ||
        message.toLowerCase().includes("encrypted");
      if (isPasswordIssue) {
        setPasswordError(true);
        setTimeout(() => {
          passwordInputRef.current?.focus();
          passwordInputRef.current?.select();
        }, 100);
      }
    }
  };

  const passwordHint = getPasswordHint(selectedCard?.issuer);
  const isCardError = errorMessage?.toLowerCase().includes("card");

  return (
    <>
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FileText className="h-5 w-5 text-primary" />
              Upload Bank Statement
            </DialogTitle>
            <DialogDescription>
              Upload your credit card PDF statement. Since bank statements are typically
              password-protected, provide your statement password below to unlock and parse it.
            </DialogDescription>
          </DialogHeader>

          {errorMessage && (
            <div className="flex items-start justify-between gap-2.5 rounded-lg border border-destructive/20 bg-destructive/10 p-3.5 text-xs font-medium text-destructive">
              <div className="flex items-start gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <span>{errorMessage}</span>
                  {passwordError && (
                    <p className="text-[11px] text-destructive/90 font-normal">
                      Tip: Check the format hint below and re-enter your statement password.
                    </p>
                  )}
                </div>
              </div>
              {isCardError && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setCardDialogOpen(true)}
                  className="h-7 text-xs gap-1 border-destructive/30 hover:bg-destructive/15 shrink-0"
                >
                  <Plus className="h-3 w-3" />
                  Add Card
                </Button>
              )}
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Card selection */}
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="card-select" className="flex items-center gap-1.5">
                  <CreditCardIcon className="h-3.5 w-3.5 text-muted-foreground" />
                  Associated Credit Card
                </Label>
                <button
                  type="button"
                  onClick={() => setCardDialogOpen(true)}
                  className="text-xs text-primary hover:underline font-medium flex items-center gap-1"
                >
                  <Plus className="h-3 w-3" />
                  Add Card Manually
                </button>
              </div>

              <select
                id="card-select"
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                value={selectedCardId}
                onChange={(e) => setSelectedCardId(e.target.value)}
              >
                <option value="">
                  {activeCards.length === 0
                    ? "Auto-create card from statement (Recommended)"
                    : "Auto-detect from statement (by last 4 digits)"}
                </option>
                {activeCards.map((card) => (
                  <option key={card.id} value={card.id}>
                    {card.issuer} {card.card_name} (•••• {card.last_four_digits})
                  </option>
                ))}
              </select>

              {activeCards.length === 0 && (
                <p className="text-[11px] text-muted-foreground">
                  💡 No cards registered yet. FinSight AI will automatically register your card from the statement metadata.
                </p>
              )}
            </div>

            {/* PDF Password Section */}
            <div className="space-y-2 rounded-lg border bg-muted/20 p-3">
              <div className="flex items-center justify-between">
                <Label
                  htmlFor="pdf-password"
                  className={cn(
                    "flex items-center gap-1.5 text-sm font-medium",
                    passwordError && "text-destructive"
                  )}
                >
                  <Lock className="h-4 w-4" />
                  PDF Statement Password
                </Label>
                <span className="text-[11px] text-muted-foreground">Required for encrypted PDFs</span>
              </div>

              <div className="relative">
                <input
                  ref={passwordInputRef}
                  id="pdf-password"
                  type={showPassword ? "text" : "password"}
                  className={cn(
                    "flex h-10 w-full rounded-md border bg-background px-3 pr-10 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
                    passwordError
                      ? "border-destructive focus-visible:ring-destructive"
                      : "border-input"
                  )}
                  placeholder="Enter password (e.g. name + DDMM, PAN, DOB)"
                  value={pdfPassword}
                  onChange={(e) => {
                    setPdfPassword(e.target.value);
                    if (passwordError) setPasswordError(false);
                  }}
                />
                <button
                  type="button"
                  className="absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
                  onClick={() => setShowPassword(!showPassword)}
                  tabIndex={-1}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>

              {/* Password format hint */}
              <div className="flex items-start gap-2 rounded-md bg-muted/60 p-2.5 text-xs text-muted-foreground">
                <HelpCircle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-primary" />
                <span>{passwordHint}</span>
              </div>

              {/* Save password option (stored encrypted in the database) */}
              {issuerKeyForCard(selectedCard?.issuer) && (
              <div className="flex items-center gap-2 pt-1">
                <input
                  type="checkbox"
                  id="remember-password"
                  checked={rememberPassword}
                  onChange={(e) => setRememberPassword(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-muted-foreground/30 accent-primary"
                />
                <Label
                  htmlFor="remember-password"
                  className="text-xs text-muted-foreground cursor-pointer font-normal flex items-center gap-1"
                >
                  <ShieldCheck className="h-3 w-3 text-emerald-600 dark:text-emerald-400" />
                  Save this password for {selectedCard?.issuer} (encrypted, stored in the database)
                </Label>
              </div>
              )}
            </div>

            {/* Drag and Drop Zone */}
            <div
              className={cn(
                "flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 text-center transition-colors cursor-pointer",
                isDragging
                  ? "border-primary bg-primary/5"
                  : "border-muted-foreground/25 hover:border-primary/50 hover:bg-muted/30",
                selectedFile && "border-emerald-500/50 bg-emerald-500/5"
              )}
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                className="hidden"
                onChange={(e) => handleFileChange(e.target.files?.[0] || null)}
              />

              {selectedFile ? (
                <div className="space-y-2">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500/10 text-emerald-600">
                    <CheckCircle2 className="h-6 w-6" />
                  </div>
                  <div className="text-sm font-medium text-foreground">
                    {selectedFile.name}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {(selectedFile.size / (1024 * 1024)).toFixed(2)} MB • Ready to process
                  </div>
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary">
                    <FileUp className="h-6 w-6" />
                  </div>
                  <div className="text-sm font-medium text-foreground">
                    Click to browse or drop PDF statement here
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Supports ICICI, HDFC, HSBC, SBI, Axis and other Indian statement formats
                  </p>
                </div>
              )}
            </div>

            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => onOpenChange(false)}
                disabled={uploadMutation.isPending}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={!selectedFile || uploadMutation.isPending}
                className="gap-2"
              >
                {uploadMutation.isPending ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Extracting Transactions...
                  </>
                ) : (
                  <>
                    <FileText className="h-4 w-4" />
                    Unlock & Process Statement
                  </>
                )}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Direct Add Card Modal without navigating away */}
      <CardFormDialog
        open={cardDialogOpen}
        onOpenChange={setCardDialogOpen}
      />
    </>
  );
}
