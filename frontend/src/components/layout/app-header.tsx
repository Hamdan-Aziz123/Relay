"use client";

import { ChevronRight, Plus, UserPlus } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { Kbd } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";

import { findNavItem, findSettingsItem } from "./nav-items";
import { NotificationsBell } from "./notifications-bell";

/**
 * 64 px white header with breadcrumb (Shell board): Organization › Section › Page.
 *
 * "New" quick-create menu: New Lead (Phase 3). The bell (Phase 9) shows
 * notifications. Search (⌘K) joins later (no buttons that do nothing).
 */
export function AppHeader() {
  const pathname = usePathname();
  const { me, can } = useCurrentUser();
  const router = useRouter();
  const canCreateLead = can("leads.create");

  // Keyboard shortcut from the Shell board: press L for "New Lead"
  // (ignored while typing in a field or when a dialog is open).
  useEffect(() => {
    if (!canCreateLead) return;
    function onKey(event: KeyboardEvent) {
      if (event.key.toLowerCase() !== "l" || event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      if (target?.closest("input, textarea, select, [contenteditable='true'], [role='dialog']")) return;
      event.preventDefault();
      router.push("/leads?new=1");
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [canCreateLead, router]);
  const current = findNavItem(pathname);
  const settingsPage = findSettingsItem(pathname);

  const crumbs: { label: string; href?: string }[] = [];
  if (current) crumbs.push({ label: current.label, href: settingsPage ? current.href : undefined });
  if (settingsPage) crumbs.push({ label: settingsPage.label });

  return (
    <header className="flex h-16 shrink-0 items-center gap-4 border-b border-border bg-surface px-6">
      <nav aria-label="Breadcrumb" className="flex min-w-0 items-center gap-1.5 whitespace-nowrap text-body">
        <span className="truncate text-ink-muted">{me?.organization?.name ?? "Relay"}</span>
        {crumbs.map((crumb, index) => {
          const last = index === crumbs.length - 1;
          return (
            <span key={crumb.label} className="flex min-w-0 items-center gap-1.5">
              <ChevronRight className="size-3.5 shrink-0 text-border-strong" aria-hidden="true" />
              {crumb.href && !last ? (
                <Link href={crumb.href} className="truncate text-ink-muted hover:text-ink">
                  {crumb.label}
                </Link>
              ) : (
                <span className="truncate font-semibold text-ink" aria-current={last ? "page" : undefined}>
                  {crumb.label}
                </span>
              )}
            </span>
          );
        })}
      </nav>
      <div className="ml-auto flex items-center gap-2">
        {me?.organization ? <NotificationsBell /> : null}
      {canCreateLead ? (
        <div>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button size="sm">
                <Plus aria-hidden="true" /> New
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuItem onSelect={() => router.push("/leads?new=1")}>
                <UserPlus aria-hidden="true" /> New Lead
                <span className="ml-auto">
                  <Kbd>L</Kbd>
                </span>
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      ) : null}
      </div>
    </header>
  );
}
