import type { Metadata } from "next";
import { Inter } from "next/font/google";

import "./globals.css";
import { THEME_SCRIPT } from "@/lib/theme-script";

import { Providers } from "./providers";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });

export const metadata: Metadata = {
  title: { default: "Relay", template: "%s · Relay" },
  description: "AI Sales & Customer Engagement Platform",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // suppressHydrationWarning: the theme script below adds the "dark" class before React loads.
    <html lang="en" className={inter.variable} suppressHydrationWarning>
      <head>
        {/* Applies light / dark mode before the first paint (no white flash). */}
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
