"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { PasswordChecklist } from "@/components/auth/password-checklist";
import { PasswordInput } from "@/components/auth/password-input";
import { FormAlert, fieldError } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form-controls";
import { Skeleton } from "@/components/ui/surfaces";
import { useApplyMe } from "@/hooks/use-current-user";
import { formatExpiry } from "@/lib/dates";
import { passwordIsValid } from "@/lib/password-policy";
import { logout } from "@/services/auth";
import { acceptInvitation, getInvitation } from "@/services/team";

/**
 * Opened from the invitation email. Three cases:
 * - no account for that email yet → choose a name and password, then join
 * - account exists and you're signed in as it → one click to join
 * - account exists but you're signed out / signed in as someone else → sign in first
 */
export default function InvitePage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const applyMe = useApplyMe();
  const invitation = useQuery({ queryKey: ["invitation", token], queryFn: () => getInvitation(token), retry: false });
  const [fullName, setFullName] = useState<string | null>(null);
  const [password, setPassword] = useState("");

  const accept = useMutation({
    mutationFn: (body: { full_name?: string; password?: string }) => acceptInvitation(token, body),
    onSuccess: (me) => {
      applyMe(me);
      router.replace("/dashboard");
    },
  });
  const signOut = useMutation({
    mutationFn: logout,
    onSuccess: () => router.replace(`/login?next=${encodeURIComponent(`/invite/${token}`)}`),
  });

  if (invitation.isPending) {
    return (
      <div className="flex flex-col gap-3" aria-busy="true">
        <Skeleton className="h-8 w-2/3" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-10 w-full" />
      </div>
    );
  }

  if (invitation.isError) {
    return (
      <>
        <AuthHeading title="Invitation not valid" description={invitation.error.message} />
        <Button asChild variant="secondary">
          <Link href="/login">Go to sign in</Link>
        </Button>
      </>
    );
  }

  const data = invitation.data;
  const name = fullName ?? data.full_name ?? "";
  const signedInAsInvitee = data.signed_in_email === data.email;

  return (
    <>
      <span className="mb-4 flex size-11 items-center justify-center rounded-full bg-hover text-primary">
        <MailCheck className="size-5" aria-hidden="true" />
      </span>
      <AuthHeading
        title={`Join ${data.organization_name}`}
        description={`${data.invited_by_name ?? "An admin"} invited ${data.email} as ${data.role.name}. The invitation ${formatExpiry(data.expires_at)}.`}
      />
      <FormAlert error={accept.error} className="mb-4" />

      {!data.account_exists ? (
        <form
          className="flex flex-col gap-4"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim() && passwordIsValid(password, data.email) && !accept.isPending) {
              accept.mutate({ full_name: name.trim(), password });
            }
          }}
        >
          <Field id="full_name" label="Full name" required error={fieldError(accept.error, "full_name")}>
            {(props) => <Input {...props} autoComplete="name" value={name} onChange={(e) => setFullName(e.target.value)} />}
          </Field>
          <Field id="email" label="Email">
            {(props) => <Input {...props} value={data.email} disabled />}
          </Field>
          <div>
            <Field id="password" label="Choose a password" required error={fieldError(accept.error, "password")}>
              {(props) => (
                <PasswordInput {...props} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
              )}
            </Field>
            <PasswordChecklist password={password} email={data.email} />
          </div>
          <Button
            type="submit"
            size="lg"
            disabled={!name.trim() || !passwordIsValid(password, data.email)}
            loading={accept.isPending}
          >
            {accept.isPending ? "Joining…" : "Create account and join"}
          </Button>
        </form>
      ) : signedInAsInvitee ? (
        <Button size="lg" className="w-full" loading={accept.isPending} onClick={() => accept.mutate({})}>
          {accept.isPending ? "Joining…" : `Join ${data.organization_name}`}
        </Button>
      ) : data.signed_in_email ? (
        <div className="flex flex-col gap-3">
          <p className="text-body text-ink-secondary">
            You’re signed in as <strong>{data.signed_in_email}</strong>. Sign out, then sign in as{" "}
            <strong>{data.email}</strong> to accept.
          </p>
          <Button size="lg" loading={signOut.isPending} onClick={() => signOut.mutate()}>
            Sign out and continue
          </Button>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <p className="text-body text-ink-secondary">
            {data.email} already has a Relay account. Sign in to accept the invitation.
          </p>
          <Button asChild size="lg">
            <Link href={`/login?next=${encodeURIComponent(`/invite/${token}`)}`}>Sign in to accept</Link>
          </Button>
        </div>
      )}
    </>
  );
}
