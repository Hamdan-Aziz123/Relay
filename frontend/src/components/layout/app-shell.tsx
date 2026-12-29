"use client";

import { useEffect, useState } from "react";

import { AppBanners } from "./app-banners";
import { AppHeader } from "./app-header";
import { Breadcrumbs } from "./breadcrumbs";
import { MobileNav } from "./mobile-nav";
import { Sidebar } from "./sidebar";

const STORAGE_KEY = "relay.sidebar.collapsed";

/** Sidebar + header + scrollable content area, used by every signed-in page. */
export function AppShell({ children }: { children: React.ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);

  // Remember the sidebar choice in this browser (a convenience only, never data).
  useEffect(() => {
    try {
      setCollapsed(window.localStorage.getItem(STORAGE_KEY) === "1");
    } catch {
      /* storage unavailable (private mode): keep the default */
    }
  }, []);

  function toggle() {
    setCollapsed((previous) => {
      const next = !previous;
      try {
        window.localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
      } catch {
        /* ignore */
      }
      return next;
    });
  }

  return (
    <div className="flex min-h-screen bg-canvas">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-control focus:bg-surface focus:px-3 focus:py-2 focus:shadow-overlay"
      >
        Skip to content
      </a>
      <Sidebar collapsed={collapsed} onToggle={toggle} />
      <MobileNav open={menuOpen} onOpenChange={setMenuOpen} />
      <div className="flex min-w-0 flex-1 flex-col">
        <AppHeader onOpenMenu={() => setMenuOpen(true)} />
        <AppBanners />
        <main id="main" className="flex-1 px-4 py-5 sm:px-6 sm:py-6 lg:px-8">
          {/* Small screens: the breadcrumb sits here, the header only has the ☰ button and icons. */}
          <Breadcrumbs className="mb-4 flex md:hidden" />
          {children}
        </main>
      </div>
    </div>
  );
}
