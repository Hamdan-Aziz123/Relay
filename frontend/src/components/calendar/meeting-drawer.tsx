"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarCheck, CalendarX, Download, MapPin, User } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form-controls";
import { Dialog, SheetContent } from "@/components/ui/overlays";
import { Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { formatDay, dayKey, formatTime } from "@/lib/tz";
import {
  cancelMeeting,
  getMeeting,
  MEETING_STATUS_LABELS,
  MEETING_TYPE_LABELS,
  meetingIcsUrl,
  updateMeeting,
  type Meeting,
} from "@/services/calendar";

import { ScheduleDialog } from "./schedule-dialog";

const ACTIONS: Record<string, string> = {
  created: "Scheduled",
  rescheduled: "Rescheduled",
  cancelled: "Cancelled",
  confirmed: "Confirmed",
  completed: "Marked as completed",
  edited: "Edited",
};

/** Meeting drawer (Meeting board): details, reminders, history and actions. */
export function MeetingDrawer({
  meetingId,
  timeZone,
  onClose,
}: {
  meetingId: string | null;
  timeZone: string;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const [rescheduling, setRescheduling] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  const detail = useQuery({
    queryKey: ["calendar", "meeting", meetingId],
    queryFn: () => getMeeting(meetingId!),
    enabled: Boolean(meetingId),
  });
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["calendar"] });
    void queryClient.invalidateQueries({ queryKey: ["leads"] });
  };
  const setStatus = useMutation({
    mutationFn: (m: { meeting: Meeting; status: "confirmed" | "completed" }) =>
      updateMeeting(m.meeting.id, { sequence: m.meeting.sequence, status: m.status }),
    onSuccess: (_d, m) => {
      toast.success(m.status === "confirmed" ? "Meeting confirmed" : "Marked as completed");
      refresh();
    },
    onError: (error) => toast.error(error.message),
  });
  const cancel = useMutation({
    mutationFn: () => cancelMeeting(meetingId!, reason.trim()),
    onSuccess: () => {
      toast.success("Meeting cancelled");
      setCancelling(false);
      setReason("");
      refresh();
    },
    onError: (error) => toast.error(error.message),
  });

  const m = detail.data;
  const started = m ? new Date(m.starts_at).getTime() <= Date.now() : false;
  const active = m ? m.status !== "cancelled" && m.status !== "completed" : false;

  return (
    <>
      <Dialog open={Boolean(meetingId) && !rescheduling} onOpenChange={(open) => !open && onClose()}>
        <SheetContent title={m?.title ?? "Meeting"} description={m ? MEETING_TYPE_LABELS[m.type] : undefined}>
          <div className="flex-1 overflow-y-auto px-6 py-5">
            {detail.isPending ? (
              <Skeleton className="h-60" />
            ) : detail.isError ? (
              <FormAlert error={detail.error} />
            ) : m ? (
              <div className="flex flex-col gap-5 text-table">
                <div className="flex flex-wrap gap-2">
                  <Badge tone={m.status === "cancelled" ? "red" : m.status === "pending" ? "amber" : m.status === "completed" ? "slate" : "green"}>
                    {MEETING_STATUS_LABELS[m.status]}
                  </Badge>
                  {m.outside_hours ? <Badge tone="amber">Outside working hours</Badge> : null}
                </div>
                <div>
                  <p className="text-body font-semibold">{formatDay(dayKey(m.starts_at, timeZone), { weekday: "long", day: "numeric", month: "long", year: "numeric" })}</p>
                  <p className="text-ink-secondary">
                    {formatTime(m.starts_at, timeZone)} – {formatTime(m.ends_at, timeZone)} ({timeZone})
                  </p>
                </div>
                <dl className="flex flex-col gap-2">
                  {m.lead ? (
                    <div className="flex items-center gap-2">
                      <User className="size-4 text-ink-muted" aria-hidden="true" />
                      <Link href={`/leads/${m.lead.id}`} className="text-primary hover:underline">
                        {m.lead.full_name}
                      </Link>
                      <span className="text-ink-muted">{m.lead.phone ?? m.lead.email ?? ""}</span>
                    </div>
                  ) : null}
                  {m.location ? (
                    <div className="flex items-center gap-2">
                      <MapPin className="size-4 text-ink-muted" aria-hidden="true" /> {m.location}
                    </div>
                  ) : null}
                  <div className="text-ink-secondary">Host: {m.host.full_name}</div>
                </dl>
                {m.description ? <p className="whitespace-pre-wrap rounded-control bg-canvas p-3">{m.description}</p> : null}
                {m.cancel_reason ? <p className="text-danger-ink">Cancelled: {m.cancel_reason}</p> : null}

                {m.reminders.length ? (
                  <section>
                    <h3 className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">Reminders</h3>
                    <ul className="mt-1 flex flex-col gap-1">
                      {m.reminders.map((r) => (
                        <li key={`${r.kind}-${r.send_at}`} className="flex justify-between">
                          <span>{r.kind === "customer_email" ? "Email to customer" : "In-app reminder to host"}</span>
                          <span className="text-ink-muted">
                            {r.status === "sent" ? "Sent" : `${formatDay(dayKey(r.send_at, timeZone))}, ${formatTime(r.send_at, timeZone)}`}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </section>
                ) : null}

                <section>
                  <h3 className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">History</h3>
                  <ol className="mt-1 flex flex-col gap-1">
                    {m.history.map((h) => (
                      <li key={h.created_at + h.action} className="flex justify-between gap-3">
                        <span>
                          {ACTIONS[h.action] ?? h.action}
                          {h.actor ? ` by ${h.actor.full_name}` : ""}
                        </span>
                        <span className="shrink-0 text-ink-muted">{formatRelative(h.created_at)}</span>
                      </li>
                    ))}
                  </ol>
                </section>

                {cancelling ? (
                  <div className="rounded-control border border-border p-3">
                    <Input aria-label="Reason for cancelling" placeholder="Reason (the customer won’t see it)" maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
                    <div className="mt-2 flex gap-2">
                      <Button variant="destructive-outline" size="sm" loading={cancel.isPending} disabled={!reason.trim()} onClick={() => cancel.mutate()}>
                        Cancel meeting
                      </Button>
                      <Button variant="ghost" size="sm" onClick={() => setCancelling(false)}>
                        Keep it
                      </Button>
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
          {m ? (
            <div className="flex flex-wrap gap-2 border-t border-border px-6 py-4">
              {m.can_edit && m.status === "pending" ? (
                <Button size="sm" onClick={() => setStatus.mutate({ meeting: m, status: "confirmed" })}>
                  <CalendarCheck aria-hidden="true" /> Confirm
                </Button>
              ) : null}
              {m.can_edit && active ? (
                <Button size="sm" variant="secondary" onClick={() => setRescheduling(true)}>
                  Reschedule
                </Button>
              ) : null}
              {m.can_edit && active && started ? (
                <Button size="sm" variant="secondary" onClick={() => setStatus.mutate({ meeting: m, status: "completed" })}>
                  Mark completed
                </Button>
              ) : null}
              {m.can_edit && active && !cancelling ? (
                <Button size="sm" variant="ghost" onClick={() => setCancelling(true)}>
                  <CalendarX aria-hidden="true" /> Cancel
                </Button>
              ) : null}
              <Button size="sm" variant="ghost" className="ml-auto" asChild>
                <a href={meetingIcsUrl(m.id)} download>
                  <Download aria-hidden="true" /> .ics
                </a>
              </Button>
            </div>
          ) : null}
        </SheetContent>
      </Dialog>
      <ScheduleDialog
        open={rescheduling}
        onOpenChange={(open) => {
          setRescheduling(open);
          if (!open) void detail.refetch();
        }}
        meeting={m ?? null}
      />
    </>
  );
}
