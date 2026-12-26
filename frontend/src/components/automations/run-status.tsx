import { Check, CircleDashed, Clock, Loader2, Slash, X } from "lucide-react";

import { Badge, type BadgeTone } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import {
  RUN_STATUS_LABELS,
  WORKFLOW_STATUS_LABELS,
  type RunStatus,
  type StepStatus,
  type WorkflowStatus,
} from "@/services/workflows";

const RUN_TONES: Record<RunStatus, BadgeTone> = {
  running: "blue",
  waiting_for_approval: "amber",
  completed: "green",
  failed: "red",
  cancelled: "slate",
};

const WORKFLOW_TONES: Record<WorkflowStatus, BadgeTone> = { active: "green", draft: "slate", paused: "amber" };

export function RunStatusBadge({ status }: { status: RunStatus }) {
  return <Badge tone={RUN_TONES[status]}>{RUN_STATUS_LABELS[status]}</Badge>;
}

export function WorkflowStatusBadge({ status }: { status: WorkflowStatus }) {
  return <Badge tone={WORKFLOW_TONES[status]}>{WORKFLOW_STATUS_LABELS[status]}</Badge>;
}

export function StepStatusIcon({ status, className }: { status: StepStatus; className?: string }) {
  const base = cn("flex size-6 shrink-0 items-center justify-center rounded-full", className);
  switch (status) {
    case "completed":
      return (
        <span className={cn(base, "bg-success-bg text-success-ink")} aria-label="Done">
          <Check className="size-3.5" aria-hidden="true" />
        </span>
      );
    case "failed":
      return (
        <span className={cn(base, "bg-danger-bg text-danger-ink")} aria-label="Failed">
          <X className="size-3.5" aria-hidden="true" />
        </span>
      );
    case "waiting":
      return (
        <span className={cn(base, "bg-warning-bg text-warning-ink")} aria-label="Waiting">
          <Clock className="size-3.5" aria-hidden="true" />
        </span>
      );
    case "running":
      return (
        <span className={cn(base, "bg-info-bg text-info-ink")} aria-label="Running">
          <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
        </span>
      );
    case "cancelled":
    case "skipped":
      return (
        <span className={cn(base, "bg-subtle text-ink-muted")} aria-label={status}>
          <Slash className="size-3.5" aria-hidden="true" />
        </span>
      );
    default:
      return (
        <span className={cn(base, "bg-subtle text-ink-secondary")} aria-label="Queued">
          <CircleDashed className="size-3.5" aria-hidden="true" />
        </span>
      );
  }
}
