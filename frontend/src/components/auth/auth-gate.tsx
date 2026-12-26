"use client";

import { RefreshCw } from "lucide-react";

import { CreateOrganizationForm } from "@/components/auth/create-organization-form";
import { RelayLogo } from "@/components/layout/relay-logo";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { isUnauthenticated } from "@/services/api";
import { logout } from "@/services/auth";

/**
 * Wraps every signed-in page:
 * - while "who am I" loads: a quiet loading screen,
 * - not signed in: Providers already redirects to Login,
 * - API unreachable: a clear error with Retry,
 * - signed in but in no organization (e.g. access removed): create one.
 */
export function AuthGate({ children }: { children: React.ReactNode }) {
  const { me, isPending, error, refetch, isFetching } = useCurrentUser();

  if (isPending || isUnauthenticated(error)) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas" aria-busy="true">
        <div className="flex flex-col items-center gap-3 text-table text-ink-muted">
          <RelayLogo size={36} className="animate-pulse" />
          Loading your workspace…
        </div>
      </div>
    );
  }

  if (error || !me) {
    return (
      <CenteredCard>
        <h1 className="text-section font-semibold">Relay can’t load your workspace</h1>
        <FormAlert error={error} className="my-4" />
        <Button onClick={() => void refetch()} loading={isFetching}>
          <RefreshCw aria-hidden="true" /> Try again
        </Button>
      </CenteredCard>
    );
  }

  if (!me.organization) {
    return (
      <CenteredCard>
        <h1 className="text-section font-semibold">You’re not in an organization</h1>
        <p className="mt-1 mb-5 text-body text-ink-secondary">
          Your access may have been removed, or you haven’t created one yet. Create a workspace, or ask an admin to
          invite {me.user.email}.
        </p>
        <CreateOrganizationForm />
        <button
          type="button"
          className="mt-5 cursor-pointer text-table font-medium text-primary hover:text-primary-hover"
          onClick={() => void logout().finally(() => window.location.assign("/login?reason=signed-out"))}
        >
          Sign out
        </button>
      </CenteredCard>
    );
  }

  return <>{children}</>;
}

function CenteredCard({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
      <Card className="w-full max-w-md p-7">{children}</Card>
    </div>
  );
}
