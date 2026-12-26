"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Inbox as InboxIcon, Mail, Search } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useDeferredValue, useEffect, useState } from "react";

import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/form-controls";
import { Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import { INBOX_VIEWS, listConversations, type InboxView } from "@/services/inbox";

import { ConversationView, SentimentBadge } from "./conversation-view";

/** Inbox board: conversation list (filters, search) + the open conversation. */
export function InboxPage({ conversationId }: { conversationId?: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const leadId = searchParams.get("lead") ?? undefined;
  const [view, setView] = useState<InboxView>("all");
  const [search, setSearch] = useState("");
  const q = useDeferredValue(search.trim());

  const list = useQuery({
    queryKey: ["inbox", "list", view, q, leadId],
    queryFn: () => listConversations({ view, q: q || undefined, lead_id: leadId }),
    placeholderData: keepPreviousData,
    refetchInterval: 15000,
  });

  // Opened from a lead ("/inbox?lead=…"): jump to that lead's conversation.
  useEffect(() => {
    const first = list.data?.items[0];
    if (leadId && !conversationId && first) router.replace(`/inbox/${first.id}`);
  }, [leadId, conversationId, list.data, router]);

  return (
    <div className="-mx-6 -my-6 flex h-[calc(100vh-64px)] lg:-mx-8 min-h-[520px] overflow-hidden bg-surface">
      <aside
        className={cn("flex w-full shrink-0 flex-col border-r border-border lg:w-[340px]", conversationId && "hidden lg:flex")}
        aria-label="Conversations"
      >
        <div className="border-b border-border p-4">
          <h1 className="text-section font-semibold">Inbox</h1>
          <div className="relative mt-3">
            <Search className="pointer-events-none absolute left-3 top-3 size-4 text-ink-muted" aria-hidden="true" />
            <Input
              type="search"
              aria-label="Search conversations"
              placeholder="Search conversations…"
              className="pl-9"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5" role="tablist" aria-label="Filter conversations">
            {INBOX_VIEWS.map((v) => (
              <button
                key={v.key}
                type="button"
                role="tab"
                aria-selected={view === v.key}
                onClick={() => setView(v.key)}
                className={cn(
                  "cursor-pointer rounded-full border px-2.5 py-1 text-label font-medium",
                  view === v.key ? "border-primary bg-hover text-primary" : "border-border text-ink-secondary hover:bg-subtle",
                )}
              >
                {v.label}
                {list.data ? <span className="ml-1 tabular text-ink-muted">{list.data.counts[v.key]}</span> : null}
              </button>
            ))}
          </div>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto">
          {list.isError ? (
            <FormAlert error={list.error} className="m-4" />
          ) : list.isPending ? (
            <div className="flex flex-col gap-2 p-4">
              {Array.from({ length: 5 }, (_, i) => (
                <Skeleton key={i} className="h-16" />
              ))}
            </div>
          ) : list.data.items.length === 0 ? (
            <p className="p-6 text-center text-table text-ink-muted">
              {q ? "No conversations match your search." : "No conversations here yet. Website inquiries appear here automatically."}
            </p>
          ) : (
            <ul>
              {list.data.items.map((c) => (
                <li key={c.id}>
                  <Link
                    href={`/inbox/${c.id}`}
                    aria-current={c.id === conversationId ? "page" : undefined}
                    className={cn(
                      "flex gap-3 border-b border-border px-4 py-3 hover:bg-canvas",
                      c.id === conversationId && "bg-hover",
                    )}
                  >
                    <Avatar name={c.lead.full_name} size="sm" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className={cn("truncate text-body", c.unread_count ? "font-semibold text-ink" : "text-ink-secondary")}>
                          {c.lead.full_name}
                        </span>
                        {c.unread_count ? <span className="size-2 shrink-0 rounded-full bg-primary" aria-label={`${c.unread_count} unread`} /> : null}
                        <span className="ml-auto shrink-0 text-label text-ink-muted">{formatRelative(c.last_message_at)}</span>
                      </div>
                      <p className={cn("truncate text-table", c.unread_count ? "font-medium text-ink" : "text-ink-secondary")}>{c.subject}</p>
                      <p className="truncate text-table text-ink-muted">{c.last_message_preview}</p>
                      <div className="mt-1 flex flex-wrap gap-1">
                        <SentimentBadge sentiment={c.sentiment_latest} />
                        {c.has_pending_approval ? <Badge tone="amber">Needs approval</Badge> : null}
                        {c.needs_response && !c.has_pending_approval ? <Badge tone="blue">Needs response</Badge> : null}
                      </div>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>
      <main className={cn("min-w-0 flex-1 flex-col", conversationId ? "flex" : "hidden lg:flex")}>
        {conversationId ? (
          <ConversationView key={conversationId} conversationId={conversationId} />
        ) : (
          <div className="flex flex-1 items-center justify-center p-6">
            <EmptyState
              icon={list.data?.total ? Mail : InboxIcon}
              title={list.data?.total ? "Select a conversation" : "Your inbox is empty"}
              description="Customer messages, AI reply drafts and approvals appear here."
            />
          </div>
        )}
      </main>
    </div>
  );
}
