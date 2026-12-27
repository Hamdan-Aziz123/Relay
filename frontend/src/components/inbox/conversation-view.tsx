"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowLeft, CheckCheck, Loader2, MessageSquareReply, RefreshCw, Sparkles, StickyNote } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { LeadScore, PriorityBadge, StageBadge } from "@/components/leads/lead-badges";
import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, Textarea } from "@/components/ui/form-controls";
import { Dialog, DialogContent } from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { formatDateTime, formatRelative } from "@/lib/dates";
import { formatPkrShort } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  draftBusy,
  getConversation,
  getMessages,
  markRead,
  simulateCustomerReply,
  summarizeConversation,
  updateConversation,
  type ConversationDetail,
  type InboxMessage,
  type Sentiment,
} from "@/services/inbox";

import { DraftPanel } from "./draft-panel";

export function SentimentBadge({ sentiment }: { sentiment: Sentiment | null }) {
  if (!sentiment) return null;
  const tone = sentiment === "positive" ? "green" : sentiment === "negative" ? "red" : "slate";
  return (
    <Badge tone={tone} title="Customer mood, as read by AI">
      {sentiment[0]!.toUpperCase() + sentiment.slice(1)}
    </Badge>
  );
}

/** Conversation board: thread, summary, composer/draft/approval, lead side panel. */
export function ConversationView({ conversationId }: { conversationId: string }) {
  const queryClient = useQueryClient();
  const detail = useQuery({
    queryKey: ["inbox", "conversation", conversationId],
    queryFn: () => getConversation(conversationId),
    refetchInterval: (q) => {
      const data = q.state.data;
      if (!data) return false;
      return draftBusy(data.active_draft) || data.summary_status === "queued" || data.summary_status === "running" ? 3000 : 15000;
    },
  });
  const messages = useQuery({
    queryKey: ["inbox", "messages", conversationId],
    queryFn: () => getMessages(conversationId),
    refetchInterval: 15000,
  });
  const unread = detail.data?.unread_count ?? 0;

  useEffect(() => {
    if (unread > 0) {
      void markRead(conversationId).then(() => queryClient.invalidateQueries({ queryKey: ["inbox", "list"] }));
    }
  }, [conversationId, unread, queryClient]);

  // When a draft finishes sending, the thread has a new message.
  const draftStatus = detail.data?.active_draft?.status;
  useEffect(() => {
    void queryClient.invalidateQueries({ queryKey: ["inbox", "messages", conversationId] });
  }, [draftStatus, conversationId, queryClient]);

  const update = useMutation({
    mutationFn: (body: { status?: "open" | "closed" | "archived"; needs_response?: boolean }) => updateConversation(conversationId, body),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["inbox"] }),
    onError: (error) => toast.error(error.message),
  });

  if (detail.isPending) return <Skeleton className="m-4 h-[60vh]" />;
  if (detail.isError) return <FormAlert error={detail.error} className="m-4" />;
  const c = detail.data;

  return (
    <div className="grid min-h-0 flex-1 xl:grid-cols-[minmax(0,1fr)_300px]">
      <section className="flex min-h-0 min-w-0 flex-col" aria-label="Conversation">
        <header className="flex flex-wrap items-start gap-3 border-b border-border px-5 py-4">
          <Link href="/inbox" className="mt-1 text-ink-muted hover:text-ink lg:hidden" aria-label="Back to inbox">
            <ArrowLeft className="size-4" aria-hidden="true" />
          </Link>
          <div className="min-w-0 flex-1">
            <h2 className="truncate text-section font-semibold">{c.subject}</h2>
            <p className="mt-0.5 flex flex-wrap items-center gap-2 text-table text-ink-muted">
              {c.lead.full_name} · {c.lead.email ?? "no email"}
              <SentimentBadge sentiment={c.sentiment_latest} />
              {c.status !== "open" ? <Badge tone="slate">{c.status === "closed" ? "Closed" : "Archived"}</Badge> : null}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {c.simulator_enabled ? <SimulateReply conversation={c} /> : null}
            {c.needs_response ? (
              <Button variant="secondary" size="sm" onClick={() => update.mutate({ needs_response: false })}>
                <CheckCheck aria-hidden="true" /> Mark as done
              </Button>
            ) : null}
            {c.status === "archived" || c.status === "closed" ? (
              <Button variant="secondary" size="sm" onClick={() => update.mutate({ status: "open" })}>
                Reopen
              </Button>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => update.mutate({ status: "archived" })}>
                <Archive aria-hidden="true" /> Archive
              </Button>
            )}
          </div>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto bg-canvas px-5 py-4">
          <SummaryCard conversation={c} />
          {messages.isPending ? (
            <Skeleton className="h-40" />
          ) : messages.isError ? (
            <FormAlert error={messages.error} />
          ) : (
            <ol className="flex flex-col gap-3">
              {messages.data.map((m) => (
                <MessageBubble key={m.id} message={m} leadName={c.lead.full_name} />
              ))}
            </ol>
          )}
        </div>

        <DraftPanel conversation={c} />
      </section>
      <LeadPanel conversation={c} />
    </div>
  );
}

function MessageBubble({ message, leadName }: { message: InboxMessage; leadName: string }) {
  if (message.direction === "internal_note") {
    return (
      <li className="mx-auto w-full max-w-2xl rounded-control border border-warning-border bg-warning-bg px-3 py-2 text-table">
        <p className="mb-1 flex items-center gap-1.5 text-label font-medium text-warning-ink">
          <StickyNote className="size-3" aria-hidden="true" /> Internal note · {message.author?.full_name ?? "Team"} ·{" "}
          {formatRelative(message.created_at)}
        </p>
        <p className="whitespace-pre-wrap text-ink">{message.body_text}</p>
      </li>
    );
  }
  const inbound = message.direction === "inbound";
  return (
    <li className={cn("flex w-full", inbound ? "justify-start" : "justify-end")}>
      <article
        className={cn(
          "max-w-[85%] rounded-card border px-4 py-3 shadow-card",
          inbound ? "border-border bg-surface" : "border-info-border bg-info-bg",
        )}
      >
        <header className="mb-1 flex flex-wrap items-center gap-2 text-label text-ink-muted">
          <span className="font-semibold text-ink">{inbound ? leadName : message.author?.full_name ?? "You"}</span>
          <span title={formatDateTime(message.created_at)}>{formatRelative(message.created_at)}</span>
          {inbound ? <SentimentBadge sentiment={message.sentiment} /> : null}
          {!inbound && message.delivery_status === "sent" ? (
            <span className="text-success-ink">Sent to {message.to_address}</span>
          ) : null}
        </header>
        {message.subject ? <p className="mb-1 text-table font-medium">{message.subject}</p> : null}
        <p className="whitespace-pre-wrap text-body text-ink">{message.body_text}</p>
      </article>
    </li>
  );
}

function SummaryCard({ conversation }: { conversation: ConversationDetail }) {
  const queryClient = useQueryClient();
  const summarize = useMutation({
    mutationFn: () => summarizeConversation(conversation.id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["inbox", "conversation", conversation.id] }),
    onError: (error) => toast.error(error.message),
  });
  const busy = conversation.summary_status === "queued" || conversation.summary_status === "running";
  const s = conversation.summary;
  const sections: [string, string[] | undefined][] = s
    ? [
        ["Requirements", s.requirements],
        ["Decisions", s.decisions],
        ["Open questions", s.outstanding_questions],
        ["Commitments", s.commitments],
        ["Next steps", s.next_steps],
      ]
    : [];
  return (
    <Card className="mb-4 border-ai-border">
      <div className="flex items-center gap-2">
        <Sparkles className="size-4 text-ai" aria-hidden="true" />
        <h3 className="text-card-title font-semibold">AI summary</h3>
        {conversation.summary_updated_at ? (
          <span className="text-label text-ink-muted">updated {formatRelative(conversation.summary_updated_at).toLowerCase()}</span>
        ) : null}
        <Button variant="ghost" size="sm" className="ml-auto text-ai-ink" loading={summarize.isPending} disabled={busy} onClick={() => summarize.mutate()}>
          {busy ? <Loader2 className="animate-spin" aria-hidden="true" /> : <RefreshCw aria-hidden="true" />}
          {busy ? "Summarizing…" : s ? "Refresh" : "Summarize"}
        </Button>
      </div>
      {conversation.summary_status === "failed" ? (
        <p className="mt-2 text-table text-danger-ink">The last summary failed. Check that Ollama is running, then try again.</p>
      ) : null}
      {s ? (
        <div className="mt-3">
          {s.overview ? <p className="text-body text-ink-secondary">{s.overview}</p> : null}
          <dl className="mt-2 grid gap-x-6 gap-y-2 sm:grid-cols-2">
            {sections
              .filter(([, items]) => items && items.length)
              .map(([label, items]) => (
                <div key={label}>
                  <dt className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">{label}</dt>
                  <dd>
                    <ul className="mt-0.5 list-disc pl-4 text-table text-ink">
                      {items!.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </dd>
                </div>
              ))}
          </dl>
        </div>
      ) : !busy ? (
        <p className="mt-1 text-table text-ink-muted">Get requirements, decisions, open questions and next steps in one view.</p>
      ) : null}
    </Card>
  );
}

function LeadPanel({ conversation }: { conversation: ConversationDetail }) {
  const lead = conversation.lead;
  const rows: [string, React.ReactNode][] = [
    ["Email", lead.email ?? "—"],
    ["Phone", lead.phone ?? "—"],
    ["Location", lead.location ?? "—"],
    ["Budget", lead.budget_amount !== null ? formatPkrShort(lead.budget_amount) : "—"],
    ["Owner", lead.owner?.full_name ?? "Unassigned"],
  ];
  return (
    <aside className="hidden border-l border-border bg-surface p-5 xl:block" aria-label="Lead">
      <div className="flex items-center gap-3">
        <Avatar name={lead.full_name} size="lg" />
        <div className="min-w-0">
          <p className="truncate text-body font-semibold">{lead.full_name}</p>
          <p className="truncate text-table text-ink-muted">{lead.company_name ?? "Individual"}</p>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <StageBadge stage={lead.stage} />
        <PriorityBadge priority={lead.priority} />
        <LeadScore score={lead.score} status={lead.qualification_status} />
      </div>
      <dl className="mt-4 flex flex-col gap-2 text-table">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3">
            <dt className="text-ink-muted">{label}</dt>
            <dd className="truncate text-right text-ink">{value}</dd>
          </div>
        ))}
      </dl>
      <Button variant="secondary" size="sm" className="mt-4 w-full" asChild>
        <Link href={`/leads/${lead.id}`}>Open lead</Link>
      </Button>
    </aside>
  );
}

function SimulateReply({ conversation }: { conversation: ConversationDetail }) {
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const [subject, setSubject] = useState(`Re: ${conversation.subject}`);
  const [body, setBody] = useState("");
  const send = useMutation({
    mutationFn: () =>
      simulateCustomerReply({
        from_email: conversation.lead.email ?? "",
        subject,
        body,
        conversation_id: conversation.id,
      }),
    onSuccess: () => {
      toast.success("Customer reply added");
      setBody("");
      setOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["inbox"] });
    },
    onError: (error) => toast.error(error.message),
  });
  if (!conversation.lead.email) return null;
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button variant="ghost" size="sm" onClick={() => setOpen(true)} title="Development tool">
        <MessageSquareReply aria-hidden="true" /> Simulate customer reply
      </Button>
      <DialogContent
        title="Simulate a customer reply"
        description={`Adds an email from ${conversation.lead.email} exactly as if the customer had replied. Development only.`}
      >
        <div className="flex flex-col gap-2">
          <Input aria-label="Subject" maxLength={300} value={subject} onChange={(e) => setSubject(e.target.value)} />
          <Textarea aria-label="Customer message" rows={5} maxLength={20000} placeholder="e.g. Thank you! Can we visit on Saturday?" value={body} onChange={(e) => setBody(e.target.value)} />
          <div className="mt-2 flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button loading={send.isPending} disabled={!body.trim()} onClick={() => send.mutate()}>
              Add reply
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
