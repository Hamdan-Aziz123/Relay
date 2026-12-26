"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

import { AuthHeading } from "@/components/auth/auth-shell";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { ME_QUERY_KEY } from "@/hooks/use-current-user";
import { verifyEmail } from "@/services/auth";

/** Opened from the sign-up email (Phase 11). Confirms once, then links onward. */
export function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const queryClient = useQueryClient();
  const sent = useRef(false);
  const mutation = useMutation({
    mutationFn: verifyEmail,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY }),
  });

  useEffect(() => {
    // Strict Mode runs effects twice in development; the link works only once.
    if (token && !sent.current) {
      sent.current = true;
      mutation.mutate(token);
    }
  }, [token, mutation]);

  if (!token) {
    return (
      <>
        <AuthHeading title="Link not valid" description="This confirmation link is incomplete." />
        <Button asChild variant="secondary">
          <Link href="/dashboard">Go to Relay</Link>
        </Button>
      </>
    );
  }
  if (mutation.isSuccess) {
    return (
      <>
        <CheckCircle2 className="mb-3 size-10 text-success" aria-hidden="true" />
        <AuthHeading title="Email confirmed" description="Thank you. Your account is all set." />
        <Button asChild>
          <Link href="/dashboard">Continue to Relay</Link>
        </Button>
      </>
    );
  }
  if (mutation.isError) {
    return (
      <>
        <AuthHeading title="Couldn't confirm" description="The link may have expired or been used already." />
        <FormAlert error={mutation.error} className="mb-4" />
        <Button asChild variant="secondary">
          <Link href="/dashboard">Sign in and send a new link</Link>
        </Button>
      </>
    );
  }
  return <AuthHeading title="Confirming your email…" description="One moment." />;
}
