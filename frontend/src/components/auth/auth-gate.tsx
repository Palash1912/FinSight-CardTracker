"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { getToken } from "@/lib/auth";

const PUBLIC_PATHS = ["/login", "/signup", "/reset-password"];

/**
 * Keeps signed-out visitors on /login and /signup, and sends signed-in users away from them.
 * Renders nothing until the check runs, so protected pages never flash for signed-out users.
 */
export function AuthGate({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [ready, setReady] = useState(false);
  const isPublic = PUBLIC_PATHS.includes(pathname);

  useEffect(() => {
    const signedIn = Boolean(getToken());
    if (!signedIn && !isPublic) {
      router.replace("/login");
      return;
    }
    if (signedIn && isPublic) {
      router.replace("/");
      return;
    }
    setReady(true);
  }, [pathname, isPublic, router]);

  if (!ready) return null;
  return <>{children}</>;
}
