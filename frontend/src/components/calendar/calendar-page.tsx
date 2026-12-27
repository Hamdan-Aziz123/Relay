"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CalendarPlus, ChevronLeft, ChevronRight, Download } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/form-controls";
import { Segmented } from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { useDirectory } from "@/hooks/use-workspace-data";
import { addDays, dayKey, formatDay, formatTime, hhmm, minutesOfDay, startOfMonthGrid, startOfWeek, toMinutes, zonedToIso } from "@/lib/tz";
import { cn } from "@/lib/utils";
import {
  exportIcsUrl,
  getCalendarSettings,
  listMeetings,
  MEETING_STATUS_LABELS,
  MEETING_TYPE_LABELS,
  MEETING_TYPE_STYLES,
  type Meeting,
  type MeetingType,
} from "@/services/calendar";

import { MeetingDrawer } from "./meeting-drawer";
import { ScheduleDialog } from "./schedule-dialog";

type View = "Month" | "Week" | "Day" | "Agenda";
const HOUR_PX = 48;

/** Calendar board: Month / Week / Day / Agenda, filters, side lists, .ics export. */
export function CalendarPage() {
  const router = useRouter();
  const params = useSearchParams();
  const { can, scope } = useCurrentUser();
  const managesAll = scope("meetings.manage") === "all";
  const settings = useQuery({ queryKey: ["calendar", "settings"], queryFn: getCalendarSettings });
  const directory = useDirectory();
  const tz = settings.data?.timezone ?? "Asia/Karachi";
  const today = dayKey(new Date(), tz);

  const [view, setView] = useState<View>("Week");
  const [anchor, setAnchor] = useState(today);
  const [hostId, setHostId] = useState("");
  const [type, setType] = useState("");
  const [scheduling, setScheduling] = useState<{ day: string; time: string } | null | undefined>(undefined);
  const openMeeting = params.get("meeting");

  // "New → New meeting" in the header (or the M shortcut) opens the dialog through ?new=1.
  useEffect(() => {
    if (params.get("new") === "1" && can("meetings.manage")) {
      setScheduling(null);
      router.replace("/calendar");
    }
  }, [params, router, can]);

  const range = useMemo(() => {
    if (view === "Month") {
      const start = startOfMonthGrid(anchor);
      return { start, days: 42 };
    }
    if (view === "Week") return { start: startOfWeek(anchor), days: 7 };
    if (view === "Day") return { start: anchor, days: 1 };
    return { start: anchor, days: 30 };
  }, [view, anchor]);
  const days = useMemo(() => Array.from({ length: range.days }, (_, i) => addDays(range.start, i)), [range]);
  const from = zonedToIso(range.start, "00:00", tz);
  const to = zonedToIso(addDays(range.start, range.days), "00:00", tz);

  const meetings = useQuery({
    queryKey: ["calendar", "meetings", from, to, hostId, type],
    queryFn: () => listMeetings({ from, to, host_id: hostId || undefined, type: type || undefined }),
    placeholderData: keepPreviousData,
    enabled: settings.isSuccess,
  });
  const upcoming = useQuery({
    queryKey: ["calendar", "upcoming", hostId],
    queryFn: () =>
      listMeetings({
        from: new Date(Date.now() - 86_400_000).toISOString(),
        to: new Date(Date.now() + 30 * 86_400_000).toISOString(),
        host_id: hostId || undefined,
      }),
    enabled: settings.isSuccess,
  });

  const byDay = useMemo(() => {
    const map = new Map<string, Meeting[]>();
    for (const m of meetings.data ?? []) {
      const key = dayKey(m.starts_at, tz);
      map.set(key, [...(map.get(key) ?? []), m]);
    }
    return map;
  }, [meetings.data, tz]);

  const step = (direction: 1 | -1) => {
    if (view === "Month") {
      const [y, mo] = anchor.split("-").map(Number) as [number, number];
      const date = new Date(Date.UTC(y, mo - 1 + direction, 1));
      setAnchor(`${date.getUTCFullYear()}-${String(date.getUTCMonth() + 1).padStart(2, "0")}-01`);
    } else setAnchor(addDays(anchor, direction * (view === "Week" ? 7 : view === "Day" ? 1 : 30)));
  };
  const title =
    view === "Month"
      ? formatDay(anchor, { month: "long", year: "numeric" })
      : view === "Day"
        ? formatDay(anchor, { weekday: "long", day: "numeric", month: "long", year: "numeric" })
        : `${formatDay(days[0]!, { day: "numeric", month: "short" })} – ${formatDay(days.at(-1)!, { day: "numeric", month: "short", year: "numeric" })}`;

  const workStart = settings.data ? toMinutes(settings.data.work_start.slice(0, 5)) : 9 * 60;
  const workEnd = settings.data ? toMinutes(settings.data.work_end.slice(0, 5)) : 19 * 60;
  const selectMeeting = (id: string | null) => router.replace(id ? `/calendar?meeting=${id}` : "/calendar", { scroll: false });

  const pending = (upcoming.data ?? []).filter((m) => m.status === "pending");
  const rescheduled = (upcoming.data ?? []).filter((m) => m.status === "rescheduled").slice(0, 5);
  const todays = (upcoming.data ?? []).filter((m) => dayKey(m.starts_at, tz) === today);

  return (
    <>
      <PageHeader
        title="Calendar"
        description="Meetings, site visits and calls with your leads."
        actions={
          <>
            <Button variant="secondary" asChild>
              <a href={exportIcsUrl(from, to, hostId || undefined)} download>
                <Download aria-hidden="true" /> Export .ics
              </a>
            </Button>
            {can("meetings.manage") ? (
              <Button onClick={() => setScheduling(null)}>
                <CalendarPlus aria-hidden="true" /> Schedule meeting
              </Button>
            ) : null}
          </>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button variant="secondary" size="sm" onClick={() => setAnchor(today)}>
          Today
        </Button>
        <Button variant="ghost" size="sm" aria-label="Previous" onClick={() => step(-1)}>
          <ChevronLeft aria-hidden="true" />
        </Button>
        <Button variant="ghost" size="sm" aria-label="Next" onClick={() => step(1)}>
          <ChevronRight aria-hidden="true" />
        </Button>
        <h2 className="text-card-title font-semibold">{title}</h2>
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {managesAll ? (
            <NativeSelect aria-label="Salesperson" className="w-44" value={hostId} onChange={(e) => setHostId(e.target.value)}>
              <option value="">Everyone</option>
              {directory.data?.map((m) => (
                <option key={m.membership_id} value={m.membership_id}>
                  {m.full_name}
                </option>
              ))}
            </NativeSelect>
          ) : null}
          <NativeSelect aria-label="Meeting type" className="w-40" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All types</option>
            {(Object.keys(MEETING_TYPE_LABELS) as MeetingType[]).map((key) => (
              <option key={key} value={key}>
                {MEETING_TYPE_LABELS[key]}
              </option>
            ))}
          </NativeSelect>
          <Segmented options={["Month", "Week", "Day", "Agenda"] as const} value={view} onChange={setView} label="View" />
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_280px]">
        <Card className="overflow-x-auto p-0">
          {meetings.isError ? (
            <FormAlert error={meetings.error} className="m-4" />
          ) : settings.isPending || meetings.isPending ? (
            <Skeleton className="m-4 h-[60vh]" />
          ) : view === "Month" ? (
            <MonthGrid days={days} anchor={anchor} today={today} byDay={byDay} tz={tz} onOpen={selectMeeting} onDay={(d) => { setAnchor(d); setView("Day"); }} />
          ) : view === "Agenda" ? (
            <Agenda days={days} byDay={byDay} tz={tz} onOpen={selectMeeting} />
          ) : (
            <TimeGrid
              days={days}
              today={today}
              byDay={byDay}
              tz={tz}
              workStart={workStart}
              workEnd={workEnd}
              workDays={settings.data?.work_days ?? [1, 2, 3, 4, 5, 6]}
              onOpen={selectMeeting}
              onSlot={can("meetings.manage") ? (day, time) => setScheduling({ day, time }) : undefined}
            />
          )}
        </Card>

        <aside className="flex flex-col gap-4">
          <SideList title="Today" empty="Nothing scheduled today." meetings={todays} tz={tz} onOpen={selectMeeting} />
          <SideList title="Pending confirmation" empty="No meetings waiting for confirmation." meetings={pending} tz={tz} onOpen={selectMeeting} showDay />
          <SideList title="Recently rescheduled" empty="No recent changes." meetings={rescheduled} tz={tz} onOpen={selectMeeting} showDay />
        </aside>
      </div>

      <ScheduleDialog open={scheduling !== undefined} onOpenChange={(open) => !open && setScheduling(undefined)} initial={scheduling ?? null} />
      <MeetingDrawer meetingId={openMeeting} timeZone={tz} onClose={() => selectMeeting(null)} />
    </>
  );
}

function Chip({ meeting, tz, onOpen, compact = false }: { meeting: Meeting; tz: string; onOpen: (id: string) => void; compact?: boolean }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(meeting.id)}
      className={cn(
        "w-full cursor-pointer truncate rounded-badge border-l-[3px] px-1.5 py-0.5 text-left text-label text-ink hover:brightness-95",
        MEETING_TYPE_STYLES[meeting.type],
        meeting.status === "pending" && "border-dashed",
      )}
      title={`${meeting.title} · ${MEETING_STATUS_LABELS[meeting.status]}`}
    >
      {!compact ? <span className="font-semibold">{formatTime(meeting.starts_at, tz)} </span> : null}
      {meeting.title}
    </button>
  );
}

function MonthGrid({
  days,
  anchor,
  today,
  byDay,
  tz,
  onOpen,
  onDay,
}: {
  days: string[];
  anchor: string;
  today: string;
  byDay: Map<string, Meeting[]>;
  tz: string;
  onOpen: (id: string) => void;
  onDay: (day: string) => void;
}) {
  const month = anchor.slice(0, 7);
  return (
    <div className="min-w-[720px]">
      <div className="grid grid-cols-7 border-b border-border text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => (
          <div key={d} className="px-2 py-2">
            {d}
          </div>
        ))}
      </div>
      <div className="grid grid-cols-7">
        {days.map((day) => {
          const items = byDay.get(day) ?? [];
          return (
            <div key={day} className={cn("min-h-28 border-b border-r border-border p-1.5", day.slice(0, 7) !== month && "bg-canvas text-ink-muted")}>
              <button
                type="button"
                onClick={() => onDay(day)}
                className={cn("mb-1 flex size-6 cursor-pointer items-center justify-center rounded-full text-label", day === today ? "bg-primary-fill font-semibold text-white" : "hover:bg-subtle")}
              >
                {Number(day.slice(8))}
              </button>
              <div className="flex flex-col gap-0.5">
                {items.slice(0, 3).map((m) => (
                  <Chip key={m.id} meeting={m} tz={tz} onOpen={onOpen} />
                ))}
                {items.length > 3 ? (
                  <button type="button" className="cursor-pointer text-left text-label text-primary" onClick={() => onDay(day)}>
                    +{items.length - 3} more
                  </button>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function TimeGrid({
  days,
  today,
  byDay,
  tz,
  workStart,
  workEnd,
  workDays,
  onOpen,
  onSlot,
}: {
  days: string[];
  today: string;
  byDay: Map<string, Meeting[]>;
  tz: string;
  workStart: number;
  workEnd: number;
  workDays: number[];
  onOpen: (id: string) => void;
  onSlot?: (day: string, time: string) => void;
}) {
  const gridStart = Math.min(8 * 60, Math.floor(workStart / 60) * 60);
  const gridEnd = Math.max(20 * 60, Math.ceil(workEnd / 60) * 60);
  const hours = Array.from({ length: (gridEnd - gridStart) / 60 }, (_, i) => gridStart + i * 60);
  return (
    <div className={cn(days.length > 1 && "min-w-[760px]")}>
      <div className="grid border-b border-border" style={{ gridTemplateColumns: `56px repeat(${days.length}, minmax(0, 1fr))` }}>
        <div />
        {days.map((day) => (
          <div key={day} className={cn("px-2 py-2 text-center text-table", day === today && "font-semibold text-primary")}>
            {formatDay(day)}
          </div>
        ))}
      </div>
      <div className="grid" style={{ gridTemplateColumns: `56px repeat(${days.length}, minmax(0, 1fr))` }}>
        <div className="relative">
          {hours.map((h) => (
            <div key={h} style={{ height: HOUR_PX }} className="pr-2 text-right text-label text-ink-muted">
              {hhmm(h)}
            </div>
          ))}
        </div>
        {days.map((day) => {
          const weekday = ((new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7) + 1;
          const working = workDays.includes(weekday);
          return (
            <div key={day} className="relative border-l border-border" style={{ height: hours.length * HOUR_PX }}>
              {hours.map((h) => (
                <button
                  key={h}
                  type="button"
                  aria-label={onSlot ? `Schedule on ${formatDay(day)} at ${hhmm(h)}` : undefined}
                  disabled={!onSlot}
                  onClick={() => onSlot?.(day, hhmm(h))}
                  style={{ height: HOUR_PX }}
                  className={cn(
                    "block w-full border-b border-border/60",
                    working && h >= workStart && h < workEnd ? "bg-surface" : "bg-canvas",
                    onSlot && "cursor-pointer hover:bg-hover",
                  )}
                />
              ))}
              {(byDay.get(day) ?? []).map((m) => {
                const start = minutesOfDay(m.starts_at, tz);
                const end = Math.max(start + 20, minutesOfDay(m.ends_at, tz) || 24 * 60);
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => onOpen(m.id)}
                    className={cn(
                      "absolute left-1 right-1 cursor-pointer overflow-hidden rounded-control border-l-[3px] px-1.5 py-1 text-left text-label shadow-card",
                      MEETING_TYPE_STYLES[m.type],
                      m.status === "pending" && "border-dashed",
                    )}
                    style={{ top: ((start - gridStart) / 60) * HOUR_PX, height: ((end - start) / 60) * HOUR_PX - 2 }}
                  >
                    <span className="block truncate font-semibold text-ink">{m.title}</span>
                    <span className="block truncate text-ink-secondary">
                      {formatTime(m.starts_at, tz)} · {m.host.full_name}
                    </span>
                  </button>
                );
              })}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Agenda({ days, byDay, tz, onOpen }: { days: string[]; byDay: Map<string, Meeting[]>; tz: string; onOpen: (id: string) => void }) {
  const withMeetings = days.filter((d) => byDay.get(d)?.length);
  if (!withMeetings.length) return <p className="p-6 text-center text-table text-ink-muted">No meetings in the next 30 days.</p>;
  return (
    <ol className="divide-y divide-border">
      {withMeetings.map((day) => (
        <li key={day} className="flex gap-4 px-5 py-3">
          <p className="w-28 shrink-0 text-table font-semibold">{formatDay(day)}</p>
          <ul className="flex flex-1 flex-col gap-2">
            {byDay.get(day)!.map((m) => (
              <li key={m.id}>
                <button type="button" onClick={() => onOpen(m.id)} className="flex w-full cursor-pointer items-center gap-3 rounded-control px-2 py-1 text-left text-table hover:bg-subtle">
                  <span className="w-20 shrink-0 tabular text-ink-secondary">{formatTime(m.starts_at, tz)}</span>
                  <span className="min-w-0 flex-1 truncate font-medium">{m.title}</span>
                  <span className="text-label text-ink-muted">{MEETING_TYPE_LABELS[m.type]} · {m.host.full_name}</span>
                  {m.status !== "confirmed" ? <span className="text-label text-warning-ink">{MEETING_STATUS_LABELS[m.status]}</span> : null}
                </button>
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ol>
  );
}

function SideList({
  title,
  empty,
  meetings,
  tz,
  onOpen,
  showDay = false,
}: {
  title: string;
  empty: string;
  meetings: Meeting[];
  tz: string;
  onOpen: (id: string) => void;
  showDay?: boolean;
}) {
  return (
    <Card>
      <h3 className="mb-2 text-card-title font-semibold">
        {title} {meetings.length ? <span className="text-ink-muted">· {meetings.length}</span> : null}
      </h3>
      {meetings.length === 0 ? (
        <p className="text-table text-ink-muted">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-1.5">
          {meetings.map((m) => (
            <li key={m.id}>
              <button type="button" onClick={() => onOpen(m.id)} className="w-full cursor-pointer rounded-control px-2 py-1.5 text-left text-table hover:bg-subtle">
                <span className="block truncate font-medium">{m.title}</span>
                <span className="text-label text-ink-muted">
                  {showDay ? `${formatDay(dayKey(m.starts_at, tz))}, ` : ""}
                  {formatTime(m.starts_at, tz)} · {m.host.full_name}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
