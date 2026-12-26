import { NextResponse, type NextRequest } from "next/server";

/**
 * Next.js "proxy" (called middleware before Next.js 16): runs before a page
 * loads. If there is no sign-in cookie at all, go straight to Login instead of
 * flashing an empty app.
 *
 * This is only a convenience. The cookie could be expired, so the real check
 * happens in the API on every request (401 → the app sends you to Login).
 */
const PUBLIC_PREFIXES = ["/login", "/signup", "/forgot-password", "/reset-password", "/invite/", "/f/"];

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const isPublic = PUBLIC_PREFIXES.some((prefix) => pathname === prefix || pathname.startsWith(prefix));
  if (isPublic || request.cookies.has("relay_session")) return NextResponse.next();

  const url = request.nextUrl.clone();
  url.pathname = "/login";
  url.search = pathname === "/" ? "" : `?next=${encodeURIComponent(pathname + search)}`;
  return NextResponse.redirect(url);
}

export const config = {
  // Skip API calls, Next.js internals and static files.
  matcher: ["/((?!api/|_next/|icon.svg|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|webp|ico|txt)$).*)"],
};
