"use client";

import { usePathname } from "next/navigation";
import { SessionProvider } from "next-auth/react";

export function Providers({ children }: { children: React.ReactNode }) {
  // A credentials server action sets cookies during the redirect. Read the
  // new session when leaving the sign-in page, even in the same browser tab.
  const pathname = usePathname();
  return <SessionProvider key={pathname}>{children}</SessionProvider>;
}
