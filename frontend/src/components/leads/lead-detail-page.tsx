"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  Bot,
  CalendarClock,
  FileText,
  Inbox,
  Mail,
  MoreHorizontal,
  Pencil,
  StickyNote,
  Trash2,
  User,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { LeadScore, NextActionBadge, PriorityBadge, StageBadge } from "@/components/leads/lead-badges";
import { LeadFormDrawer } from "@/components/leads/lead-form-drawer";
import { LostReasonDialog } from "@/components/pipeline/lost-reason-dialog";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Segmented,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/overlays";
import { QualificationCard } from "@/components/ai/qualification-card";
import { LeadMeetings } from "@/components/calendar/lead-meetings";
import { ScheduleDialog } from "@/components/calendar/schedule-dialog";
import { Card, CardHeader, Eyebrow, Skeleton } from "@/components/ui/surfaces";
import { useDirectory } from "@/hooks/use-workspace-data";
import { formatDate, formatDateTime, formatRelative } from "@/lib/dates";
import { formatPkrFull } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import {
  addNote,
  archiveLead,
  deleteLead,
  deleteNote,
  editNote,
  getActivities,
  getInquiries,
  getLead,
  getNotes,
  PRIORITY_LABELS,
  restoreLead,
  SOURCE_LABELS,
  updateLead,
  type Activity,
  type LeadDetail,
  type LeadUpdate,
  type Priority,
  type Stage,
} from "@/services/leads";

/** Lead details board (Phase 3 parts: summary, timeline, inquiries, notes, side panel). */
export function LeadDetailPage({ leadId }: { leadId: string }) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const lead = useQuery({ queryKey: ["leads", "detail", leadId], queryFn: () => getLead(leadId) });
  const [editing, setEditing] = useState(false);
  const [scheduling, setScheduling] = useState(false);
  const [tab, setTab] = useState("overview");
  const [confirm, setConfirm] = useState<"archive" | "delete" | null>(null);

  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["leads"] });
  const update = useMutation({
    mutationFn: (body: LeadUpdate) => updateLead(leadId, body),
    onSuccess: (next) => {
      queryClient.setQueryData(["leads", "detail", leadId], next);
      refresh();
    },
    onError: (error) => toast.error(error.message),
  });
  const archive = useMutation({
    mutationFn: (archived: boolean) => (archived ? archiveLead(leadId) : restoreLead(leadId)),
    onSuccess: (next) => {
      queryClient.setQueryData(["leads", "detail", leadId], next);
      refresh();
      setConfirm(null);
      toast.success(next.archived_at ? "Lead archived" : "Lead restored");
    },
    onError: (error) => toast.error(error.message),
  });
  const remove = useMutation({
    mutationFn: () => deleteLead(leadId),
    onSuccess: () => {
      refresh();
      toast.success("Lead deleted");
      router.replace("/leads");
    },
    onError: (error) => toast.error(error.message),
  });

  if (lead.isPending) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-10 w-1/3" />
        <div className="grid gap-5 lg:grid-cols-[1fr_320px]">
          <Skeleton className="h-96" />
          <Skeleton className="h-96" />
        </div>
      </div>
    );
  }
  if (lead.isError) {
    const notFound = lead.error instanceof ApiError && lead.error.status === 404;
    return (
      <EmptyState
        icon={notFound ? User : AlertTriangle}
        title={notFound ? "Lead not found" : "Couldn’t load this lead"}
        description={
          notFound
            ? "It may have been deleted, or it isn’t assigned to you."
            : `${lead.error.message}${lead.error instanceof ApiError && lead.error.requestId ? ` Error ref ${lead.error.requestId}.` : ""}`
        }
        action={
          <Button variant="secondary" asChild>
            <Link href="/leads">Back to leads</Link>
          </Button>
        }
      />
    );
  }

  const data = lead.data;
  const perms = data.permissions;

  return (
    <>
      <Link href="/leads" className="mb-3 inline-flex items-center gap-1 text-table font-medium text-ink-muted hover:text-ink">
        <ArrowLeft className="size-3.5" aria-hidden="true" /> Leads
      </Link>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-page-title font-semibold tracking-[-0.01em]">{data.full_name}</h1>
            <StageBadge stage={data.stage} />
            {data.priority ? <PriorityBadge priority={data.priority} /> : null}
            <LeadScore score={data.score} status={data.qualification_status} />
          </div>
          <p className="mt-1 text-table text-ink-muted">
            {data.company_name ?? "Individual"} · Source: {SOURCE_LABELS[data.source]} · Created {formatDate(data.created_at)}
          </p>
          {data.next_action ? (
            <p className="mt-2 flex items-center gap-2 text-table text-ink-secondary">
              <span className="font-medium text-ink-label">Next step:</span>
              <NextActionBadge action={data.next_action} />
            </p>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          {data.email ? (
            <Button variant="secondary" asChild>
              <Link href={`/inbox?lead=${data.id}`}>
                <Mail aria-hidden="true" /> Conversation
              </Link>
            </Button>
          ) : null}
          {perms.can_edit ? (
            <Button variant="secondary" onClick={() => setScheduling(true)}>
              <CalendarClock aria-hidden="true" /> Schedule
            </Button>
          ) : null}
          {perms.can_edit ? (
            <Button variant="secondary" onClick={() => setEditing(true)}>
              <Pencil aria-hidden="true" /> Edit
            </Button>
          ) : null}
          {perms.can_archive || perms.can_delete ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="secondary" size="icon" aria-label="More actions">
                  <MoreHorizontal aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end">
                {perms.can_archive ? (
                  data.archived_at ? (
                    <DropdownMenuItem onSelect={() => archive.mutate(false)}>
                      <Archive aria-hidden="true" /> Restore lead
                    </DropdownMenuItem>
                  ) : (
                    <DropdownMenuItem onSelect={() => setConfirm("archive")}>
                      <Archive aria-hidden="true" /> Archive lead
                    </DropdownMenuItem>
                  )
                ) : null}
                {perms.can_delete ? (
                  <>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem destructive onSelect={() => setConfirm("delete")}>
                      <Trash2 aria-hidden="true" /> Delete permanently
                    </DropdownMenuItem>
                  </>
                ) : null}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
        </div>
      </div>

      {data.archived_at ? (
        <Banner tone="slate">
          Archived {formatRelative(data.archived_at).toLowerCase()}. It’s hidden from lists until restored; a new inquiry
          from this person restores it automatically.
        </Banner>
      ) : null}
      {data.possible_duplicate_of ? (
        <Banner tone="amber">
          Possible duplicate of{" "}
          <Link href={`/leads/${data.possible_duplicate_of.id}`} className="font-semibold underline">
            {data.possible_duplicate_of.full_name}
          </Link>{" "}
          — they share a phone number. Check both before contacting.
        </Banner>
      ) : null}

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex min-w-0 flex-col gap-5">
          <SummaryCard lead={data} onEdit={perms.can_edit ? () => setEditing(true) : undefined} />
          <QualificationCard leadId={leadId} />
          <Card className="p-0">
            <Tabs value={tab} onValueChange={setTab}>
              <TabsList className="px-5">
                <TabsTrigger value="overview">Overview</TabsTrigger>
                <TabsTrigger value="activity">Activity</TabsTrigger>
                <TabsTrigger value="inquiries">Inquiries · {data.inquiry_count}</TabsTrigger>
                <TabsTrigger value="notes">Notes · {data.note_count}</TabsTrigger>
                <TabsTrigger value="meetings">Meetings</TabsTrigger>
              </TabsList>
              <div className="p-5">
                <TabsContent value="overview">
                  <ActivityTimeline leadId={leadId} limit={5} onShowAll={() => setTab("activity")} />
                </TabsContent>
                <TabsContent value="activity">
                  <ActivityTimeline leadId={leadId} withFilter />
                </TabsContent>
                <TabsContent value="inquiries">
                  <InquiryList leadId={leadId} />
                </TabsContent>
                <TabsContent value="notes">
                  <NotesPanel leadId={leadId} />
                </TabsContent>
                <TabsContent value="meetings">
                  <LeadMeetings leadId={leadId} />
                </TabsContent>
              </div>
            </Tabs>
          </Card>
        </div>
        <SidePanel lead={data} busy={update.isPending} onUpdate={(body) => update.mutate(body)} onAddNote={() => setTab("notes")} />
      </div>

      <LeadFormDrawer open={editing} onOpenChange={setEditing} lead={data} />
      <ScheduleDialog
        open={scheduling}
        onOpenChange={setScheduling}
        lead={{ id: data.id, full_name: data.full_name }}
        onSaved={() => setTab("meetings")}
      />
      <ConfirmDialog
        open={confirm === "archive"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title={`Archive ${data.full_name}?`}
        description="The lead leaves every list but keeps its history. You can restore it any time."
        confirmLabel="Archive lead"
        loading={archive.isPending}
        onConfirm={() => archive.mutate(true)}
      />
      <ConfirmDialog
        open={confirm === "delete"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title={`Delete ${data.full_name} permanently?`}
        description="This removes the lead with all its inquiries, timeline and notes. It cannot be undone. Archive instead if you may need it later."
        confirmLabel="Delete permanently"
        loading={remove.isPending}
        onConfirm={() => remove.mutate()}
      />
    </>
  );
}

function Banner({ tone, children }: { tone: "amber" | "slate"; children: React.ReactNode }) {
  return (
    <div
      role="status"
      className={cn(
        "mb-4 flex items-start gap-2 rounded-control border px-3 py-2.5 text-table",
        tone === "amber" ? "border-warning-border bg-warning-bg text-warning-ink" : "border-border bg-subtle text-ink-secondary",
      )}
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <p>{children}</p>
    </div>
  );
}

function SummaryCard({ lead, onEdit }: { lead: LeadDetail; onEdit?: () => void }) {
  const rows: [string, React.ReactNode][] = [
    ["Email", lead.email ? <a href={`mailto:${lead.email}`} className="text-primary hover:underline">{lead.email}</a> : "—"],
    ["Phone", lead.phone ? <a href={`tel:${lead.phone.replace(/\s/g, "")}`} className="text-primary hover:underline">{lead.phone}</a> : "—"],
    ["Company", lead.company_name ?? "— (individual)"],
    ["Location", lead.location ?? "—"],
    [
      "Budget",
      lead.budget_amount !== null
        ? `${lead.budget_currency === "PKR" ? formatPkrFull(lead.budget_amount) : `${lead.budget_currency} ${lead.budget_amount.toLocaleString("en-US")}`}${lead.budget_text && /[a-z]/i.test(lead.budget_text) ? ` (“${lead.budget_text}”)` : ""}`
        : lead.budget_text ?? "—",
    ],
    ["Interested in", lead.interest ?? "—"],
    ["Timeline", lead.timeline_text ?? "—"],
    ["Requirements", lead.requirements ?? "—"],
    ["Lead owner", lead.owner?.full_name ?? "Unassigned"],
    ["Last contacted", lead.last_contacted_at ? formatDateTime(lead.last_contacted_at) : "Not yet"],
  ];
  return (
    <Card>
      <CardHeader
        title="Lead summary"
        action={
          onEdit ? (
            <button type="button" onClick={onEdit} className="cursor-pointer text-table font-medium text-primary hover:text-primary-hover">
              Edit details
            </button>
          ) : undefined
        }
      />
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
        {rows.map(([label, value]) => (
          <div key={label} className={cn(label === "Requirements" && "sm:col-span-2")}>
            <dt className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">{label}</dt>
            <dd className="mt-0.5 whitespace-pre-line break-words text-body">{value}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}

const ACTIVITY_FILTERS = ["All", "Stage", "Inquiries", "Notes", "Changes"] as const;
type ActivityFilter = (typeof ACTIVITY_FILTERS)[number];

function matchesFilter(activity: Activity, filter: ActivityFilter): boolean {
  switch (filter) {
    case "Stage":
      return activity.type === "stage_changed";
    case "Inquiries":
      return activity.type === "lead_created" || activity.type === "inquiry_attached";
    case "Notes":
      return activity.type === "note_added";
    case "Changes":
      return !["stage_changed", "lead_created", "inquiry_attached", "note_added"].includes(activity.type);
    default:
      return true;
  }
}

function activityIcon(activity: Activity) {
  if (activity.actor_type === "ai") return Bot;
  if (activity.type === "note_added") return StickyNote;
  if (activity.type === "lead_created" || activity.type === "inquiry_attached") return Inbox;
  if (activity.type === "stage_changed") return FileText;
  return User;
}

function ActivityTimeline({
  leadId,
  limit,
  withFilter = false,
  onShowAll,
}: {
  leadId: string;
  limit?: number;
  withFilter?: boolean;
  onShowAll?: () => void;
}) {
  const activities = useQuery({ queryKey: ["leads", "activities", leadId], queryFn: () => getActivities(leadId) });
  const [filter, setFilter] = useState<ActivityFilter>("All");
  if (activities.isPending) return <Skeleton className="h-40 w-full" />;
  if (activities.isError) return <FormAlert error={activities.error} />;
  const items = activities.data.filter((a) => matchesFilter(a, filter));
  const shown = limit ? items.slice(0, limit) : items;

  return (
    <div>
      {withFilter ? (
        <div className="mb-4">
          <Segmented options={ACTIVITY_FILTERS} value={filter} onChange={setFilter} label="Filter activity" />
        </div>
      ) : (
        <Eyebrow className="mb-3">Recent activity</Eyebrow>
      )}
      {shown.length === 0 ? (
        <p className="text-table text-ink-muted">Nothing here yet.</p>
      ) : (
        <ol className="relative flex flex-col gap-4 border-l border-border pl-5">
          {shown.map((activity) => {
            const Icon = activityIcon(activity);
            const excerpt = typeof activity.details.excerpt === "string" ? activity.details.excerpt : null;
            return (
              <li key={activity.id} className="relative">
                <span className="absolute -left-[31px] flex size-5 items-center justify-center rounded-full border border-border bg-surface text-ink-muted">
                  <Icon className="size-3" aria-hidden="true" />
                </span>
                <p className="text-body font-medium">{activity.summary}</p>
                <p className="text-table text-ink-muted">
                  <time dateTime={activity.created_at}>{formatDateTime(activity.created_at)}</time>
                  {activity.actor_name ? ` · ${activity.actor_name}` : activity.actor_type === "customer" ? " · customer" : ""}
                </p>
                {excerpt ? <p className="mt-1 text-table italic text-ink-secondary">“{excerpt}”</p> : null}
              </li>
            );
          })}
        </ol>
      )}
      {limit && items.length > limit && onShowAll ? (
        <button type="button" onClick={onShowAll} className="mt-4 cursor-pointer text-table font-medium text-primary hover:text-primary-hover">
          Show all activity ({items.length})
        </button>
      ) : null}
    </div>
  );
}

function InquiryList({ leadId }: { leadId: string }) {
  const inquiries = useQuery({ queryKey: ["leads", "inquiries", leadId], queryFn: () => getInquiries(leadId) });
  if (inquiries.isPending) return <Skeleton className="h-40 w-full" />;
  if (inquiries.isError) return <FormAlert error={inquiries.error} />;
  return (
    <ul className="flex flex-col gap-4">
      {inquiries.data.map((inquiry) => (
        <li key={inquiry.id} className="rounded-control border border-border p-4">
          <div className="mb-2 flex flex-wrap items-center gap-2 text-table">
            <span className="font-semibold tabular">{inquiry.reference_code}</span>
            <Badge tone="slate" dot={false}>
              {SOURCE_LABELS[inquiry.source]}
            </Badge>
            <span className="text-ink-muted">{formatDateTime(inquiry.created_at)}</span>
            {inquiry.matched_by !== "none" ? (
              <Badge tone="blue" dot={false}>
                Matched by {inquiry.matched_by}
              </Badge>
            ) : null}
          </div>
          {inquiry.message ? <p className="whitespace-pre-line text-body">{inquiry.message}</p> : null}
          <dl className="mt-3 grid gap-x-4 gap-y-1 text-table text-ink-secondary sm:grid-cols-2">
            {(
              [
                ["Name", inquiry.full_name],
                ["Email", inquiry.email],
                ["Phone", inquiry.phone],
                ["Company", inquiry.company_name],
                ["Interested in", inquiry.interest],
                ["Budget", inquiry.budget_text],
                ["Location", inquiry.location],
                ["Timeline", inquiry.timeline_text],
              ] as const
            )
              .filter(([, value]) => value)
              .map(([label, value]) => (
                <div key={label}>
                  <dt className="inline text-ink-muted">{label}: </dt>
                  <dd className="inline">{value}</dd>
                </div>
              ))}
          </dl>
          <p className="mt-2 text-label text-ink-muted">
            {inquiry.consent ? "Agreed to be contacted about this inquiry." : "Added by a team member."} Stored exactly as received.
          </p>
        </li>
      ))}
    </ul>
  );
}

function NotesPanel({ leadId }: { leadId: string }) {
  const queryClient = useQueryClient();
  const notes = useQuery({ queryKey: ["leads", "notes", leadId], queryFn: () => getNotes(leadId) });
  const [draft, setDraft] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editText, setEditText] = useState("");
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["leads", "notes", leadId] });
    void queryClient.invalidateQueries({ queryKey: ["leads", "detail", leadId] });
    void queryClient.invalidateQueries({ queryKey: ["leads", "activities", leadId] });
  };
  const add = useMutation({
    mutationFn: () => addNote(leadId, draft.trim()),
    onSuccess: () => {
      setDraft("");
      refresh();
    },
    onError: (error) => toast.error(error.message),
  });
  const save = useMutation({
    mutationFn: (args: { id: string; body: string }) => editNote(leadId, args.id, args.body),
    onSuccess: () => {
      setEditingId(null);
      refresh();
    },
    onError: (error) => toast.error(error.message),
  });
  const remove = useMutation({
    mutationFn: (id: string) => deleteNote(leadId, id),
    onSuccess: refresh,
    onError: (error) => toast.error(error.message),
  });

  return (
    <div className="flex flex-col gap-4">
      <form
        className="flex flex-col gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          if (draft.trim()) add.mutate();
        }}
      >
        <label htmlFor="new-note" className="sr-only">
          New note
        </label>
        <Textarea id="new-note" placeholder="Write a note for your team…" maxLength={5000} value={draft} onChange={(e) => setDraft(e.target.value)} />
        <div className="flex justify-end">
          <Button type="submit" size="sm" disabled={!draft.trim()} loading={add.isPending}>
            Add note
          </Button>
        </div>
      </form>
      {notes.isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : notes.isError ? (
        <FormAlert error={notes.error} />
      ) : notes.data.length === 0 ? (
        <p className="text-table text-ink-muted">No notes yet. Notes are visible to everyone who can open this lead.</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {notes.data.map((note) => (
            <li key={note.id} className="rounded-control border border-border p-3">
              <div className="mb-1.5 flex items-center gap-2 text-table">
                <Avatar name={note.author_name ?? "Former member"} size="xs" />
                <span className="font-medium">{note.author_name ?? "Former member"}</span>
                <span className="text-ink-muted">· {formatRelative(note.created_at).toLowerCase()}</span>
                {note.updated_at !== note.created_at ? <span className="text-ink-muted">(edited)</span> : null}
                {note.can_edit && editingId !== note.id ? (
                  <span className="ml-auto flex gap-1">
                    <Button variant="ghost" size="sm" onClick={() => { setEditingId(note.id); setEditText(note.body); }}>
                      Edit
                    </Button>
                    <Button variant="ghost" size="sm" onClick={() => remove.mutate(note.id)} loading={remove.isPending && remove.variables === note.id}>
                      Delete
                    </Button>
                  </span>
                ) : null}
              </div>
              {editingId === note.id ? (
                <div className="flex flex-col gap-2">
                  <Textarea aria-label="Edit note" value={editText} onChange={(e) => setEditText(e.target.value)} />
                  <div className="flex justify-end gap-2">
                    <Button variant="secondary" size="sm" onClick={() => setEditingId(null)}>
                      Cancel
                    </Button>
                    <Button size="sm" disabled={!editText.trim()} loading={save.isPending} onClick={() => save.mutate({ id: note.id, body: editText.trim() })}>
                      Save
                    </Button>
                  </div>
                </div>
              ) : (
                <p className="whitespace-pre-line text-body">{note.body}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function toLocalInput(iso: string | null): string {
  if (!iso) return "";
  const date = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function SidePanel({
  lead,
  busy,
  onUpdate,
  onAddNote,
}: {
  lead: LeadDetail;
  busy: boolean;
  onUpdate: (body: LeadUpdate) => void;
  onAddNote: () => void;
}) {
  const directory = useDirectory();
  const perms = lead.permissions;
  const [lostStage, setLostStage] = useState<Stage | null>(null);
  const [reopenTo, setReopenTo] = useState<Stage | null>(null);
  const [followUp, setFollowUp] = useState(toLocalInput(lead.next_follow_up_at));
  const [followUpNote, setFollowUpNote] = useState(lead.next_follow_up_note ?? "");
  const [dealValue, setDealValue] = useState(lead.deal_value !== null ? String(lead.deal_value) : "");

  useEffect(() => {
    setFollowUp(toLocalInput(lead.next_follow_up_at));
    setFollowUpNote(lead.next_follow_up_note ?? "");
    setDealValue(lead.deal_value !== null ? String(lead.deal_value) : "");
  }, [lead.next_follow_up_at, lead.next_follow_up_note, lead.deal_value]);

  const terminal = lead.stage.kind !== "open";
  const followUpChanged =
    followUp !== toLocalInput(lead.next_follow_up_at) || followUpNote !== (lead.next_follow_up_note ?? "");
  const parsedDeal = dealValue.trim() === "" ? null : Number(dealValue.replace(/,/g, ""));
  const dealChanged = parsedDeal !== lead.deal_value && (parsedDeal === null || Number.isFinite(parsedDeal));

  function chooseStage(stageId: string) {
    const target = lead.pipeline.stages.find((s) => s.id === stageId);
    if (!target || target.id === lead.stage.id) return;
    if (terminal && target.kind !== "open") {
      toast.error(`Can’t move ${lead.stage.name} → ${target.name}. Reopen the deal to an open stage first.`);
    } else if (terminal) setReopenTo(target);
    else if (target.kind === "lost") setLostStage(target);
    else onUpdate({ stage_id: target.id });
  }

  return (
    <Card className="flex flex-col gap-5 lg:sticky lg:top-6">
      <section>
        <Eyebrow className="mb-1.5">Assigned salesperson</Eyebrow>
        {perms.can_assign ? (
          <NativeSelect
            aria-label="Assigned salesperson"
            disabled={busy}
            value={lead.owner?.membership_id ?? ""}
            onChange={(e) => onUpdate({ owner_membership_id: e.target.value || null })}
          >
            <option value="">Unassigned</option>
            {directory.data?.map((member) => (
              <option key={member.membership_id} value={member.membership_id}>
                {member.full_name}
              </option>
            ))}
          </NativeSelect>
        ) : (
          <p className="flex items-center gap-2 text-body">
            {lead.owner ? <Avatar name={lead.owner.full_name} size="xs" /> : null}
            {lead.owner?.full_name ?? "Unassigned"}
          </p>
        )}
      </section>
      <section>
        <Eyebrow className="mb-1.5">Pipeline stage</Eyebrow>
        {perms.can_move_stage ? (
          <NativeSelect aria-label="Pipeline stage" disabled={busy} value={lead.stage.id} onChange={(e) => chooseStage(e.target.value)}>
            {lead.pipeline.stages.map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stage.name}
              </option>
            ))}
          </NativeSelect>
        ) : (
          <StageBadge stage={lead.stage} />
        )}
        {lead.lost_reason ? (
          <p className="mt-1.5 text-table text-ink-muted">
            Lost reason: {lead.lost_reason}
            {lead.lost_details ? ` · ${lead.lost_details}` : ""}
          </p>
        ) : null}
      </section>
      <section>
        <Eyebrow className="mb-1.5">Priority</Eyebrow>
        {perms.can_edit ? (
          <Segmented<string>
            label="Priority"
            options={["Low", "Medium", "High"]}
            value={lead.priority ? PRIORITY_LABELS[lead.priority] : ""}
            onChange={(label) => onUpdate({ priority: label.toLowerCase() as Priority })}
          />
        ) : (
          <PriorityBadge priority={lead.priority} />
        )}
        {!lead.priority ? <p className="mt-1.5 text-label text-ink-muted">Set by AI qualification, or choose one.</p> : null}
      </section>
      <section>
        <Eyebrow className="mb-1.5">Deal value ({lead.budget_currency})</Eyebrow>
        {perms.can_edit ? (
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              if (dealChanged) onUpdate({ deal_value: parsedDeal });
            }}
          >
            <Input aria-label="Deal value" inputMode="numeric" value={dealValue} onChange={(e) => setDealValue(e.target.value)} />
            <Button type="submit" variant="secondary" size="md" disabled={!dealChanged || busy}>
              Save
            </Button>
          </form>
        ) : (
          <p className="text-body">{lead.deal_value !== null ? formatPkrFull(lead.deal_value) : "—"}</p>
        )}
      </section>
      <section>
        <Eyebrow className="mb-1.5 flex items-center gap-1.5">
          <CalendarClock className="size-3.5" aria-hidden="true" /> Next follow-up
        </Eyebrow>
        {perms.can_edit ? (
          <form
            className="flex flex-col gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              onUpdate({
                next_follow_up_at: followUp ? new Date(followUp).toISOString() : null,
                next_follow_up_note: followUpNote.trim() || null,
              });
            }}
          >
            <Input type="datetime-local" aria-label="Next follow-up date and time" value={followUp} onChange={(e) => setFollowUp(e.target.value)} />
            <Input aria-label="Follow-up note" placeholder="What to do, e.g. Confirm preferred area" maxLength={200} value={followUpNote} onChange={(e) => setFollowUpNote(e.target.value)} />
            {followUpChanged ? (
              <Button type="submit" size="sm" variant="secondary" disabled={busy}>
                Save follow-up
              </Button>
            ) : null}
          </form>
        ) : lead.next_follow_up_at ? (
          <p className="text-body">
            {formatDateTime(lead.next_follow_up_at)}
            {lead.next_follow_up_note ? <span className="block text-table text-ink-muted">{lead.next_follow_up_note}</span> : null}
          </p>
        ) : (
          <p className="text-table text-ink-muted">None scheduled</p>
        )}
      </section>
      <section>
        <Eyebrow className="mb-1.5">Quick actions</Eyebrow>
        <Button variant="secondary" size="sm" onClick={onAddNote}>
          <StickyNote aria-hidden="true" /> Add note
        </Button>
      </section>

      <LostReasonDialog
        stage={lostStage}
        loading={busy}
        onCancel={() => setLostStage(null)}
        onConfirm={(reason, details) => {
          if (lostStage) onUpdate({ stage_id: lostStage.id, lost_reason: reason, lost_details: details, reopen: terminal });
          setLostStage(null);
        }}
      />
      <ConfirmDialog
        open={reopenTo !== null}
        onOpenChange={(open) => !open && setReopenTo(null)}
        title="Reopen this lead?"
        description={`It is ${lead.stage.name}. Reopening moves it to ${reopenTo?.name ?? ""} and records it in the timeline.`}
        confirmLabel={`Reopen to ${reopenTo?.name ?? ""}`}
        destructive={false}
        loading={busy}
        onConfirm={() => {
          if (reopenTo) onUpdate({ stage_id: reopenTo.id, reopen: true });
          setReopenTo(null);
        }}
      />
    </Card>
  );
}
