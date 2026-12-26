"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form-controls";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { Checkbox, Switch } from "@/components/ui/toggles";
import { getCalendarSettings, updateCalendarSettings, type CalendarSettings } from "@/services/calendar";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** Integrations board: internal calendar settings + other calendars "Coming later". */
export function CalendarSettingsCard({ canEdit }: { canEdit: boolean }) {
  const queryClient = useQueryClient();
  const settings = useQuery({ queryKey: ["calendar", "settings"], queryFn: getCalendarSettings });
  const [draft, setDraft] = useState<CalendarSettings | null>(null);
  useEffect(() => {
    if (settings.data) setDraft(settings.data);
  }, [settings.data]);
  const save = useMutation({
    mutationFn: (d: CalendarSettings) =>
      updateCalendarSettings({
        work_days: d.work_days,
        work_start: d.work_start.slice(0, 5),
        work_end: d.work_end.slice(0, 5),
        buffer_minutes: d.buffer_minutes,
        default_duration_minutes: d.default_duration_minutes,
        customer_reminder_hours: d.customer_reminder_hours,
        host_reminder_minutes: d.host_reminder_minutes,
        send_customer_emails: d.send_customer_emails,
      }),
    onSuccess: (next) => {
      queryClient.setQueryData(["calendar", "settings"], next);
      void queryClient.invalidateQueries({ queryKey: ["calendar"] });
      toast.success("Calendar settings saved");
    },
    onError: (error) => toast.error(error.message),
  });

  if (settings.isError) return <FormAlert error={settings.error} />;
  if (!draft) return <Skeleton className="h-64" />;
  const set = <K extends keyof CalendarSettings>(key: K, value: CalendarSettings[K]) => setDraft({ ...draft, [key]: value });
  const dirty = JSON.stringify(draft) !== JSON.stringify(settings.data);

  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title="Calendar"
        description={`Relay’s own calendar. Times use your organization’s time zone (${draft.timezone}).`}
        action={<CalendarDays className="size-5 text-ink-muted" aria-hidden="true" />}
      />
      <fieldset disabled={!canEdit} className="grid gap-4 md:grid-cols-2">
        <div>
          <p className="text-table font-medium">Working days</p>
          <div className="mt-2 flex flex-wrap gap-3">
            {DAYS.map((label, index) => {
              const day = index + 1;
              return (
                <label key={label} className="flex cursor-pointer items-center gap-1.5 text-table">
                  <Checkbox
                    checked={draft.work_days.includes(day)}
                    onCheckedChange={(v) =>
                      set("work_days", v === true ? [...draft.work_days, day].sort() : draft.work_days.filter((d) => d !== day))
                    }
                  />
                  {label}
                </label>
              );
            })}
          </div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <label className="block text-table font-medium">
            From
            <Input className="mt-1.5" type="time" step={900} value={draft.work_start.slice(0, 5)} onChange={(e) => set("work_start", e.target.value)} />
          </label>
          <label className="block text-table font-medium">
            To
            <Input className="mt-1.5" type="time" step={900} value={draft.work_end.slice(0, 5)} onChange={(e) => set("work_end", e.target.value)} />
          </label>
        </div>
        <NumberField label="Buffer between meetings (minutes)" value={draft.buffer_minutes} min={0} max={120} onChange={(v) => set("buffer_minutes", v)} />
        <NumberField label="Default meeting length (minutes)" value={draft.default_duration_minutes} min={15} max={480} onChange={(v) => set("default_duration_minutes", v)} />
        <NumberField label="Email reminder to customer (hours before, 0 = off)" value={draft.customer_reminder_hours} min={0} max={168} onChange={(v) => set("customer_reminder_hours", v)} />
        <NumberField label="In-app reminder to host (minutes before, 0 = off)" value={draft.host_reminder_minutes} min={0} max={1440} onChange={(v) => set("host_reminder_minutes", v)} />
        <label className="flex items-center justify-between gap-4 text-table font-medium md:col-span-2">
          <span>
            Email customers about their meetings
            <span className="block text-label font-normal text-ink-muted">
              Confirmations, new times, cancellations and reminders. Written by Relay’s templates, not AI. In development they go to Mailpit.
            </span>
          </span>
          <Switch checked={draft.send_customer_emails} onCheckedChange={(v) => set("send_customer_emails", v)} />
        </label>
      </fieldset>
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border pt-4">
        {draft.providers.map((p) => (
          <Badge key={p.key} tone={p.status === "active" ? "green" : "slate"}>
            {p.name}: {p.status === "active" ? "Active" : "Coming later"}
          </Badge>
        ))}
        {canEdit ? (
          <Button className="ml-auto" disabled={!dirty || draft.work_days.length === 0} loading={save.isPending} onClick={() => save.mutate(draft)}>
            Save calendar settings
          </Button>
        ) : null}
      </div>
    </Card>
  );
}

function NumberField({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (v: number) => void }) {
  return (
    <label className="block text-table font-medium">
      {label}
      <Input className="mt-1.5 tabular" type="number" min={min} max={max} value={value} onChange={(e) => onChange(Number(e.target.value))} />
    </label>
  );
}
