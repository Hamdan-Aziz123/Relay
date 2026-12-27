"use client";

import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

import { Toaster } from "@/components/ui/toaster";
import { TooltipProvider } from "@/components/ui/overlays";
import { ThemeProvider } from "@/lib/theme";
import { isUnauthenticated } from "@/services/api";

const PUBLIC_PATHS = ["/login", "/signup", "/forgot-password", "/reset-password", "/invite/", "/f/"];

/** Any request that answers 401 (session ended) sends the user to Login once. */
function handleSignedOut(error: unknown) {
  if (!isUnauthenticated(error) || typeof window === "undefined") return;
  const { pathname, search } = window.location;
  if (PUBLIC_PATHS.some((prefix) => pathname.startsWith(prefix))) return;
  window.location.assign(`/login?reason=expired&next=${encodeURIComponent(pathname + search)}`);
}

/** App-wide providers: light / dark theme, server-data cache, tooltips, toasts. */
export function Providers({ children }: { children: React.ReactNode }) {
  // One QueryClient per browser tab (created once, not on every render).
  const [queryClient] = useState(
    () =>
      new QueryClient({
        queryCache: new QueryCache({ onError: handleSignedOut }),
        mutationCache: new MutationCache({ onError: handleSignedOut }),
        defaultOptions: {
          queries: {
            staleTime: 10_000,
            refetchOnWindowFocus: true,
            // Don't retry "not signed in" or "not allowed": the answer won't change.
            retry: (count, error) =>
              !(error instanceof Error && "status" in error && [401, 403, 404].includes(error.status as number)) &&
              count < 2,
          },
        },
      }),
  );

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <TooltipProvider delayDuration={300}>
          {children}
          <Toaster />
        </TooltipProvider>
      </QueryClientProvider>
    </ThemeProvider>
  );
}
