"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Ban, ChevronDown, Copy, RotateCcw, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/form-controls";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { HANDLE_LABELS } from "@/lib/workflow-graph";
import { cn } from "@/lib/utils";
import {
  STEP_STATUS_LABELS,
  cancelRun,
  decideStep,
  getRun,
  retryRun,
  type RunDetail,
  type StepRun,
} from "@/services/workflows";

import { JsonBlock } from "./builder/node-settings";
import { RunStatusBadge, StepStatusIcon } from "./run-status";

function duration(from: string, to: string | null): string {
  const ms = (to ? new Date(to).getTime() : Date.now()) - new Date(from).getTime();
  if (ms < 1000) return "under a second";
  const s = Math.round(ms / 1000);
  if (s < 60) return `${s} s`;
  const m = Math.round(s / 60);
  return m < 60 ? `${m} min` : `${Math.round(m / 60)} h`;
}

/** WorkflowRun board: timeline, error explanation, attempts, retry from the failed step, JSON. */
export function RunPage({ runId }: { runId: string }) {
  const queryClient = useQueryClient();
  const [cancelling, setCancelling] = useState(false);
  const run = useQuery({
    queryKey: ["automations", "run", runId],
    queryFn: () => getRun(runId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "running" || status === "waiting_for_approval" ? 3000 : false;
    },
  });
  const update = (data: RunDetail) => {
    queryClient.setQueryData(["automations", "run", runId], data);
    void queryClient.invalidateQueries({ queryKey: ["automations", "stats"] });
  };
  const retry = useMutation({
    mutationFn: () => retryRun(runId),
    onSuccess: (data) => {
      update(data);
      toast.success("Retrying from the failed step");
    },
    onError: (error) => toast.error(error.message),
  });
  const cancel = useMutation({
    mutationFn: () => cancelRun(runId),
    onSuccess: (data) => {
      update(data);
      setCancelling(false);
      toast.success("Run cancelled");
    },
    onError: (error) => toast.error(error.message),
  });

  if (run.isError) return <FormAlert error={run.error} />;
  if (run.isPending) return <Skeleton className="h-[60vh]" />;
  const r = run.data;
  const failed = r.steps.find((s) => s.status === "failed");

  return (
    <>
      <div className="mb-5 flex flex-wrap items-start gap-3">
        <Button variant="ghost" size="icon-sm" asChild aria-label="Back to runs">
          <Link href={`/automations/runs?workflow=${r.workflow_id}`}>
            <ArrowLeft aria-hidden="true" />
          </Link>
        </Button>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-page-title font-semibold tracking-[-0.01em]">{r.workflow_name}</h1>
            <RunStatusBadge status={r.status} />
            {r.is_test ? <Badge tone="violet">Test run</Badge> : null}
          </div>
          <p className="mt-1 text-body text-ink-secondary">
            {r.lead ? (
              <>
                Lead{" "}
                <Link href={`/leads/${r.lead.id}`} className="text-primary hover:underline">
                  {r.lead.full_name}
                </Link>{" "}
                ·{" "}
              </>
            ) : null}
            started {formatRelative(r.started_at)} · {duration(r.started_at, r.finished_at)}
            {r.version_number ? ` · version ${r.version_number}` : ""} ·{" "}
            <Link href={`/automations/${r.workflow_id}`} className="text-primary hover:underline">
              open workflow
            </Link>
          </p>
        </div>
        <div className="flex gap-2">
          {r.can_cancel ? (
            <Button variant="secondary" onClick={() => setCancelling(true)}>
              <Ban aria-hidden="true" /> Cancel run
            </Button>
          ) : null}
          {r.can_retry ? (
            <Button loading={retry.isPending} onClick={() => retry.mutate()}>
              <RotateCcw aria-hidden="true" /> Retry from failed step
            </Button>
          ) : null}
        </div>
      </div>

      {failed ? (
        <Card className="mb-5 border-danger-border bg-danger-bg/40">
          <p className="text-label font-medium uppercase tracking-[0.04em] text-danger-ink">What went wrong</p>
          <p className="mt-1 text-body font-semibold">
            {failed.label} failed{failed.attempt ? ` after attempt ${failed.attempt} of ${failed.max_attempts}` : ""}
          </p>
          <p className="mt-1 text-table">{failed.error_message}</p>
          {failed.error_help ? <p className="mt-2 text-table text-ink-secondary">{failed.error_help}</p> : null}
          <p className="mt-2 text-label text-ink-muted">
            Steps that already finished won&apos;t run again. Emails use an idempotency key, so a retry never sends twice.
          </p>
        </Card>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_300px]">
        <Card className="p-0">
          <Tabs defaultValue="timeline">
            <TabsList className="px-5">
              <TabsTrigger value="timeline">Timeline</TabsTrigger>
              <TabsTrigger value="json">JSON</TabsTrigger>
            </TabsList>
            <TabsContent value="timeline" className="p-5">
              <ol className="flex flex-col">
                {r.steps.map((step, index) => (
                  <StepRow key={step.id} run={r} step={step} last={index === r.steps.length - 1} onUpdate={update} />
                ))}
              </ol>
            </TabsContent>
            <TabsContent value="json" className="p-5">
              <JsonBlock
                title="Run"
                value={{
                  id: r.id,
                  status: r.status,
                  trigger: r.trigger_type,
                  trigger_payload: r.trigger_payload,
                  steps: r.steps.map((s) => ({
                    node: s.node_id,
                    type: s.node_type,
                    status: s.status,
                    attempt: s.attempt,
                    output: s.output,
                    error: s.error_code,
                    idempotency_key: s.idempotency_key,
                  })),
                }}
              />
            </TabsContent>
          </Tabs>
        </Card>

        <aside className="flex flex-col gap-4">
          <Card>
            <h2 className="mb-2 text-card-title font-semibold">Previous runs</h2>
            {r.previous_runs.length === 0 ? (
              <p className="text-table text-ink-muted">This is the first run.</p>
            ) : (
              <ul className="flex flex-col gap-1">
                {r.previous_runs.map((p) => (
                  <li key={p.id}>
                    <Link href={`/automations/runs/${p.id}`} className="flex items-center justify-between gap-2 rounded-control px-2 py-1.5 text-table hover:bg-subtle">
                      <span className="min-w-0 truncate">{p.lead?.full_name ?? "—"}</span>
                      <RunStatusBadge status={p.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </aside>
      </div>

      <ConfirmDialog
        open={cancelling}
        onOpenChange={setCancelling}
        title="Cancel this run?"
        description="Steps that haven't run yet are stopped. A draft waiting for approval is withdrawn. Finished steps are not undone."
        confirmLabel="Cancel run"
        loading={cancel.isPending}
        onConfirm={() => cancel.mutate()}
      />
    </>
  );
}

function StepRow({
  run,
  step,
  last,
  onUpdate,
}: {
  run: RunDetail;
  step: StepRun;
  last: boolean;
  onUpdate: (data: RunDetail) => void;
}) {
  const [open, setOpen] = useState(step.status === "failed" || step.waiting_for_approval);
  const [comment, setComment] = useState("");
  const decide = useMutation({
    mutationFn: (decision: "approved" | "rejected") => decideStep(run.id, step.id, decision, comment.trim()),
    onSuccess: (data, decision) => {
      onUpdate(data);
      toast.success(decision === "approved" ? "Approved" : "Rejected");
    },
    onError: (error) => toast.error(error.message),
  });
  const draftId = typeof step.output.draft_id === "string" ? step.output.draft_id : null;

  return (
    <li className="relative flex gap-3 pb-5">
      {!last ? <span className="absolute left-3 top-7 h-[calc(100%-24px)] w-px bg-border" aria-hidden="true" /> : null}
      <StepStatusIcon status={step.status} className="relative z-10" />
      <div className="min-w-0 flex-1">
        <button type="button" onClick={() => setOpen(!open)} className="flex w-full cursor-pointer items-start gap-2 text-left">
          <div className="min-w-0 flex-1">
            <p className="text-table font-semibold">
              {step.label}
              {step.output_handle && step.output_handle !== "out" ? (
                <span className="ml-1.5 font-normal text-ink-secondary">→ {HANDLE_LABELS[step.output_handle] ?? step.output_handle}</span>
              ) : null}
            </p>
            <p className="text-label text-ink-muted">
              {STEP_STATUS_LABELS[step.status]}
              {step.attempt > 1 || step.status === "failed" ? ` · attempt ${step.attempt} of ${step.max_attempts}` : ""}
              {step.finished_at ? ` · ${formatRelative(step.finished_at)}` : ""}
              {step.status === "pending" && step.attempt > 0 ? ` · next try ${formatRelative(step.run_at)}` : ""}
              {step.error_code ? ` · ${step.error_code}` : ""}
            </p>
          </div>
          <ChevronDown className={cn("mt-0.5 size-4 text-ink-muted transition-transform", open && "rotate-180")} aria-hidden="true" />
        </button>

        {step.waiting_for_approval ? (
          <div className="mt-2 rounded-control border border-warning-bg bg-warning-bg/50 p-3">
            <p className="flex items-center gap-1.5 text-table font-medium text-warning-ink">
              <ShieldCheck className="size-4" aria-hidden="true" /> Waiting for {String(step.output.waiting_for ?? "approval")}
            </p>
            {draftId ? (
              <p className="mt-1 text-label text-ink-secondary">
                Approving sends the AI draft.{" "}
                {run.lead ? (
                  <Link href={`/inbox?lead=${run.lead.id}`} className="text-primary hover:underline">
                    Read or edit it in the Inbox
                  </Link>
                ) : null}
              </p>
            ) : null}
            {step.can_decide ? (
              <div className="mt-2 flex flex-col gap-2">
                <Textarea rows={2} maxLength={500} placeholder="Comment (required to reject)" value={comment} onChange={(e) => setComment(e.target.value)} />
                <div className="flex gap-2">
                  <Button size="sm" loading={decide.isPending && decide.variables === "approved"} onClick={() => decide.mutate("approved")}>
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="destructive-outline"
                    disabled={!comment.trim() && Boolean(draftId)}
                    loading={decide.isPending && decide.variables === "rejected"}
                    onClick={() => decide.mutate("rejected")}
                  >
                    Reject
                  </Button>
                </div>
              </div>
            ) : (
              <p className="mt-1 text-label text-ink-muted">Your role can&apos;t decide this one.</p>
            )}
          </div>
        ) : null}

        {open ? (
          <div className="mt-2 flex flex-col gap-3 rounded-control bg-canvas p-3 text-table">
            {step.error_message ? (
              <div>
                <p className="font-medium text-danger-ink">{step.error_message}</p>
                {step.error_help ? <p className="text-ink-secondary">{step.error_help}</p> : null}
              </div>
            ) : null}
            <div className="flex flex-wrap items-center gap-2 text-label text-ink-secondary">
              Idempotency key
              <code className="rounded-badge bg-surface px-1.5 py-0.5 font-mono text-[11px]">{String(step.output.idempotency_key ?? step.idempotency_key)}</code>
              <button
                type="button"
                className="cursor-pointer text-primary"
                aria-label="Copy idempotency key"
                onClick={() => void navigator.clipboard?.writeText(String(step.output.idempotency_key ?? step.idempotency_key))}
              >
                <Copy className="size-3.5" aria-hidden="true" />
              </button>
            </div>
            {step.attempt_log.length ? (
              <div>
                <p className="mb-1 text-label font-medium uppercase tracking-[0.04em] text-ink-muted">Attempts</p>
                <ul className="flex flex-col gap-0.5 text-label">
                  {step.attempt_log.map((a, i) => (
                    <li key={i}>
                      #{a.attempt} · {formatRelative(a.at)} · <span className="font-mono">{a.code}</span> · {a.message}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
            {Object.keys(step.output).length ? <JsonBlock title="Output" value={step.output} /> : null}
            {step.technical_details ? (
              <details>
                <summary className="cursor-pointer text-label font-medium text-ink-secondary">Technical details (admins only)</summary>
                <pre className="mt-1 max-h-60 overflow-auto whitespace-pre-wrap rounded-control bg-surface p-2 font-mono text-[11px]">{step.technical_details}</pre>
              </details>
            ) : null}
          </div>
        ) : null}
      </div>
    </li>
  );
}
