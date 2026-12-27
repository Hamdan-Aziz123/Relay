"use client";

import { PanelLeft } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { Tooltip } from "@/components/ui/overlays";
import { cn } from "@/lib/utils";

import { DEV_NAV, MAIN_NAV, type NavItem } from "./nav-items";
import { OrganizationSwitcher } from "./organization-switcher";
import { RelayLogo } from "./relay-logo";
import { UserCard } from "./user-card";

/**
 * Navy sidebar from the Shell board: 240 px expanded, 72 px collapsed (icons with
 * tooltips). Between 768 and 1024 px it shows the 72 px rail; on phones it is
 * hidden and opens as a drawer from the header's menu button (`mobile`).
 *
 * Top: organization switcher. Bottom: developer pages, the signed-in user and
 * Log out.
 */
export function Sidebar({
  collapsed,
  onToggle,
  mobile = false,
}: {
  collapsed: boolean;
  onToggle: () => void;
  mobile?: boolean;
}) {
  const pathname = usePathname();
  const showLabels = mobile || !collapsed;

  return (
    <aside
      data-drawer={mobile ? "" : undefined}
      className={cn(
        "flex shrink-0 flex-col gap-4 bg-navy px-3 py-4 text-white dark:border-r dark:border-white/[0.06]",
        mobile
          ? "h-full w-72 overflow-y-auto"
          : cn(
              "sticky top-0 hidden h-screen transition-[width] duration-200 md:flex",
              collapsed ? "w-[72px]" : "w-[72px] lg:w-60",
            ),
      )}
    >
      <div className={cn("flex items-center gap-2.5 px-1", collapsed && "lg:flex-col")}>
        <RelayLogo />
        {showLabels ? (
          <span className="hidden text-[17px] font-bold tracking-[0.02em] lg:inline">Relay</span>
        ) : null}
        <button
          type="button"
          onClick={onToggle}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          className={cn(
            "ml-auto hidden cursor-pointer rounded-badge p-1.5 text-sidebar-muted hover:bg-white/10 hover:text-white lg:flex",
            collapsed && "lg:ml-0",
          )}
        >
          <PanelLeft className="size-[18px]" aria-hidden="true" />
        </button>
      </div>

      <OrganizationSwitcher showLabels={showLabels} />

      <nav aria-label="Main" className="flex flex-col gap-0.5">
        {MAIN_NAV.map((item) => (
          <NavLink key={item.href} item={item} pathname={pathname} showLabel={showLabels} />
        ))}
      </nav>

      <div className="mt-auto flex flex-col gap-0.5">
        {showLabels ? (
          <p className="hidden px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-[0.06em] text-sidebar-muted lg:block">
            Developer
          </p>
        ) : null}
        {DEV_NAV.map((item) => (
          <NavLink key={item.href} item={item} pathname={pathname} showLabel={showLabels} />
        ))}
        <div className="mt-2">
          <UserCard showLabels={showLabels} />
        </div>
      </div>
    </aside>
  );
}

function NavLink({ item, pathname, showLabel }: { item: NavItem; pathname: string; showLabel: boolean }) {
  const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
  const Icon = item.icon;
  const link = (
    <Link
      href={item.href}
      aria-current={active ? "page" : undefined}
      aria-label={item.label}
      className={cn(
        "flex h-[38px] items-center gap-2.5 whitespace-nowrap rounded-control px-2.5 text-body font-medium",
        active ? "bg-primary-fill text-white" : "text-sidebar-ink hover:bg-white/[0.08] hover:text-white",
        !showLabel && "justify-center",
      )}
    >
      <Icon className="size-[18px] shrink-0" aria-hidden="true" />
      {showLabel ? <span className="hidden lg:inline">{item.label}</span> : null}
    </Link>
  );
  return showLabel ? (
    link
  ) : (
    <Tooltip content={item.label} side="right">
      {link}
    </Tooltip>
  );
}
