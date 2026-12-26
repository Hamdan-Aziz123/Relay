/**
 * Only follow "next" links that stay inside Relay ("/leads?x=1"), never to
 * another site ("//evil.example" or "https://..."). Prevents open redirects.
 */
export function safeNextPath(next: string | null | undefined, fallback = "/dashboard"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.startsWith("/\\")) return fallback;
  return next;
}
