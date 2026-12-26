"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Monitor } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { PasswordChecklist } from "@/components/auth/password-checklist";
import { PasswordInput } from "@/components/auth/password-input";
import { SettingsPage } from "@/components/settings/settings-page";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { FormAlert, fieldError } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect } from "@/components/ui/form-controls";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { useApplyMe, useCurrentUser } from "@/hooks/use-current-user";
import { formatDateTime, formatRelative } from "@/lib/dates";
import { describeDevice } from "@/lib/devices";
import { allTimezones, timezoneLabel } from "@/lib/organization-options";
import { passwordIsValid } from "@/lib/password-policy";
import { changePassword, listSessions, revokeSession, updateProfile, type SessionRow } from "@/services/auth";

/**
 * Profile board, Phase 2 parts: personal details, password, signed-in devices.
 * Photo upload and notification preferences come in Phase 9.
 */
export default function ProfilePage() {
  return (
    <SettingsPage title="Your profile" description="Personal details, password and signed-in devices.">
      <div className="flex max-w-3xl flex-col gap-5">
        <PersonalInformation />
        <PasswordCard />
        <SessionsCard />
      </div>
    </SettingsPage>
  );
}

function PersonalInformation() {
  const { me } = useCurrentUser();
  const applyMe = useApplyMe();
  const timezones = useMemo(() => allTimezones(), []);
  const [form, setForm] = useState({ full_name: "", timezone: "Asia/Karachi", email_signature: "" });

  useEffect(() => {
    if (me) {
      setForm({
        full_name: me.user.full_name,
        timezone: me.user.timezone,
        email_signature: me.user.email_signature ?? "",
      });
    }
  }, [me]);

  const mutation = useMutation({
    mutationFn: updateProfile,
    onSuccess: (next) => {
      applyMe(next);
      toast.success("Profile saved");
    },
  });
  if (!me) return null;

  const original = { full_name: me.user.full_name, timezone: me.user.timezone, email_signature: me.user.email_signature ?? "" };
  const dirty = JSON.stringify(form) !== JSON.stringify(original);

  return (
    <Card>
      <CardHeader title="Personal information" description="How you appear to your team and customers." />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (!form.full_name.trim() || !dirty) return;
          mutation.mutate({
            full_name: form.full_name.trim(),
            timezone: form.timezone,
            email_signature: form.email_signature.trim() || null,
          });
        }}
      >
        <FormAlert error={mutation.error} />
        <div className="flex items-center gap-3">
          <Avatar name={me.user.full_name} size="lg" />
          <p className="text-table text-ink-muted">Profile photos arrive in a later phase.</p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field id="profile-name" label="Full name" required error={!form.full_name.trim() ? "Enter your name." : undefined}>
            {(props) => (
              <Input {...props} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            )}
          </Field>
          <Field id="profile-email" label="Email" hint="Used to sign in.">
            {(props) => <Input {...props} value={me.user.email} readOnly className="bg-canvas" />}
          </Field>
          <div>
            <p className="mb-1.5 text-table font-medium text-ink-label">Role</p>
            <p className="text-body">{me.role?.name ?? "—"}</p>
          </div>
          <div>
            <p className="mb-1.5 text-table font-medium text-ink-label">Organization</p>
            <p className="text-body">{me.organization?.name ?? "—"}</p>
          </div>
          <Field id="profile-timezone" label="Time zone" error={fieldError(mutation.error, "timezone")}>
            {(props) => (
              <NativeSelect {...props} value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })}>
                {timezones.map((zone) => (
                  <option key={zone} value={zone}>
                    {timezoneLabel(zone)}
                  </option>
                ))}
              </NativeSelect>
            )}
          </Field>
          <Field id="profile-signature" label="Email signature" hint="Added to emails you send (Phase 6).">
            {(props) => (
              <Input
                {...props}
                maxLength={300}
                value={form.email_signature}
                onChange={(e) => setForm({ ...form, email_signature: e.target.value })}
              />
            )}
          </Field>
        </div>
        <div className="flex justify-end gap-2">
          <Button variant="secondary" disabled={!dirty || mutation.isPending} onClick={() => setForm(original)}>
            Cancel
          </Button>
          <Button type="submit" disabled={!dirty || !form.full_name.trim()} loading={mutation.isPending}>
            {mutation.isPending ? "Saving…" : "Save profile"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function PasswordCard() {
  const { me } = useCurrentUser();
  const queryClient = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const mutation = useMutation({
    mutationFn: changePassword,
    onSuccess: () => {
      setCurrent("");
      setNext("");
      setConfirm("");
      void queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
      toast.success("Password updated. Your other devices were signed out.");
    },
  });
  const email = me?.user.email ?? "";
  const valid = current.length > 0 && passwordIsValid(next, email) && next === confirm;

  return (
    <Card>
      <CardHeader title="Password" description="Use at least 12 characters with a number and a symbol." />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (valid && !mutation.isPending) mutation.mutate({ current_password: current, new_password: next });
        }}
      >
        <FormAlert error={mutation.error && !fieldError(mutation.error, "current_password") ? mutation.error : null} />
        <Field id="current-password" label="Current password" error={fieldError(mutation.error, "current_password")}>
          {(props) => (
            <PasswordInput {...props} autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
          )}
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <Field id="new-password" label="New password">
              {(props) => (
                <PasswordInput {...props} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
              )}
            </Field>
            {next ? <PasswordChecklist password={next} email={email} /> : null}
          </div>
          <Field
            id="confirm-password"
            label="Confirm new password"
            error={confirm && confirm !== next ? "Passwords don’t match" : undefined}
          >
            {(props) => (
              <PasswordInput {...props} autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
            )}
          </Field>
        </div>
        <div className="flex justify-end">
          <Button type="submit" disabled={!valid} loading={mutation.isPending}>
            {mutation.isPending ? "Updating…" : "Update password"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

function SessionsCard() {
  const queryClient = useQueryClient();
  const sessions = useQuery({ queryKey: ["auth", "sessions"], queryFn: listSessions });
  const [confirming, setConfirming] = useState<SessionRow | null>(null);
  const revoke = useMutation({
    mutationFn: revokeSession,
    onSuccess: (_data, id) => {
      setConfirming(null);
      if (sessions.data?.find((s) => s.id === id)?.current) {
        queryClient.clear();
        window.location.assign("/login?reason=signed-out");
        return;
      }
      void queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
      toast.success("Device signed out");
    },
    onError: (error) => toast.error(error.message),
  });

  return (
    <Card>
      <CardHeader title="Signed-in devices" description="Sign out anywhere you don’t recognise." />
      {sessions.isError ? <FormAlert error={sessions.error} /> : null}
      {sessions.isPending ? (
        <Skeleton className="h-14 w-full" />
      ) : (
        <ul className="flex flex-col divide-y divide-border">
          {sessions.data?.map((session) => (
            <li key={session.id} className="flex flex-wrap items-center gap-3 py-3 first:pt-0 last:pb-0">
              <span className="flex size-9 items-center justify-center rounded-control bg-subtle text-ink-secondary">
                <Monitor className="size-4" aria-hidden="true" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="text-body font-medium">
                  {describeDevice(session.user_agent)}
                  {session.current ? (
                    <Badge tone="green" className="ml-2">
                      This device
                    </Badge>
                  ) : null}
                </p>
                <p className="text-table text-ink-muted">
                  Signed in {formatDateTime(session.created_at)} · active {formatRelative(session.last_seen_at).toLowerCase()}
                  {session.remember ? " · remembered for 30 days" : ""}
                </p>
              </div>
              <Button variant="secondary" size="sm" onClick={() => setConfirming(session)}>
                Sign out
              </Button>
            </li>
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={confirming !== null}
        onOpenChange={(open) => !open && setConfirming(null)}
        title={confirming?.current ? "Sign out of this device?" : "Sign out that device?"}
        description={
          confirming?.current
            ? "You’ll go back to the sign-in page."
            : `${describeDevice(confirming?.user_agent ?? null)} will need to sign in again.`
        }
        confirmLabel="Sign out"
        destructive={false}
        loading={revoke.isPending}
        onConfirm={() => confirming && revoke.mutate(confirming.id)}
      />
    </Card>
  );
}
