"use client";

import { ChevronRight, Menu, Plus, Search } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { Kbd } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";

import { CommandPalette, useQuickActions } from "./command-palette";
import { findNavItem, findSettingsItem } from "./nav-items";
import { NotificationsBell } from "./notifications-bell";
import { ThemeToggle } from "./theme-toggle";

/** True while the person is typing somewhere (shortcuts must not fire then). */
function isTyping(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null;
  return Boolean(element?.closest("input, textarea, select, [contenteditable='true'], [role='dialog'], [role='menu']"));
}

/**
 * 64 px white header with breadcrumb (Shell board): Organization › Section › Page.
 *
 * Search (⌘K / Ctrl+K) opens the command menu (Phase 10). "New" quick-create
 * menu with one-key shortcuts: L lead, M meeting, W automation, N opens the
 * menu. The bell (Phase 9) shows notifications. The sun / moon button switches
 * light and dark mode.
 */
export function AppHeader({ onOpenMenu }: { onOpenMenu?: () => void }) {
  const pathname = usePathname();
  const { me } = useCurrentUser();
  const router = useRouter();
  const actions = useQuickActions();
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [newOpen, setNewOpen] = useState(false);
  const hasOrganization = Boolean(me?.organization);

  useEffect(() => {
    if (!hasOrganization) return;
    function onKey(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
        return;
      }
      if (event.metaKey || event.ctrlKey || event.altKey || isTyping(event.target)) return;
      const key = event.key.toUpperCase();
      if (key === "N" && actions.length) {
        event.preventDefault();
        setNewOpen(true);
        return;
      }
      const action = actions.find((a) => a.shortcut === key);
      if (action) {
        event.preventDefault();
        router.push(action.href);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [hasOrganization, actions, router]);
  const current = findNavItem(pathname);
  const settingsPage = findSettingsItem(pathname);

  const crumbs: { label: string; href?: string }[] = [];
  if (current) crumbs.push({ label: current.label, href: settingsPage ? current.href : undefined });
  if (settingsPage) crumbs.push({ label: settingsPage.label });

  return (
    <header className="flex h-16 shrink-0 items-center gap-3 border-b border-border bg-surface px-4 sm:gap-4 sm:px-6">
      {onOpenMenu ? (
        <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu" onClick={onOpenMenu}>
          <Menu aria-hidden="true" />
        </Button>
      ) : null}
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
        {hasOrganization ? (
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="hidden h-9 cursor-pointer items-center gap-2 rounded-control border border-border bg-canvas px-3 text-table text-ink-muted hover:bg-subtle md:flex"
          >
            <Search className="size-4" aria-hidden="true" />
            <span className="w-32 text-left">Search…</span>
            <Kbd>⌘K</Kbd>
          </button>
        ) : null}
        {hasOrganization ? (
          <Button
            variant="ghost"
            size="icon"
            className="md:hidden"
            aria-label="Search"
            onClick={() => setPaletteOpen(true)}
          >
            <Search aria-hidden="true" />
          </Button>
        ) : null}
        <ThemeToggle />
        {hasOrganization ? <NotificationsBell /> : null}
        {actions.length ? (
          <DropdownMenu open={newOpen} onOpenChange={setNewOpen}>
            <DropdownMenuTrigger asChild>
              <Button size="sm">
                <Plus aria-hidden="true" /> New
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              {actions.map((action) => (
                <DropdownMenuItem key={action.id} onSelect={() => router.push(action.href)}>
                  <action.icon aria-hidden="true" /> {action.label}
                  {action.shortcut ? (
                    <span className="ml-auto pl-4">
                      <Kbd>{action.shortcut}</Kbd>
                    </span>
                  ) : null}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : null}
      </div>
      {hasOrganization ? <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} /> : null}
    </header>
  );
}
