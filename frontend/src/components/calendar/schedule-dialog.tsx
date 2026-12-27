"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CalendarClock } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import { Dialog, DialogContent } from "@/components/ui/overlays";
import { Checkbox } from "@/components/ui/toggles";
import { useCurrentUser } from "@/hooks/use-current-user";
import { useDirectory } from "@/hooks/use-workspace-data";
import { addDays, dayKey, formatTime, hhmm, minutesOfDay, toMinutes, zonedToIso } from "@/lib/tz";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import {
  createMeeting,
  getAvailability,
  getCalendarSettings,
  MEETING_TYPE_LABELS,
  updateMeeting,
  type Availability,
  type Meeting,
  type MeetingType,
} from "@/services/calendar";
import { listLeads } from "@/services/leads";

const DURATIONS = [30, 45, 60, 90, 120];

interface LeadChoice {
  id: string;
  full_name: string;
}

/**
 * "Schedule meeting" overlay (Overlays board): live availability strip, conflict
 * message with a suggested time, and reschedule mode for an existing meeting.
 */
export function ScheduleDialog({
  open,
  onOpenChange,
  lead,
  initial,
  meeting,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  lead?: LeadChoice | null;
  initial?: { day: string; time: string } | null;
  meeting?: Meeting | null;
  onSaved?: (meeting: Meeting) => void;
}) {
  const queryClient = useQueryClient();
  const { me, scope } = useCurrentUser();
  const managesAll = scope("meetings.manage") === "all";
  const settings = useQuery({ queryKey: ["calendar", "settings"], queryFn: getCalendarSettings, enabled: open });
  const directory = useDirectory();
  const tz = settings.data?.timezone ?? "Asia/Karachi";

  const [chosenLead, setChosenLead] = useState<LeadChoice | null>(lead ?? null);
  const [leadSearch, setLeadSearch] = useState("");
  const [title, setTitle] = useState("");
  const [type, setType] = useState<MeetingType>("site_visit");
  const [hostId, setHostId] = useState<string>("");
  const [day, setDay] = useState("");
  const [time, setTime] = useState("");
  const [duration, setDuration] = useState(60);
  const [location, setLocation] = useState("");
  const [description, setDescription] = useState("");
  const [needsConfirmation, setNeedsConfirmation] = useState(false);
  const [outside, setOutside] = useState(false);
  const [conflict, setConflict] = useState<{ message: string; suggested?: string } | null>(null);

  // Fill the form each time the dialog opens.
  useEffect(() => {
    if (!open) return;
    const tzNow = tz;
    setConflict(null);
    if (meeting) {
      setChosenLead(meeting.lead ? { id: meeting.lead.id, full_name: meeting.lead.full_name } : null);
      setTitle(meeting.title);
      setType(meeting.type);
      setHostId(meeting.host.membership_id);
      setDay(dayKey(meeting.starts_at, tzNow));
      setTime(hhmm(minutesOfDay(meeting.starts_at, tzNow)));
      setDuration(Math.round((new Date(meeting.ends_at).getTime() - new Date(meeting.starts_at).getTime()) / 60000));
      setLocation(meeting.location ?? "");
      setDescription(meeting.description ?? "");
    } else {
      setChosenLead(lead ?? null);
      setTitle(lead ? `Site visit with ${lead.full_name}` : "");
      setType("site_visit");
      setHostId(me?.membership_id ?? "");
      setDay(initial?.day ?? addDays(dayKey(new Date(), tzNow), 1));
      setTime(initial?.time ?? "");
      setLocation("");
      setDescription("");
      setNeedsConfirmation(false);
    }
    setOutside(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, meeting?.id]);

  useEffect(() => {
    if (open && !meeting && settings.data) setDuration(settings.data.default_duration_minutes);
  }, [open, meeting, settings.data]);

  const availability = useQuery({
    queryKey: ["calendar", "availability", hostId, day, duration],
    queryFn: () => getAvailability({ date: day, host_id: hostId || undefined, duration }),
    enabled: open && Boolean(day),
  });

  const q = useDeferredValue(leadSearch.trim());
  const leadResults = useQuery({
    queryKey: ["leads", "schedule-search", q],
    queryFn: () => listLeads({ view: "all", q, sort: "last_activity_at", order: "desc", page: 1, page_size: 10 }),
    enabled: open && !lead && !meeting && q.length >= 2,
  });

  const workStart = settings.data ? toMinutes(settings.data.work_start.slice(0, 5)) : 9 * 60;
  const workEnd = settings.data ? toMinutes(settings.data.work_end.slice(0, 5)) : 19 * 60;
  const timeOptions = useMemo(() => {
    const options: string[] = [];
    const from = outside ? 6 * 60 : workStart;
    const to = outside ? 22 * 60 : workEnd - 15;
    for (let m = from; m <= to; m += 15) options.push(hhmm(m));
    return options;
  }, [outside, workStart, workEnd]);

  const save = useMutation({
    mutationFn: async () => {
      const startsAt = zonedToIso(day, time, tz);
      const endsAt = new Date(new Date(startsAt).getTime() + duration * 60000).toISOString();
      if (meeting) {
        return updateMeeting(meeting.id, {
          sequence: meeting.sequence,
          title: title.trim(),
          type,
          starts_at: startsAt,
          ends_at: endsAt,
          host_membership_id: hostId || undefined,
          location: location.trim(),
          description: description.trim(),
          allow_outside_hours: outside,
        });
      }
      return createMeeting({
        title: title.trim(),
        type,
        starts_at: startsAt,
        ends_at: endsAt,
        lead_id: chosenLead?.id ?? null,
        host_membership_id: hostId || null,
        location: location.trim() || null,
        description: description.trim() || null,
        needs_confirmation: needsConfirmation,
        allow_outside_hours: outside,
      });
    },
    onSuccess: (saved) => {
      toast.success(meeting ? "Meeting rescheduled" : "Meeting scheduled");
      void queryClient.invalidateQueries({ queryKey: ["calendar"] });
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
      onSaved?.(saved);
      onOpenChange(false);
    },
    onError: (error) => {
      if (error instanceof ApiError && error.code === "MEETING_CONFLICT") {
        setConflict({ message: error.message, suggested: error.fields.suggested_start });
        void availability.refetch();
        return;
      }
      setConflict(null);
      toast.error(error.message);
    },
  });

  const applySuggestion = (iso: string) => {
    setDay(dayKey(iso, tz));
    setTime(hhmm(minutesOfDay(iso, tz)));
    setConflict(null);
  };

  const canSave = title.trim() && day && time && !save.isPending;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        title={meeting ? "Reschedule meeting" : "Schedule meeting"}
        description={`Times are in ${tz}. Double bookings are blocked automatically.`}
        className="max-h-[92vh] max-w-2xl overflow-y-auto"
      >
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (canSave) save.mutate();
          }}
        >
          {!meeting && !lead ? (
            <div className="text-table font-medium">
              Lead <span className="font-normal text-ink-muted">(optional: leave empty for an internal meeting)</span>
              {chosenLead ? (
                <div className="mt-1.5 flex items-center gap-2 rounded-control border border-border px-3 py-2">
                  {chosenLead.full_name}
                  <button type="button" className="ml-auto cursor-pointer text-label text-primary" onClick={() => setChosenLead(null)}>
                    Change
                  </button>
                </div>
              ) : (
                <>
                  <Input className="mt-1.5" aria-label="Search leads" placeholder="Type a name or email…" value={leadSearch} onChange={(e) => setLeadSearch(e.target.value)} />
                  {leadResults.data?.items.length ? (
                    <ul className="mt-1 max-h-40 overflow-y-auto rounded-control border border-border">
                      {leadResults.data.items.map((item) => (
                        <li key={item.id}>
                          <button
                            type="button"
                            className="w-full cursor-pointer px-3 py-2 text-left font-normal hover:bg-subtle"
                            onClick={() => {
                              setChosenLead({ id: item.id, full_name: item.full_name });
                              if (!title) setTitle(`Site visit with ${item.full_name}`);
                            }}
                          >
                            {item.full_name} <span className="text-ink-muted">{item.email ?? ""}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </>
              )}
            </div>
          ) : chosenLead ? (
            <p className="text-table">
              Lead: <span className="font-medium">{chosenLead.full_name}</span>
            </p>
          ) : null}

          <div className="grid gap-3 sm:grid-cols-[1fr_180px]">
            <label className="block text-table font-medium">
              Title
              <Input className="mt-1.5" maxLength={160} value={title} onChange={(e) => setTitle(e.target.value)} required />
            </label>
            <label className="block text-table font-medium">
              Type
              <NativeSelect className="mt-1.5" value={type} onChange={(e) => setType(e.target.value as MeetingType)}>
                {(Object.keys(MEETING_TYPE_LABELS) as MeetingType[]).map((key) => (
                  <option key={key} value={key}>
                    {MEETING_TYPE_LABELS[key]}
                  </option>
                ))}
              </NativeSelect>
            </label>
          </div>

          <div className="grid gap-3 sm:grid-cols-4">
            {managesAll ? (
              <label className="block text-table font-medium sm:col-span-4">
                Host
                <NativeSelect className="mt-1.5" value={hostId} onChange={(e) => setHostId(e.target.value)}>
                  {directory.data?.map((m) => (
                    <option key={m.membership_id} value={m.membership_id}>
                      {m.full_name}
                      {m.membership_id === me?.membership_id ? " (you)" : ""}
                    </option>
                  ))}
                </NativeSelect>
              </label>
            ) : null}
            <label className="block text-table font-medium sm:col-span-2">
              Date
              <Input className="mt-1.5" type="date" value={day} onChange={(e) => setDay(e.target.value)} required />
            </label>
            <label className="block text-table font-medium">
              Start
              <NativeSelect className="mt-1.5" value={time} onChange={(e) => setTime(e.target.value)} required>
                <option value="" disabled>
                  Pick
                </option>
                {time && !timeOptions.includes(time) ? <option value={time}>{time}</option> : null}
                {timeOptions.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </NativeSelect>
            </label>
            <label className="block text-table font-medium">
              Length
              <NativeSelect className="mt-1.5" value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
                {[...new Set([...DURATIONS, duration])].sort((a, b) => a - b).map((d) => (
                  <option key={d} value={d}>
                    {d < 60 ? `${d} min` : `${d / 60} h`}
                  </option>
                ))}
              </NativeSelect>
            </label>
          </div>

          <AvailabilityStrip
            loading={availability.isFetching}
            data={availability.data}
            tz={tz}
            selected={time}
            onPick={(iso) => applySuggestion(iso)}
          />

          {conflict ? (
            <div role="alert" className="rounded-control border border-danger-border bg-danger-bg px-3 py-2.5 text-table text-danger-ink">
              <p className="flex items-start gap-2">
                <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
                {conflict.message}
              </p>
              {conflict.suggested ? (
                <Button type="button" size="sm" variant="secondary" className="mt-2" onClick={() => applySuggestion(conflict.suggested!)}>
                  Use {formatTime(conflict.suggested, tz)}
                  {dayKey(conflict.suggested, tz) !== day ? ` on ${dayKey(conflict.suggested, tz)}` : ""} instead
                </Button>
              ) : null}
            </div>
          ) : null}

          <label className="block text-table font-medium">
            Location
            <Input className="mt-1.5" maxLength={300} placeholder="e.g. DHA Phase 5, Lahore · or a phone/video link" value={location} onChange={(e) => setLocation(e.target.value)} />
          </label>
          <label className="block text-table font-medium">
            Notes
            <Textarea className="mt-1.5" rows={2} maxLength={5000} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <div className="flex flex-wrap gap-4">
            {!meeting ? (
              <label className="flex cursor-pointer items-center gap-2 text-table">
                <Checkbox checked={needsConfirmation} onCheckedChange={(v) => setNeedsConfirmation(v === true)} />
                Waiting for the customer to confirm
              </label>
            ) : null}
            {managesAll ? (
              <label className="flex cursor-pointer items-center gap-2 text-table">
                <Checkbox checked={outside} onCheckedChange={(v) => setOutside(v === true)} />
                Allow outside working hours
              </label>
            ) : null}
          </div>
          <div className="mt-2 flex justify-end gap-2">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending} disabled={!canSave}>
              <CalendarClock aria-hidden="true" /> {meeting ? "Reschedule" : "Schedule"}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function AvailabilityStrip({
  loading,
  data,
  tz,
  selected,
  onPick,
}: {
  loading: boolean;
  data: Availability | undefined;
  tz: string;
  selected: string;
  onPick: (iso: string) => void;
}) {
  if (!data) return <p className="text-label text-ink-muted">{loading ? "Checking availability…" : ""}</p>;
  if (!data.working) {
    return <p className="rounded-control bg-subtle px-3 py-2 text-table text-ink-secondary">{data.host.full_name} doesn’t work on this day.</p>;
  }
  return (
    <div className="rounded-control border border-border p-3">
      <p className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
        {data.host.full_name}’s availability {loading ? "· updating…" : ""}
      </p>
      {data.busy.length ? (
        <p className="mt-1 text-table text-ink-secondary">
          Busy:{" "}
          {data.busy
            .map((b) => `${formatTime(b.starts_at, tz)}–${formatTime(b.ends_at, tz)}${b.title ? ` (${b.title})` : ""}`)
            .join(" · ")}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap gap-1.5">
        {data.free.length === 0 ? (
          <span className="text-table text-ink-muted">No free slots left on this day.</span>
        ) : (
          data.free.map((slot) => {
            const value = hhmm(minutesOfDay(slot.starts_at, tz));
            return (
              <button
                key={slot.starts_at}
                type="button"
                onClick={() => onPick(slot.starts_at)}
                className={cn(
                  "cursor-pointer rounded-full border px-2.5 py-1 text-label font-medium",
                  value === selected ? "border-primary-fill bg-primary-fill text-white" : "border-border text-ink-secondary hover:bg-subtle",
                )}
              >
                {formatTime(slot.starts_at, tz)}
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
