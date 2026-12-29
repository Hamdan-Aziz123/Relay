"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { useCurrentUser } from "@/hooks/use-current-user";
import { cn } from "@/lib/utils";

import { findNavItem, findSettingsItem } from "./nav-items";

/**
 * Organization › Section › Page.
 *
 * Shown in the header on wide screens. On small screens (where the ☰ menu
 * button appears) the header has no room, so AppShell shows it at the top of
 * the page instead. Only one of the two is ever visible.
 */
export function Breadcrumbs({ className }: { className?: string }) {
  const pathname = usePathname();
  const { me } = useCurrentUser();
  const current = findNavItem(pathname);
  const settingsPage = findSettingsItem(pathname);

  const crumbs: { label: string; href?: string }[] = [];
  if (current) crumbs.push({ label: current.label, href: settingsPage ? current.href : undefined });
  if (settingsPage) crumbs.push({ label: settingsPage.label });

  return (
    <nav aria-label="Breadcrumb" className={cn("min-w-0 items-center gap-1.5 whitespace-nowrap text-body", className)}>
      <span className="truncate text-ink-muted">{me?.organization?.name ?? "Relay"}</span>
      {crumbs.map((crumb, index) => {
        const last = index === crumbs.length - 1;
        return (
          <span key={crumb.label} className="flex min-w-0 items-center gap-1.5">
            <ChevronRight className="size-3.5 shrink-0 text-ink-disabled" aria-hidden="true" />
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
  );
}
