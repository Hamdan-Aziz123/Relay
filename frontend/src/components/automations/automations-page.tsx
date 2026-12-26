"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, MoreHorizontal, Plus, Workflow } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Segmented,
} from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { formatRelative } from "@/lib/dates";
import {
  activateWorkflow,
  createWorkflow,
  deactivateWorkflow,
  deleteWorkflow,
  duplicateWorkflow,
  getTemplates,
  getWorkflowStats,
  listWorkflows,
  type WorkflowItem,
  type WorkflowTab,
} from "@/services/workflows";

import { NodeIcon } from "./node-icon";
import { RunStatusBadge, WorkflowStatusBadge } from "./run-status";

const TAB_LABELS = ["All", "Active", "Drafts", "Paused", "Failed"] as const;
const TAB_KEYS: Record<(typeof TAB_LABELS)[number], WorkflowTab> = {
  All: "all",
  Active: "active",
  Drafts: "draft",
  Paused: "paused",
  Failed: "failed",
};

/** Automations board: stats, tabs, workflow table, templates. */
export function AutomationsPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can } = useCurrentUser();
  const canView = can("workflows.view_runs") || can("workflows.manage");
  const canManage = can("workflows.manage");
  const [tab, setTab] = useState<(typeof TAB_LABELS)[number]>("All");
  const [creating, setCreating] = useState(false);
  const params = useSearchParams();

  // "New → New automation" in the header (or the W shortcut) opens the dialog through ?new=1.
  useEffect(() => {
    if (params.get("new") === "1" && canManage) {
      setCreating(true);
      router.replace("/automations");
    }
  }, [params, router, canManage]);
  const [deleting, setDeleting] = useState<WorkflowItem | null>(null);

  const stats = useQuery({ queryKey: ["automations", "stats"], queryFn: getWorkflowStats, enabled: canView });
  const workflows = useQuery({
    queryKey: ["automations", "list", TAB_KEYS[tab]],
    queryFn: () => listWorkflows(TAB_KEYS[tab]),
    enabled: canView,
  });
  const refresh = () => void queryClient.invalidateQueries({ queryKey: ["automations"] });

  const action = useMutation({
    mutationFn: async ({ kind, item }: { kind: "activate" | "deactivate" | "duplicate" | "delete"; item: WorkflowItem }) => {
      if (kind === "activate") return activateWorkflow(item.id);
      if (kind === "deactivate") return deactivateWorkflow(item.id);
      if (kind === "duplicate") return duplicateWorkflow(item.id);
      await deleteWorkflow(item.id);
      return null;
    },
    onSuccess: (result, { kind }) => {
      refresh();
      setDeleting(null);
      if (kind === "duplicate" && result) router.push(`/automations/${result.id}`);
      else if (kind !== "duplicate")
        toast.success({ activate: "Workflow activated", deactivate: "Workflow paused", delete: "Workflow deleted" }[kind]);
    },
    onError: (error) => toast.error(error.message),
  });

  if (!canView) {
    return (
      <>
        <PageHeader title="Automations" />
        <EmptyState icon={Workflow} title="No access" description="Ask an Admin if you need to see automations." />
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Automations"
        description="Workflows that qualify, reply to and follow up with leads for you, with a person approving every email."
        actions={
          <>
            <Button variant="secondary" asChild>
              <Link href="/automations/runs">All runs</Link>
            </Button>
            {canManage ? (
              <Button onClick={() => setCreating(true)}>
                <Plus aria-hidden="true" /> New workflow
              </Button>
            ) : null}
          </>
        }
      />

      {stats.data && stats.data.failed_open > 0 ? (
        <Link
          href="/automations/runs?status=failed"
          className="mb-4 flex items-center gap-2 rounded-card border border-danger-border bg-danger-bg px-4 py-3 text-table text-danger-ink hover:underline"
        >
          <AlertTriangle className="size-4" aria-hidden="true" />
          {stats.data.failed_open} failed run{stats.data.failed_open > 1 ? "s" : ""} need attention. Open them to see what went wrong and retry.
        </Link>
      ) : null}

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Stat label="Active workflows" value={stats.data ? `${stats.data.active} of ${stats.data.total}` : undefined} />
        <Stat label="Runs today" value={stats.data?.runs_today} />
        <Stat
          label="Success rate (7 days)"
          value={stats.data ? (stats.data.success_rate_7d === null ? "–" : `${stats.data.success_rate_7d}%`) : undefined}
        />
        <Stat label="Waiting for approval" value={stats.data?.waiting_for_approval} href="/automations/runs?status=waiting_for_approval" />
      </div>

      <div className="mb-3">
        <Segmented options={TAB_LABELS} value={tab} onChange={setTab} label="Filter workflows" />
      </div>

      <Card className="overflow-x-auto p-0">
        {workflows.isError ? (
          <FormAlert error={workflows.error} className="m-4" />
        ) : workflows.isPending ? (
          <Skeleton className="m-4 h-48" />
        ) : workflows.data.length === 0 ? (
          <EmptyState
            className="m-4 border-0"
            icon={Workflow}
            title={tab === "All" ? "No workflows yet" : `No ${tab.toLowerCase()} workflows`}
            description={tab === "All" ? "Start from a template: it takes a minute." : "Try another tab."}
            action={canManage && tab === "All" ? <Button onClick={() => setCreating(true)}>Choose a template</Button> : undefined}
          />
        ) : (
          <table className="w-full min-w-[820px] text-table">
            <thead className="border-b border-border text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
              <tr>
                <th className="px-4 py-2.5">Workflow</th>
                <th className="px-3 py-2.5">Trigger</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5 text-right">Runs (7d)</th>
                <th className="px-3 py-2.5 text-right">Success</th>
                <th className="px-3 py-2.5">Last run</th>
                <th className="w-10" />
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {workflows.data.map((w) => (
                <tr key={w.id} className="hover:bg-canvas">
                  <td className="max-w-[320px] px-4 py-3">
                    <Link href={`/automations/${w.id}`} className="font-medium text-ink hover:text-primary">
                      {w.name}
                    </Link>
                    {w.description ? <p className="truncate text-label text-ink-muted">{w.description}</p> : null}
                  </td>
                  <td className="px-3 py-3">
                    {w.trigger_type ? (
                      <span className="flex items-center gap-1.5 text-ink-secondary">
                        <NodeIcon type={w.trigger_type} className="size-4 text-primary" />
                        {w.trigger_label}
                      </span>
                    ) : (
                      <span className="text-ink-muted">Not set</span>
                    )}
                  </td>
                  <td className="px-3 py-3">
                    <span className="flex items-center gap-1.5">
                      <WorkflowStatusBadge status={w.status} />
                      {w.version ? <span className="text-label text-ink-muted">v{w.version}</span> : null}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-right tabular">
                    {w.runs_7d}
                    {w.failed_7d ? <span className="ml-1 text-danger-ink">({w.failed_7d} failed)</span> : null}
                  </td>
                  <td className="px-3 py-3 text-right tabular">{w.success_rate === null ? "–" : `${w.success_rate}%`}</td>
                  <td className="px-3 py-3">
                    {w.last_run_at ? (
                      <span className="flex items-center gap-1.5">
                        {w.last_run_status ? <RunStatusBadge status={w.last_run_status} /> : null}
                        <span className="text-ink-muted">{formatRelative(w.last_run_at)}</span>
                      </span>
                    ) : (
                      <span className="text-ink-muted">Never</span>
                    )}
                  </td>
                  <td className="px-2 py-3">
                    <DropdownMenu>
                      <DropdownMenuTrigger asChild>
                        <Button variant="ghost" size="icon-sm" aria-label={`Actions for ${w.name}`}>
                          <MoreHorizontal aria-hidden="true" />
                        </Button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onSelect={() => router.push(`/automations/${w.id}`)}>
                          {canManage ? "Edit" : "Open"}
                        </DropdownMenuItem>
                        <DropdownMenuItem onSelect={() => router.push(`/automations/runs?workflow=${w.id}`)}>View runs</DropdownMenuItem>
                        {canManage ? (
                          <>
                            {w.status === "active" ? (
                              <DropdownMenuItem onSelect={() => action.mutate({ kind: "deactivate", item: w })}>Deactivate</DropdownMenuItem>
                            ) : (
                              <DropdownMenuItem onSelect={() => action.mutate({ kind: "activate", item: w })}>Activate</DropdownMenuItem>
                            )}
                            <DropdownMenuItem onSelect={() => action.mutate({ kind: "duplicate", item: w })}>Duplicate</DropdownMenuItem>
                            <DropdownMenuSeparator />
                            <DropdownMenuItem
                              destructive
                              disabled={w.status === "active"}
                              onSelect={() => setDeleting(w)}
                            >
                              {w.status === "active" ? "Delete (deactivate first)" : "Delete"}
                            </DropdownMenuItem>
                          </>
                        ) : null}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      <NewWorkflowDialog open={creating} onOpenChange={setCreating} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => !open && setDeleting(null)}
        title={`Delete “${deleting?.name ?? ""}”?`}
        description="The workflow and its run history are removed for everyone. This can't be undone."
        confirmLabel="Delete workflow"
        loading={action.isPending}
        onConfirm={() => deleting && action.mutate({ kind: "delete", item: deleting })}
      />
    </>
  );
}

function Stat({ label, value, href }: { label: string; value: string | number | undefined; href?: string }) {
  const body = (
    <Card className="h-full">
      <p className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">{label}</p>
      {value === undefined ? <Skeleton className="mt-2 h-7 w-16" /> : <p className="mt-1 text-[24px] font-semibold tabular">{value}</p>}
    </Card>
  );
  return href ? (
    <Link href={href} className="block rounded-card hover:ring-2 hover:ring-primary/20">
      {body}
    </Link>
  ) : (
    body
  );
}

function NewWorkflowDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter();
  const templates = useQuery({ queryKey: ["automations", "templates"], queryFn: getTemplates, enabled: open });
  const create = useMutation({
    mutationFn: (template_key?: string) => createWorkflow(template_key ? { template_key } : { name: "Untitled workflow" }),
    onSuccess: (workflow) => router.push(`/automations/${workflow.id}`),
    onError: (error) => toast.error(error.message),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent title="New workflow" description="Start from a template or an empty canvas. Nothing runs until you activate it." className="max-w-2xl">
        <div className="grid gap-3 sm:grid-cols-2">
          {templates.data?.map((t) => (
            <button
              key={t.key}
              type="button"
              disabled={create.isPending}
              onClick={() => create.mutate(t.key)}
              className="flex cursor-pointer flex-col gap-2 rounded-card border border-border p-4 text-left hover:border-primary hover:bg-hover"
            >
              <span className="flex gap-1">
                {t.node_types.slice(0, 6).map((type, i) => (
                  <NodeIcon key={`${type}-${i}`} type={type} className="size-4 text-ink-secondary" />
                ))}
              </span>
              <span className="text-body font-semibold">{t.name}</span>
              <span className="text-label text-ink-secondary">{t.description}</span>
              <span className="text-label text-ink-muted">
                {t.trigger} · {t.steps} steps
              </span>
            </button>
          ))}
          <button
            type="button"
            disabled={create.isPending}
            onClick={() => create.mutate(undefined)}
            className="flex cursor-pointer flex-col justify-center gap-1 rounded-card border border-dashed border-border-strong p-4 text-left hover:border-primary hover:bg-hover"
          >
            <span className="text-body font-semibold">Start from scratch</span>
            <span className="text-label text-ink-secondary">An empty canvas.</span>
          </button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
