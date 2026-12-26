"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, ShieldAlert, Star, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { StageBadge } from "@/components/leads/lead-badges";
import { SettingsPage } from "@/components/settings/settings-page";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect } from "@/components/ui/form-controls";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import type { Stage } from "@/services/leads";
import {
  addStage,
  createPipeline,
  deletePipeline,
  deleteStage,
  getManagedPipelines,
  reorderStages,
  updatePipeline,
  updateStage,
  type PipelineAdmin,
} from "@/services/pipeline";

const COLORS = ["blue", "violet", "cyan", "amber", "green", "slate", "red", "teal"] as const;

type Pending = { kind: "stage"; stage: Stage } | { kind: "pipeline"; pipeline: PipelineAdmin } | null;

/** Settings → Pipelines: rename, recolour, reorder, add and remove stages; manage pipelines. */
export default function PipelinesSettingsPage() {
  const { can } = useCurrentUser();
  const allowed = can("org.settings");
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [newStage, setNewStage] = useState("");
  const [newColor, setNewColor] = useState<(typeof COLORS)[number]>("blue");
  const [newPipeline, setNewPipeline] = useState("");
  const [pending, setPending] = useState<Pending>(null);

  const pipelines = useQuery({ queryKey: ["pipelines", "manage"], queryFn: getManagedPipelines, enabled: allowed });

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["pipelines"] });
    void queryClient.invalidateQueries({ queryKey: ["pipeline"] });
    void queryClient.invalidateQueries({ queryKey: ["leads"] });
  }
  const onError = (error: Error) => toast.error(error.message);
  const save = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: () => refresh(),
    onError,
  });

  if (!allowed) {
    return (
      <SettingsPage title="Pipelines" description="Set the stages your deals move through.">
        <EmptyState
          icon={ShieldAlert}
          title="Only Owners and Admins edit pipelines"
          description="Ask an Admin if a stage needs to change."
        />
      </SettingsPage>
    );
  }

  const list = pipelines.data ?? [];
  const pipeline = list.find((p) => p.id === selectedId) ?? list.find((p) => p.is_default) ?? list[0];
  const openStages = pipeline ? pipeline.stages.filter((s) => s.kind === "open") : [];

  function move(stage: Stage, direction: -1 | 1) {
    if (!pipeline) return;
    const ids = openStages.map((s) => s.id);
    const from = ids.indexOf(stage.id);
    const to = from + direction;
    if (to < 0 || to >= ids.length) return;
    const [moved] = ids.splice(from, 1);
    if (moved) ids.splice(to, 0, moved);
    save.mutate(() => reorderStages(pipeline.id, ids));
  }

  return (
    <SettingsPage title="Pipelines" description="Set the stages your deals move through. Won and Lost always come last.">
      {pipelines.isError ? <FormAlert error={pipelines.error} className="mb-4" /> : null}
      {pipelines.isPending ? (
        <Skeleton className="h-80 w-full" />
      ) : pipeline ? (
        <div className="grid gap-5 lg:grid-cols-[260px_1fr]">
          <Card>
            <h2 className="mb-3 text-card-title font-semibold">Pipelines</h2>
            <ul className="flex flex-col gap-1">
              {list.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(p.id)}
                    aria-current={p.id === pipeline.id ? "true" : undefined}
                    className={`flex w-full cursor-pointer items-center gap-2 rounded-control px-3 py-2 text-left text-body ${
                      p.id === pipeline.id ? "bg-hover font-semibold" : "hover:bg-subtle"
                    }`}
                  >
                    <span className="truncate">{p.name}</span>
                    {p.is_default ? <Badge tone="blue" dot={false}>Default</Badge> : null}
                  </button>
                </li>
              ))}
            </ul>
            <form
              className="mt-4 flex gap-2"
              onSubmit={(event) => {
                event.preventDefault();
                const name = newPipeline.trim();
                if (!name) return;
                save.mutate(() => createPipeline(name), {
                  onSuccess: () => {
                    setNewPipeline("");
                    toast.success(`Pipeline “${name}” created`);
                  },
                });
              }}
            >
              <Input
                aria-label="New pipeline name"
                placeholder="New pipeline name"
                maxLength={80}
                value={newPipeline}
                onChange={(e) => setNewPipeline(e.target.value)}
              />
              <Button type="submit" variant="secondary" disabled={!newPipeline.trim()} aria-label="Create pipeline">
                <Plus aria-hidden="true" />
              </Button>
            </form>
          </Card>

          <Card>
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <PipelineName key={pipeline.id} pipeline={pipeline} onSave={(name) => save.mutate(() => updatePipeline(pipeline.id, { name }))} />
              {!pipeline.is_default ? (
                <>
                  <Button variant="secondary" size="sm" onClick={() => save.mutate(() => updatePipeline(pipeline.id, { is_default: true }))}>
                    <Star aria-hidden="true" /> Make default
                  </Button>
                  <Button variant="destructive-outline" size="sm" onClick={() => setPending({ kind: "pipeline", pipeline })}>
                    Delete pipeline
                  </Button>
                </>
              ) : (
                <span className="text-table text-ink-muted">New inquiries land in this pipeline.</span>
              )}
            </div>

            <ul className="flex flex-col divide-y divide-border">
              {pipeline.stages.map((stage) => {
                const index = openStages.findIndex((s) => s.id === stage.id);
                const count = pipeline.lead_counts[stage.id] ?? 0;
                return (
                  <li key={stage.id} className="flex flex-wrap items-center gap-2 py-3">
                    <StageBadge stage={stage} />
                    <StageName key={`${stage.id}-${stage.name}`} stage={stage} onSave={(name) => save.mutate(() => updateStage(stage.id, { name }))} />
                    <div className="w-28">
                      <NativeSelect
                        aria-label={`Colour of ${stage.name}`}
                        value={stage.color}
                        onChange={(e) => save.mutate(() => updateStage(stage.id, { color: e.target.value }))}
                      >
                        {COLORS.map((c) => (
                          <option key={c} value={c}>
                            {c.charAt(0).toUpperCase() + c.slice(1)}
                          </option>
                        ))}
                      </NativeSelect>
                    </div>
                    <span className="w-20 text-table tabular text-ink-muted">
                      {count} lead{count === 1 ? "" : "s"}
                    </span>
                    {stage.kind === "open" ? (
                      <span className="ml-auto flex gap-1">
                        <Button variant="ghost" size="sm" aria-label={`Move ${stage.name} up`} disabled={index <= 0 || save.isPending} onClick={() => move(stage, -1)}>
                          <ArrowUp aria-hidden="true" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Move ${stage.name} down`}
                          disabled={index >= openStages.length - 1 || save.isPending}
                          onClick={() => move(stage, 1)}
                        >
                          <ArrowDown aria-hidden="true" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          aria-label={`Delete ${stage.name}`}
                          disabled={count > 0 || openStages.length <= 1}
                          title={count > 0 ? "Move its leads to another stage first" : openStages.length <= 1 ? "A pipeline needs one open stage" : undefined}
                          onClick={() => setPending({ kind: "stage", stage })}
                        >
                          <Trash2 aria-hidden="true" />
                        </Button>
                      </span>
                    ) : (
                      <span className="ml-auto text-label text-ink-muted">{stage.kind === "won" ? "Closed · won" : "Closed · lost"}</span>
                    )}
                  </li>
                );
              })}
            </ul>

            <form
              className="mt-4 flex flex-wrap gap-2 border-t border-border pt-4"
              onSubmit={(event) => {
                event.preventDefault();
                const name = newStage.trim();
                if (!name) return;
                save.mutate(() => addStage(pipeline.id, { name, color: newColor }), {
                  onSuccess: () => {
                    setNewStage("");
                    toast.success(`Stage “${name}” added before Won`);
                  },
                });
              }}
            >
              <div className="min-w-48 flex-1">
                <Input aria-label="New stage name" placeholder="New stage name" maxLength={40} value={newStage} onChange={(e) => setNewStage(e.target.value)} />
              </div>
              <div className="w-28">
                <NativeSelect aria-label="New stage colour" value={newColor} onChange={(e) => setNewColor(e.target.value as (typeof COLORS)[number])}>
                  {COLORS.map((c) => (
                    <option key={c} value={c}>
                      {c.charAt(0).toUpperCase() + c.slice(1)}
                    </option>
                  ))}
                </NativeSelect>
              </div>
              <Button type="submit" disabled={!newStage.trim()} loading={save.isPending}>
                <Plus aria-hidden="true" /> Add stage
              </Button>
            </form>
          </Card>
        </div>
      ) : null}

      <ConfirmDialog
        open={pending !== null}
        onOpenChange={(open) => !open && setPending(null)}
        title={pending?.kind === "stage" ? `Delete stage “${pending.stage.name}”?` : pending ? `Delete pipeline “${pending.pipeline.name}”?` : ""}
        description="This can’t be undone. Only empty stages and pipelines can be deleted."
        confirmLabel="Delete"
        loading={save.isPending}
        onConfirm={() => {
          if (!pending) return;
          const action = pending.kind === "stage" ? () => deleteStage(pending.stage.id) : () => deletePipeline(pending.pipeline.id);
          save.mutate(action, {
            onSuccess: () => {
              if (pending.kind === "pipeline") setSelectedId(null);
              setPending(null);
              toast.success("Deleted");
            },
          });
        }}
      />
    </SettingsPage>
  );
}

function PipelineName({ pipeline, onSave }: { pipeline: PipelineAdmin; onSave: (name: string) => void }) {
  const [name, setName] = useState(pipeline.name);
  const changed = name.trim() !== pipeline.name && name.trim().length > 0;
  return (
    <form
      className="flex flex-1 gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (changed) onSave(name.trim());
      }}
    >
      <Input aria-label="Pipeline name" maxLength={80} value={name} onChange={(e) => setName(e.target.value)} className="max-w-xs font-semibold" />
      {changed ? <Button type="submit" size="sm">Save</Button> : null}
    </form>
  );
}

function StageName({ stage, onSave }: { stage: Stage; onSave: (name: string) => void }) {
  const [name, setName] = useState(stage.name);
  const changed = name.trim() !== stage.name && name.trim().length > 0;
  return (
    <form
      className="flex min-w-40 flex-1 gap-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (changed) onSave(name.trim());
      }}
    >
      <Input aria-label={`Name of stage ${stage.name}`} maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
      {changed ? <Button type="submit" size="sm">Save</Button> : null}
    </form>
  );
}
