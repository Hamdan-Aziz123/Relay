"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/surfaces";
import { dayKey, formatDay, formatTime } from "@/lib/tz";
import { getCalendarSettings, listMeetings, MEETING_STATUS_LABELS, MEETING_TYPE_LABELS } from "@/services/calendar";

/** Meetings tab on the lead page: the last 90 days and the next year. */
export function LeadMeetings({ leadId }: { leadId: string }) {
  const settings = useQuery({ queryKey: ["calendar", "settings"], queryFn: getCalendarSettings });
  const tz = settings.data?.timezone ?? "Asia/Karachi";
  const meetings = useQuery({
    queryKey: ["calendar", "lead", leadId],
    queryFn: async () => {
      const now = Date.now();
      const past = await listMeetings({
        lead_id: leadId,
        from: new Date(now - 90 * 86_400_000).toISOString(),
        to: new Date(now).toISOString(),
      });
      const future = await listMeetings({
        lead_id: leadId,
        from: new Date(now).toISOString(),
        to: new Date(now + 99 * 86_400_000).toISOString(),
      });
      const seen = new Set<string>();
      return [...future, ...past.reverse()].filter((m) => (seen.has(m.id) ? false : (seen.add(m.id), true)));
    },
  });
  if (meetings.isPending) return <Skeleton className="h-24" />;
  if (meetings.isError) return <FormAlert error={meetings.error} />;
  if (!meetings.data.length) return <p className="text-table text-ink-muted">No meetings yet. Use Schedule to book a site visit or call.</p>;
  return (
    <ul className="flex flex-col divide-y divide-border">
      {meetings.data.map((m) => (
        <li key={m.id} className="flex flex-wrap items-center gap-3 py-2.5 text-table">
          <span className="w-36 shrink-0 font-medium">
            {formatDay(dayKey(m.starts_at, tz))}, {formatTime(m.starts_at, tz)}
          </span>
          <Link href={`/calendar?meeting=${m.id}`} className="min-w-0 flex-1 truncate text-primary hover:underline">
            {m.title}
          </Link>
          <span className="text-ink-muted">{MEETING_TYPE_LABELS[m.type]} · {m.host.full_name}</span>
          <Badge tone={m.status === "cancelled" ? "red" : m.status === "pending" ? "amber" : "slate"}>{MEETING_STATUS_LABELS[m.status]}</Badge>
        </li>
      ))}
    </ul>
  );
}
