"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ArrowLeft, History } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/form-controls";
import { Segmented } from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { listRuns, listWorkflows, type RunStatus } from "@/services/workflows";

import { RunStatusBadge } from "./run-status";

const FILTERS = ["All", "Failed", "Waiting", "Running", "Completed"] as const;
const FILTER_STATUS: Record<(typeof FILTERS)[number], RunStatus | undefined> = {
  All: undefined,
  Failed: "failed",
  Waiting: "waiting_for_approval",
  Running: "running",
  Completed: "completed",
};

/** All workflow runs, newest first, with status and workflow filters. */
export function RunsPage() {
  const router = useRouter();
  const params = useSearchParams();
  const workflowId = params.get("workflow") ?? "";
  const status = (params.get("status") as RunStatus | null) ?? undefined;
  const page = Number(params.get("page") ?? "1") || 1;
  const filter = (Object.entries(FILTER_STATUS).find(([, v]) => v === status)?.[0] ?? "All") as (typeof FILTERS)[number];

  const setParam = (key: string, value: string | undefined) => {
    const next = new URLSearchParams(params.toString());
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    router.replace(`/automations/runs?${next.toString()}`, { scroll: false });
  };

  const workflows = useQuery({ queryKey: ["automations", "list", "all"], queryFn: () => listWorkflows("all") });
  const runs = useQuery({
    queryKey: ["automations", "runs", workflowId, status, page],
    queryFn: () => listRuns({ workflow_id: workflowId || undefined, status, page }),
    placeholderData: keepPreviousData,
    refetchInterval: 5000,
  });
  const pages = Math.max(1, Math.ceil((runs.data?.total ?? 0) / 25));

  return (
    <>
      <PageHeader
        title="Workflow runs"
        description="Every time a workflow ran for a lead: what happened, and what needs a person."
        actions={
          <Button variant="secondary" asChild>
            <Link href="/automations">
              <ArrowLeft aria-hidden="true" /> Automations
            </Link>
          </Button>
        }
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Segmented options={FILTERS} value={filter} onChange={(f) => setParam("status", FILTER_STATUS[f])} label="Run status" />
        <NativeSelect aria-label="Workflow" className="ml-auto w-64" value={workflowId} onChange={(e) => setParam("workflow", e.target.value || undefined)}>
          <option value="">All workflows</option>
          {workflows.data?.map((w) => (
            <option key={w.id} value={w.id}>
              {w.name}
            </option>
          ))}
        </NativeSelect>
      </div>
      <Card className="overflow-x-auto p-0">
        {runs.isError ? (
          <FormAlert error={runs.error} className="m-4" />
        ) : runs.isPending ? (
          <Skeleton className="m-4 h-40" />
        ) : runs.data.items.length === 0 ? (
          <EmptyState className="m-4 border-0" icon={History} title="No runs" description="Runs appear here when an active workflow starts." />
        ) : (
          <table className="w-full min-w-[760px] text-table">
            <thead className="border-b border-border text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
              <tr>
                <th className="px-4 py-2.5">Workflow</th>
                <th className="px-3 py-2.5">Lead</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">Steps</th>
                <th className="px-3 py-2.5">Started</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {runs.data.items.map((r) => (
                <tr key={r.id} className="cursor-pointer hover:bg-canvas" onClick={() => router.push(`/automations/runs/${r.id}`)}>
                  <td className="px-4 py-3">
                    <Link href={`/automations/runs/${r.id}`} className="font-medium hover:text-primary" onClick={(e) => e.stopPropagation()}>
                      {r.workflow_name}
                    </Link>
                    {r.error_summary ? <p className="max-w-md truncate text-label text-danger-ink">{r.error_summary}</p> : null}
                  </td>
                  <td className="px-3 py-3">{r.lead?.full_name ?? "—"}</td>
                  <td className="px-3 py-3">
                    <RunStatusBadge status={r.status} />
                  </td>
                  <td className="px-3 py-3 tabular text-ink-secondary">
                    {r.steps_done} / {r.steps_total}
                  </td>
                  <td className="px-3 py-3 text-ink-secondary">{formatRelative(r.started_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
      {pages > 1 ? (
        <div className="mt-3 flex items-center justify-end gap-2 text-table">
          <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setParam("page", String(page - 1))}>
            Previous
          </Button>
          <span className="text-ink-secondary">
            Page {page} of {pages}
          </span>
          <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => setParam("page", String(page + 1))}>
            Next
          </Button>
        </div>
      ) : null}
    </>
  );
}
