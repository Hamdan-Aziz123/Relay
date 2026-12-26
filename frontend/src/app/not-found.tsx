import Link from "next/link";

import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-3 p-6 text-center">
      <p className="text-label font-semibold uppercase tracking-[0.06em] text-ink-muted">404</p>
      <h1 className="text-page-title font-semibold">Page not found</h1>
      <p className="max-w-sm text-ink-secondary">The page you asked for doesn&apos;t exist or has moved.</p>
      <Button asChild className="mt-2">
        <Link href="/">Go to Relay</Link>
      </Button>
    </main>
  );
}
