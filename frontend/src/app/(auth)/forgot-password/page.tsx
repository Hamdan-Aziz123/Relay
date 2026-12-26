"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form-controls";
import { forgotPassword } from "@/services/auth";

/** "Forgot password?" from the Login board. The email arrives in Mailpit locally. */
export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const mutation = useMutation({ mutationFn: forgotPassword });

  return (
    <>
      <AuthHeading
        title="Reset your password"
        description="Enter your account email and we’ll send you a link to choose a new password."
      />
      <FormAlert error={mutation.error} success={mutation.data?.message} className="mb-4" />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (email.trim() && !mutation.isPending) mutation.mutate(email.trim());
        }}
      >
        <Field id="email" label="Email address" hint="In local development the email appears in Mailpit (localhost:8025).">
          {(props) => (
            <Input {...props} type="email" autoComplete="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
          )}
        </Field>
        <Button type="submit" size="lg" disabled={!email.trim()} loading={mutation.isPending}>
          {mutation.isPending ? "Sending…" : "Send reset link"}
        </Button>
      </form>
      <p className="mt-6 text-center text-table text-ink-secondary">
        <Link href="/login" className="font-medium text-primary hover:text-primary-hover">
          Back to sign in
        </Link>
      </p>
    </>
  );
}
