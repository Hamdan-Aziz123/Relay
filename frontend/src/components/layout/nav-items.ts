import {
  Activity,
  Palette,
  CalendarDays,
  Columns3,
  LayoutDashboard,
  Mail,
  Settings,
  Sparkles,
  Users,
  Workflow,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icon: LucideIcon;
  /** Phase in which the real page is built (shown on the placeholder page). */
  phase: number;
}

/** Main navigation, in the order of the Shell board. */
export const MAIN_NAV: NavItem[] = [
  { label: "Overview", href: "/dashboard", icon: LayoutDashboard, phase: 9 },
  { label: "CRM Pipeline", href: "/pipeline", icon: Columns3, phase: 4 },
  { label: "Leads", href: "/leads", icon: Users, phase: 3 },
  { label: "Inbox", href: "/inbox", icon: Mail, phase: 6 },
  { label: "Calendar", href: "/calendar", icon: CalendarDays, phase: 7 },
  { label: "Automations", href: "/automations", icon: Workflow, phase: 8 },
  { label: "AI Agent", href: "/ai-agent", icon: Sparkles, phase: 5 },
  { label: "Settings", href: "/settings", icon: Settings, phase: 2 },
];

/** Developer pages (Phase 1). Hidden from the menu once the product pages exist. */
export const DEV_NAV: NavItem[] = [
  { label: "System status", href: "/system-status", icon: Activity, phase: 1 },
  { label: "Design system", href: "/dev/design-system", icon: Palette, phase: 1 },
];

/** Settings sub-pages (Settings boards). `permission`: one permission, or a
 * list where any one is enough. */
export const SETTINGS_NAV: { label: string; href: string; permission?: string | string[] }[] = [
  { label: "Overview", href: "/settings" },
  { label: "Organization", href: "/settings/organization" },
  { label: "Team", href: "/settings/team", permission: "team.manage" },
  { label: "Pipelines", href: "/settings/pipelines", permission: "org.settings" },
  { label: "Roles & Permissions", href: "/settings/roles" },
  { label: "Integrations", href: "/settings/integrations", permission: "integrations.manage" },
  { label: "Security", href: "/settings/security", permission: ["audit.view", "team.manage"] },
  { label: "Profile", href: "/settings/profile" },
];

export function findSettingsItem(pathname: string) {
  return SETTINGS_NAV.find(
    (item) => pathname === item.href || (item.href !== "/settings" && pathname.startsWith(`${item.href}/`)),
  );
}

export function findNavItem(pathname: string): NavItem | undefined {
  return [...MAIN_NAV, ...DEV_NAV].find(
    (item) => pathname === item.href || pathname.startsWith(`${item.href}/`),
  );
}

/** May the person see this item? (any one of the listed permissions is enough) */
export function allowedBy(permission: string | string[] | undefined, can: (p: string) => boolean): boolean {
  if (!permission) return true;
  return (Array.isArray(permission) ? permission : [permission]).some(can);
}
