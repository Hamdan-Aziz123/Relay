import type { NextConfig } from "next";

/**
 * The browser only ever talks to the Next.js app (localhost:3000).
 * Requests to /api/... are forwarded ("rewritten") to the FastAPI backend.
 *
 * Why: the browser sees one origin, so the login cookie added in Phase 2 is a
 * normal first-party cookie, and we avoid CORS problems entirely.
 *
 * BACKEND_URL is read when the dev server or build starts (default below).
 */
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backendUrl}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
