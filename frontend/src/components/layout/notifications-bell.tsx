"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger, Segmented } from "@/components/ui/overlays";
import { formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import {
  getUnreadCount,
  listNotifications,
  markAllRead,
  markRead,
  type AppNotification,
  type NotificationTab,
} from "@/services/notifications";

const TABS = ["All", "Approvals", "Failures", "Mentions"] as const;
const TAB_KEYS: Record<(typeof TABS)[number], NotificationTab> = {
  All: "all",
  Approvals: "approvals",
  Failures: "failures",
  Mentions: "mentions",
};

/** Bell + panel (Shell board): unread badge (checked every 30 s), tabs, mark all read. */
export function NotificationsBell() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<(typeof TABS)[number]>("All");
  const unread = useQuery({ queryKey: ["notifications", "unread"], queryFn: getUnreadCount, refetchInterval: 30_000 });
  const list = useQuery({
    queryKey: ["notifications", "list", TAB_KEYS[tab]],
    queryFn: () => listNotifications(TAB_KEYS[tab]),
    enabled: open,
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["notifications"] });
  const readAll = useMutation({ mutationFn: markAllRead, onSuccess: refresh });
  const count = unread.data?.unread_count ?? 0;

  async function openItem(item: AppNotification) {
    if (!item.read) await markRead(item.id).catch(() => undefined);
    refresh();
    setOpen(false);
    if (item.link) router.push(item.link);
  }

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon-sm" className="relative" aria-label={count ? `Notifications, ${count} unread` : "Notifications"}>
          <Bell aria-hidden="true" />
          {count ? (
            <span className="absolute -right-0.5 -top-0.5 flex min-w-4 items-center justify-center rounded-full bg-danger-fill px-1 text-[10px] font-semibold leading-4 text-white">
              {count > 99 ? "99+" : count}
            </span>
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-[380px] p-0">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <p className="text-card-title font-semibold">Notifications</p>
          <Button variant="ghost" size="sm" disabled={!count} loading={readAll.isPending} onClick={() => readAll.mutate()}>
            <CheckCheck aria-hidden="true" /> Mark all read
          </Button>
        </div>
        <div className="border-b border-border px-4 py-2">
          <Segmented options={TABS} value={tab} onChange={setTab} label="Notification type" />
        </div>
        <ul className="max-h-[420px] overflow-y-auto">
          {list.isPending ? <li className="px-4 py-6 text-center text-table text-ink-muted">Loading…</li> : null}
          {list.data?.items.length === 0 ? (
            <li className="px-4 py-8 text-center text-table text-ink-muted">
              {tab === "Mentions" ? "Mentions arrive when comments are added (coming later)." : "You're all caught up."}
            </li>
          ) : null}
          {list.data?.items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => void openItem(item)}
                className={cn("flex w-full cursor-pointer gap-3 px-4 py-3 text-left hover:bg-subtle", !item.read && "bg-info-bg/40")}
              >
                <span className={cn("mt-1.5 size-2 shrink-0 rounded-full", item.read ? "bg-transparent" : "bg-primary")} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className={cn("block text-table", !item.read && "font-semibold")}>{item.title}</span>
                  {item.body ? <span className="block truncate text-label text-ink-secondary">{item.body}</span> : null}
                  <span className="block text-label text-ink-muted">{formatRelative(item.created_at)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
        <div className="border-t border-border px-4 py-2 text-right">
          <Link href="/settings/profile#notifications" className="text-label text-primary hover:underline" onClick={() => setOpen(false)}>
            Notification settings
          </Link>
        </div>
      </PopoverContent>
    </Popover>
  );
}
