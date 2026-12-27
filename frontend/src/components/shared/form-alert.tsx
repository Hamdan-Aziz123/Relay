import { AlertTriangle, CheckCircle2 } from "lucide-react";

import { ApiError } from "@/services/api";
import { cn } from "@/lib/utils";

/**
 * Error or success banner at the top of a form. Errors show the request
 * reference so a problem can be matched to the server logs.
 */
export function FormAlert({
  error,
  success,
  className,
}: {
  error?: unknown;
  success?: string | null;
  className?: string;
}) {
  if (success) {
    return (
      <div
        role="status"
        className={cn("flex items-start gap-2 rounded-control border border-success-border bg-success-bg px-3 py-2.5 text-table text-success-ink", className)}
      >
        <CheckCircle2 className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        <span>{success}</span>
      </div>
    );
  }
  if (!error) return null;
  const message = error instanceof Error ? error.message : "Something went wrong. Please try again.";
  const reference = error instanceof ApiError ? error.requestId : null;
  return (
    <div
      role="alert"
      className={cn("flex items-start gap-2 rounded-control border border-danger-border bg-danger-bg px-3 py-2.5 text-table text-danger-ink", className)}
    >
      <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
      <span>
        {message}
        {reference ? <span className="ml-1 text-label opacity-80">(ref {reference})</span> : null}
      </span>
    </div>
  );
}

/** Field-level message from an ApiError (e.g. {"email": "Already a member."}). */
export function fieldError(error: unknown, field: string): string | undefined {
  return error instanceof ApiError ? error.fields[field] : undefined;
}
