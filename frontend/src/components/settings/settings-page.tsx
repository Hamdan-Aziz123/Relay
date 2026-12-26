"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { PageHeader } from "@/components/layout/page-header";
import { allowedBy, SETTINGS_NAV } from "@/components/layout/nav-items";
import { useCurrentUser } from "@/hooks/use-current-user";
import { cn } from "@/lib/utils";

/** Page title + the Settings tab bar shared by every settings page (Settings boards). */
export function SettingsPage({
  title,
  description,
  actions,
  children,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const { can } = useCurrentUser();
  const items = SETTINGS_NAV.filter((item) => allowedBy(item.permission, can));

  return (
    <>
      <PageHeader title={title} description={description} actions={actions} />
      <nav aria-label="Settings" className="mb-6 flex gap-6 overflow-x-auto border-b border-border">
        {items.map((item) => {
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "-mb-px whitespace-nowrap border-b-2 px-0.5 py-2.5 text-body font-medium",
                active
                  ? "border-primary font-semibold text-ink"
                  : "border-transparent text-ink-muted hover:text-ink",
              )}
            >
              {item.label}
            </Link>
          );
        })}
      </nav>
      {children}
    </>
  );
}
