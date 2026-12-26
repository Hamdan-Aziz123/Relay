"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { PasswordChecklist } from "@/components/auth/password-checklist";
import { PasswordInput } from "@/components/auth/password-input";
import { FormAlert, fieldError } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form-controls";
import { Checkbox } from "@/components/ui/toggles";
import { useApplyMe } from "@/hooks/use-current-user";
import { passwordIsValid } from "@/lib/password-policy";
import { signup } from "@/services/auth";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/** Signup board: creates the user and their organization (they become Owner). */
export function SignupForm() {
  const router = useRouter();
  const applyMe = useApplyMe();
  const [form, setForm] = useState({ full_name: "", email: "", organization_name: "", password: "", confirm: "" });
  const [accepted, setAccepted] = useState(false);
  const [touched, setTouched] = useState(false);

  const mutation = useMutation({
    mutationFn: signup,
    onSuccess: (me) => {
      applyMe(me);
      router.replace("/dashboard");
    },
  });

  const set = (key: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((previous) => ({ ...previous, [key]: event.target.value }));

  const errors = {
    full_name: !form.full_name.trim() ? "Enter your name." : fieldError(mutation.error, "full_name"),
    email: !EMAIL_PATTERN.test(form.email.trim())
      ? "Enter a valid work email, like you@company.pk."
      : fieldError(mutation.error, "email"),
    organization_name: !form.organization_name.trim()
      ? "Enter your organization name."
      : fieldError(mutation.error, "organization_name"),
    password: !passwordIsValid(form.password, form.email)
      ? "Meet all the password rules below."
      : fieldError(mutation.error, "password"),
    confirm: form.confirm !== form.password ? "Passwords don’t match" : undefined,
    terms: !accepted ? "Please accept the terms to continue." : undefined,
  };
  const valid = Object.values(errors).every((value) => !value);
  const show = (key: keyof typeof errors) => (touched || mutation.isError ? errors[key] : undefined);

  return (
    <>
      <AuthHeading title="Create your workspace" description="You’ll be the Owner. Invite your team after." />
      <FormAlert error={mutation.error} className="mb-4" />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          setTouched(true);
          if (!valid || mutation.isPending) return;
          mutation.mutate({
            full_name: form.full_name.trim(),
            email: form.email.trim(),
            organization_name: form.organization_name.trim(),
            password: form.password,
            accept_terms: accepted,
          });
        }}
      >
        <Field id="full_name" label="Full name" required error={show("full_name")}>
          {(props) => <Input {...props} autoComplete="name" value={form.full_name} onChange={set("full_name")} />}
        </Field>
        <Field id="email" label="Work email" required error={show("email")}>
          {(props) => (
            <Input {...props} type="email" autoComplete="email" value={form.email} onChange={set("email")} />
          )}
        </Field>
        <Field id="organization_name" label="Organization / company name" required error={show("organization_name")}>
          {(props) => (
            <Input {...props} autoComplete="organization" value={form.organization_name} onChange={set("organization_name")} />
          )}
        </Field>
        <div>
          <Field id="password" label="Password" required error={show("password")}>
            {(props) => (
              <PasswordInput
                {...props}
                autoComplete="new-password"
                value={form.password}
                onChange={set("password")}
                aria-describedby="password-rules"
              />
            )}
          </Field>
          <PasswordChecklist id="password-rules" password={form.password} email={form.email} />
        </div>
        <Field
          id="confirm"
          label="Confirm password"
          required
          error={form.confirm.length > 0 || touched ? errors.confirm : undefined}
        >
          {(props) => <PasswordInput {...props} autoComplete="new-password" value={form.confirm} onChange={set("confirm")} />}
        </Field>
        <div>
          <label className="flex cursor-pointer items-start gap-2 text-table text-ink-secondary">
            <Checkbox
              className="mt-0.5"
              checked={accepted}
              onCheckedChange={(value) => setAccepted(value === true)}
              aria-invalid={Boolean(show("terms")) || undefined}
            />
            <span>
              I agree to the Terms of Service and Privacy Policy. (This is a portfolio project: no legal terms
              exist yet.)
            </span>
          </label>
          {show("terms") ? <p className="mt-1.5 text-label text-danger-ink">{errors.terms}</p> : null}
        </div>
        <Button type="submit" size="lg" loading={mutation.isPending}>
          {mutation.isPending ? "Creating account…" : "Create account"}
        </Button>
      </form>
      <p className="mt-6 text-center text-table text-ink-secondary">
        Already have an account?{" "}
        <Link href="/login" className="font-medium text-primary hover:text-primary-hover">
          Sign in
        </Link>
      </p>
    </>
  );
}
