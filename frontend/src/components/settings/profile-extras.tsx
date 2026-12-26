"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ImageUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { Switch } from "@/components/ui/toggles";
import { ME_QUERY_KEY } from "@/hooks/use-current-user";
import type { Me } from "@/services/auth";
import {
  CATEGORY_LABELS,
  getNotificationPrefs,
  setNotificationPrefs,
  type NotificationCategory,
  type NotificationPrefs,
} from "@/services/notifications";
import { imageProblem, removeAvatar, uploadAvatar } from "@/services/organization-admin";

/** Profile photo: PNG / JPEG / WebP, up to 512 KB. */
export function AvatarUpload({ me }: { me: Me }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const apply = (next: Me) => queryClient.setQueryData(ME_QUERY_KEY, next);
  const upload = useMutation({
    mutationFn: uploadAvatar,
    onSuccess: (next) => {
      apply(next);
      toast.success("Photo updated");
    },
    onError: (error) => toast.error(error.message),
  });
  const remove = useMutation({ mutationFn: removeAvatar, onSuccess: apply });
  return (
    <div className="flex items-center gap-3">
      <Avatar name={me.user.full_name} src={me.user.avatar_url} size="lg" />
      <input
        ref={input}
        type="file"
        accept="image/png,image/jpeg,image/webp"
        className="sr-only"
        aria-label="Choose a profile photo"
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (!file) return;
          const problem = imageProblem(file);
          if (problem) toast.error(problem);
          else upload.mutate(file);
        }}
      />
      <Button type="button" variant="secondary" size="sm" loading={upload.isPending} onClick={() => input.current?.click()}>
        <ImageUp aria-hidden="true" /> Upload photo
      </Button>
      {me.user.avatar_url ? (
        <Button type="button" variant="ghost" size="sm" loading={remove.isPending} onClick={() => remove.mutate()}>
          Remove
        </Button>
      ) : (
        <span className="text-label text-ink-muted">PNG, JPEG or WebP, up to 512 KB.</span>
      )}
    </div>
  );
}

const ORDER: NotificationCategory[] = ["assignments", "leads", "meetings", "approvals", "failures", "automation"];

/** Which notifications you get, and the daily summary email (Profile board). */
export function NotificationPreferences() {
  const queryClient = useQueryClient();
  const prefs = useQuery({ queryKey: ["notification-prefs"], queryFn: getNotificationPrefs });
  const [draft, setDraft] = useState<NotificationPrefs | null>(null);
  useEffect(() => {
    if (prefs.data) setDraft(prefs.data);
  }, [prefs.data]);
  const save = useMutation({
    mutationFn: setNotificationPrefs,
    onSuccess: (next) => {
      queryClient.setQueryData(["notification-prefs"], next);
      toast.success("Notification settings saved");
    },
  });
  const dirty = JSON.stringify(draft) !== JSON.stringify(prefs.data);

  return (
    <Card id="notifications">
      <CardHeader title="Notifications" description="Choose what appears in the bell. These settings are only for you, in this organization." />
      {!draft ? (
        <Skeleton className="h-40" />
      ) : (
        <div className="flex flex-col gap-3">
          {ORDER.map((category) => (
            <label key={category} className="flex items-center justify-between gap-4 text-table">
              <span>
                <span className="block font-medium">{CATEGORY_LABELS[category].label}</span>
                <span className="block text-label text-ink-muted">{CATEGORY_LABELS[category].help}</span>
              </span>
              <Switch
                checked={!draft.muted.includes(category)}
                onCheckedChange={(on) =>
                  setDraft({
                    ...draft,
                    muted: on ? draft.muted.filter((c) => c !== category) : [...draft.muted, category],
                  })
                }
              />
            </label>
          ))}
          <label className="flex items-center justify-between gap-4 border-t border-border pt-3 text-table">
            <span>
              <span className="block font-medium">Daily summary email</span>
              <span className="block text-label text-ink-muted">
                After 09:00 (organization time), one email with your unread notifications. In development it goes to Mailpit.
              </span>
            </span>
            <Switch checked={draft.email_digest} onCheckedChange={(on) => setDraft({ ...draft, email_digest: on })} />
          </label>
          {save.error ? <FormAlert error={save.error} /> : null}
          <div className="flex justify-end">
            <Button disabled={!dirty} loading={save.isPending} onClick={() => save.mutate(draft)}>
              Save notification settings
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}
