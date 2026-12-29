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

const isProduction = process.env.NODE_ENV === "production";

/**
 * Security headers for every page (Phase 11 security review).
 * - The public inquiry form (/f/...) may be shown inside other websites (iframe);
 *   every other page may not be framed at all (clickjacking protection).
 * - The Content-Security-Policy is only sent by the production build: the dev
 *   server needs eval() for fast refresh. Next.js adds small inline scripts, so
 *   'unsafe-inline' stays until pages use nonces.
 */
function csp(frameAncestors: string): string {
  return [
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "font-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    `frame-ancestors ${frameAncestors}`,
  ].join("; ");
}

const common = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  experimental: {
    // How long the /api proxy waits for FastAPI. The default (30 s) is shorter
    // than a slow local AI call ("Test connection" on an older Mac can take
    // 30–90 s while Ollama loads the model), which then showed up as
    // "The Relay API is not responding". The API has its own AI timeouts.
    proxyTimeout: 120_000,
  },
  async headers() {
    return [
      {
        source: "/((?!f/).*)",
        headers: [
          ...common,
          { key: "X-Frame-Options", value: "DENY" },
          ...(isProduction ? [{ key: "Content-Security-Policy", value: csp("'none'") }] : []),
        ],
      },
      {
        source: "/f/:path*",
        headers: [...common, ...(isProduction ? [{ key: "Content-Security-Policy", value: csp("*") }] : [])],
      },
    ];
  },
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
