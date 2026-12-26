"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { PasswordChecklist } from "@/components/auth/password-checklist";
import { PasswordInput } from "@/components/auth/password-input";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/form-controls";
import { passwordIsValid } from "@/lib/password-policy";
import { resetPassword } from "@/services/auth";

export function ResetPasswordForm() {
  const router = useRouter();
  const token = useSearchParams().get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const mutation = useMutation({
    mutationFn: resetPassword,
    onSuccess: () => router.replace("/login?reason=password-reset"),
  });

  if (!token) {
    return (
      <>
        <AuthHeading title="Link not valid" description="This reset link is incomplete." />
        <Button asChild variant="secondary">
          <Link href="/forgot-password">Ask for a new link</Link>
        </Button>
      </>
    );
  }

  // The server checks the email rule; here we don't know the email.
  const valid = passwordIsValid(password, "") && password === confirm;

  return (
    <>
      <AuthHeading title="Choose a new password" description="You’ll be signed out on every device." />
      <FormAlert error={mutation.error} className="mb-4" />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (valid && !mutation.isPending) mutation.mutate({ token, new_password: password });
        }}
      >
        <div>
          <Field id="password" label="New password" required>
            {(props) => (
              <PasswordInput {...props} autoComplete="new-password" autoFocus value={password} onChange={(e) => setPassword(e.target.value)} />
            )}
          </Field>
          <PasswordChecklist password={password} email="" />
        </div>
        <Field
          id="confirm"
          label="Confirm new password"
          required
          error={confirm && confirm !== password ? "Passwords don’t match" : undefined}
        >
          {(props) => (
            <PasswordInput {...props} autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
          )}
        </Field>
        <Button type="submit" size="lg" disabled={!valid} loading={mutation.isPending}>
          {mutation.isPending ? "Saving…" : "Save new password"}
        </Button>
      </form>
      {mutation.isError ? (
        <p className="mt-6 text-center text-table">
          <Link href="/forgot-password" className="font-medium text-primary hover:text-primary-hover">
            Ask for a new link
          </Link>
        </p>
      ) : null}
    </>
  );
}
