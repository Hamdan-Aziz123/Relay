"use client";

import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { PasswordInput } from "@/components/auth/password-input";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form-controls";
import { Checkbox } from "@/components/ui/toggles";
import { useApplyMe } from "@/hooks/use-current-user";
import { safeNextPath } from "@/lib/navigation";
import { login } from "@/services/auth";

/** Login board: email, password (show/hide), remember me, all states. */
export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const applyMe = useApplyMe();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(false);

  const mutation = useMutation({
    mutationFn: login,
    onSuccess: (me) => {
      applyMe(me);
      router.replace(safeNextPath(params.get("next")));
    },
  });

  const canSubmit = email.trim().length > 0 && password.length > 0;
  const redirecting = mutation.isSuccess;
  const reason = params.get("reason");

  return (
    <>
      <AuthHeading title="Welcome back" description="Sign in to your Relay workspace." />
      {reason === "signed-out" ? (
        <FormAlert success="You've been signed out." className="mb-4" />
      ) : reason === "expired" ? (
        <FormAlert error={new Error("Your session ended. Please sign in again.")} className="mb-4" />
      ) : reason === "password-reset" ? (
        <FormAlert success="Password changed. Sign in with your new password." className="mb-4" />
      ) : null}
      <FormAlert error={mutation.error} className="mb-4" />
      <form
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (canSubmit && !mutation.isPending) mutation.mutate({ email, password, remember_me: remember });
        }}
      >
        <Field id="email" label="Email address">
          {(props) => (
            <Input
              {...props}
              type="email"
              autoComplete="email"
              autoFocus
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              aria-invalid={mutation.isError || undefined}
            />
          )}
        </Field>
        <div>
          <div className="mb-1.5 flex items-center justify-between">
            <label htmlFor="password" className="text-table font-medium text-ink-label">
              Password
            </label>
            <Link href="/forgot-password" className="text-table font-medium text-primary hover:text-primary-hover">
              Forgot password?
            </Link>
          </div>
          <PasswordInput
            id="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={mutation.isError || undefined}
          />
        </div>
        <label className="flex cursor-pointer items-center gap-2 text-table text-ink-secondary">
          <Checkbox checked={remember} onCheckedChange={(value) => setRemember(value === true)} />
          Remember me for 30 days
        </label>
        <Button type="submit" size="lg" disabled={!canSubmit || redirecting} loading={mutation.isPending}>
          {mutation.isPending ? "Signing in…" : redirecting ? "Signed in · redirecting" : "Sign in"}
        </Button>
      </form>
      <p className="mt-6 text-center text-table text-ink-secondary">
        New to Relay?{" "}
        <Link href="/signup" className="font-medium text-primary hover:text-primary-hover">
          Create an account
        </Link>
      </p>
    </>
  );
}
