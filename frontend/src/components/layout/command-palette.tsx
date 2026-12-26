"use client";

import { useQuery } from "@tanstack/react-query";
import {
  CalendarPlus,
  CornerDownLeft,
  FileUp,
  Loader2,
  Mail,
  Search,
  UserPlus,
  Users,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { Dialog as DialogPrimitive } from "radix-ui";
import { useEffect, useMemo, useRef, useState } from "react";

import { Kbd } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { cn } from "@/lib/utils";
import { search } from "@/services/workspace";

import { allowedBy, MAIN_NAV, SETTINGS_NAV } from "./nav-items";

interface Item {
  id: string;
  group: string;
  label: string;
  detail?: string;
  href: string;
  icon: LucideIcon;
  shortcut?: string;
}

/** The quick-create actions and their one-key shortcuts (also used by the header). */
export function useQuickActions(): Item[] {
  const { me } = useCurrentUser();
  const permissions = me?.permissions;
  return useMemo(() => {
    const can = (permission: string) => Boolean(permissions?.[permission]);
    const actions: Item[] = [];
    if (can("leads.create"))
      actions.push({ id: "new-lead", group: "Create", label: "New lead", href: "/leads?new=1", icon: UserPlus, shortcut: "L" });
    if (can("meetings.manage"))
      actions.push({ id: "new-meeting", group: "Create", label: "New meeting", href: "/calendar?new=1", icon: CalendarPlus, shortcut: "M" });
    if (can("workflows.manage"))
      actions.push({ id: "new-workflow", group: "Create", label: "New automation", href: "/automations?new=1", icon: Workflow, shortcut: "W" });
    if (can("leads.import"))
      actions.push({ id: "import", group: "Create", label: "Import leads from CSV", href: "/leads/import", icon: FileUp });
    return actions;
  }, [permissions]);
}

function useDebounced(value: string, ms: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), ms);
    return () => window.clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}

/**
 * ⌘K / Ctrl+K menu (Phase 10): jump to a page, create something, or find a
 * lead, conversation or automation. Results follow the same permissions as
 * their pages (the API filters them).
 */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter();
  const { can } = useCurrentUser();
  const actions = useQuickActions();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const list = useRef<HTMLUListElement>(null);
  const q = useDebounced(query.trim(), 200);

  const results = useQuery({
    queryKey: ["search", q],
    queryFn: () => search(q),
    enabled: open && q.length >= 2,
    staleTime: 15_000,
  });

  const items = useMemo(() => {
    const term = query.trim().toLowerCase();
    const matches = (text: string) => !term || text.toLowerCase().includes(term);
    const pages: Item[] = [
      ...MAIN_NAV.map((n) => ({ id: `page-${n.href}`, group: "Go to", label: n.label, href: n.href, icon: n.icon })),
      ...SETTINGS_NAV.filter((n) => allowedBy(n.permission, can)).map((n) => ({
        id: `settings-${n.href}`,
        group: "Go to",
        label: n.href === "/settings" ? "Settings" : `Settings › ${n.label}`,
        href: n.href,
        icon: MAIN_NAV.find((m) => m.href === "/settings")?.icon ?? Search,
      })),
    ];
    const found: Item[] = [];
    const data = results.data;
    if (data && term.length >= 2) {
      for (const lead of data.leads)
        found.push({ id: `lead-${lead.id}`, group: "Leads", label: lead.name, detail: [lead.detail, lead.stage].filter(Boolean).join(" · "), href: `/leads/${lead.id}`, icon: Users });
      for (const c of data.conversations)
        found.push({ id: `conv-${c.id}`, group: "Conversations", label: c.subject, detail: c.lead_name, href: `/inbox/${c.id}`, icon: Mail });
      for (const w of data.workflows)
        found.push({ id: `wf-${w.id}`, group: "Automations", label: w.name, detail: w.status, href: `/automations/${w.id}`, icon: Workflow });
    }
    return [...found, ...actions.filter((a) => matches(a.label)), ...pages.filter((p) => matches(p.label))];
  }, [query, results.data, actions, can]);

  useEffect(() => setActive(0), [query, results.data]);
  useEffect(() => {
    if (!open) setQuery("");
  }, [open]);
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-index="${active}"]`)?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const go = (item: Item | undefined) => {
    if (!item) return;
    onOpenChange(false);
    router.push(item.href);
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => Math.min(i + 1, items.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => Math.max(i - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      go(items[active]);
    }
  };

  const searching = results.isFetching && q.length >= 2;
  let lastGroup = "";
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-[rgba(15,23,42,0.45)]" />
        <DialogPrimitive.Content
          className="fixed left-1/2 top-[12vh] z-50 w-[calc(100%-32px)] max-w-xl -translate-x-1/2 overflow-hidden rounded-modal border border-border bg-surface shadow-modal"
          onKeyDown={onKeyDown}
        >
          <DialogPrimitive.Title className="sr-only">Search Relay</DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">
            Type to find leads, conversations, automations and pages. Use the arrow keys and Enter.
          </DialogPrimitive.Description>
          <div className="flex items-center gap-2 border-b border-border px-4">
            {searching ? (
              <Loader2 className="size-4 animate-spin text-ink-muted" aria-hidden="true" />
            ) : (
              <Search className="size-4 text-ink-muted" aria-hidden="true" />
            )}
            <input
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search leads, conversations, automations, pages…"
              aria-label="Search"
              role="combobox"
              aria-expanded="true"
              aria-controls="command-results"
              aria-activedescendant={items[active] ? `command-${items[active].id}` : undefined}
              className="h-12 flex-1 bg-transparent text-body outline-none placeholder:text-ink-disabled"
              maxLength={100}
            />
            <Kbd>Esc</Kbd>
          </div>
          <ul id="command-results" ref={list} role="listbox" aria-label="Results" className="max-h-[60vh] overflow-y-auto p-2">
            {items.length === 0 ? (
              <li className="px-3 py-6 text-center text-table text-ink-muted">
                {searching ? "Searching…" : `Nothing found for "${query.trim()}".`}
              </li>
            ) : (
              items.map((item, index) => {
                const header = item.group !== lastGroup ? item.group : null;
                lastGroup = item.group;
                const Icon = item.icon;
                return (
                  <li key={item.id} role="presentation">
                    {header ? (
                      <p className="px-3 pb-1 pt-2 text-label font-semibold uppercase tracking-[0.04em] text-ink-muted">{header}</p>
                    ) : null}
                    <button
                      type="button"
                      id={`command-${item.id}`}
                      role="option"
                      aria-selected={index === active}
                      data-index={index}
                      onMouseMove={() => setActive(index)}
                      onClick={() => go(item)}
                      className={cn(
                        "flex w-full cursor-pointer items-center gap-3 rounded-control px-3 py-2 text-left text-table",
                        index === active ? "bg-hover text-ink" : "text-ink-secondary",
                      )}
                    >
                      <Icon className="size-4 shrink-0 text-ink-muted" aria-hidden="true" />
                      <span className="min-w-0 flex-1 truncate">
                        <span className="font-medium text-ink">{item.label}</span>
                        {item.detail ? <span className="ml-2 text-ink-muted">{item.detail}</span> : null}
                      </span>
                      {item.shortcut ? <Kbd>{item.shortcut}</Kbd> : null}
                      {index === active ? <CornerDownLeft className="size-3.5 text-ink-muted" aria-hidden="true" /> : null}
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}
