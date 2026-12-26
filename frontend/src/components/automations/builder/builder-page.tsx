"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Check, CircleAlert, FlaskConical, History, Loader2, Rocket, Zap } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/form-controls";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "@/components/ui/overlays";
import { Skeleton } from "@/components/ui/surfaces";
import { Switch } from "@/components/ui/toggles";
import { useDirectory } from "@/hooks/use-workspace-data";
import { ApiError } from "@/services/api";
import { formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import { KIND_STYLES, issuesByNode, newNodeId, nextPosition } from "@/lib/workflow-graph";
import { getPipelines } from "@/services/leads";
import {
  activateWorkflow,
  deactivateWorkflow,
  getNodeTypes,
  getWorkflow,
  listGroups,
  updateWorkflow,
  type Definition,
  type NodeType,
  type RunDetail,
  type WorkflowDetail,
  type WorkflowNode,
} from "@/services/workflows";

import { GroupsDialog } from "../groups-dialog";
import { NodeIcon } from "../node-icon";
import { WorkflowStatusBadge } from "../run-status";
import { Canvas, DRAG_MIME } from "./canvas";
import { NodeSettings, type Choices } from "./node-settings";
import { TestPanel } from "./test-panel";

type SaveState = "saved" | "unsaved" | "saving" | "error" | "conflict";
type Selection = { kind: "node"; id: string } | { kind: "edge"; id: string } | null;

const GROUPS = ["Triggers", "Conditions", "AI", "Actions", "Flow", "Developer"];

function isTyping(target: EventTarget | null) {
  const el = target as HTMLElement | null;
  return Boolean(el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)));
}

/** The visual builder (Builder + BuilderStates boards). Every change is saved as a draft automatically. */
export function BuilderPage({ workflowId }: { workflowId: string }) {
  const queryClient = useQueryClient();
  const workflow = useQuery({ queryKey: ["automations", "workflow", workflowId], queryFn: () => getWorkflow(workflowId) });
  const nodeTypes = useQuery({ queryKey: ["automations", "node-types"], queryFn: getNodeTypes, staleTime: 300_000 });
  const directory = useDirectory();
  const groups = useQuery({ queryKey: ["automations", "groups"], queryFn: listGroups });
  const pipelines = useQuery({ queryKey: ["pipelines"], queryFn: getPipelines, staleTime: 60_000 });

  const [definition, setDefinition] = useState<Definition | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [meta, setMeta] = useState<WorkflowDetail | null>(null);
  const [selection, setSelection] = useState<Selection>(null);
  const [saveState, setSaveState] = useState<SaveState>("saved");
  const [panelTab, setPanelTab] = useState("workflow");
  const [testRun, setTestRun] = useState<RunDetail | null>(null);
  const [groupsOpen, setGroupsOpen] = useState(false);
  const revision = useRef(0);
  const pending = useRef<{ definition?: Definition; name?: string; description?: string | null } | null>(null);
  const timer = useRef<number | null>(null);
  const inFlight = useRef(false);
  const conflicted = useRef(false);

  useEffect(() => {
    if (workflow.data && definition === null) {
      setDefinition(workflow.data.draft_definition);
      setName(workflow.data.name);
      setDescription(workflow.data.description ?? "");
      setMeta(workflow.data);
      revision.current = workflow.data.revision;
    }
  }, [workflow.data, definition]);

  const types = useMemo(
    () => Object.fromEntries((nodeTypes.data ?? []).map((t) => [t.key, t])) as Record<string, NodeType>,
    [nodeTypes.data],
  );
  const readOnly = !meta?.can_manage;
  const issues = meta?.issues ?? [];
  const errors = issues.filter((i) => i.severity === "error");
  const byNode = issuesByNode(issues);

  const choices: Choices = useMemo(
    () => ({
      members: (directory.data ?? []).map((m) => ({ value: m.membership_id, label: m.full_name })),
      groups: (groups.data ?? []).map((g) => ({ value: g.id, label: g.name })),
      stages: (pipelines.data ?? []).flatMap((p) => p.stages.map((s) => ({ value: s.id, label: s.name, group: p.name }))),
    }),
    [directory.data, groups.data, pipelines.data],
  );
  const lookup = useMemo(
    () => ({
      condition: types["condition.check"],
      stages: Object.fromEntries(choices.stages.map((s) => [s.value, s.label])),
      members: Object.fromEntries(choices.members.map((m) => [m.value, m.label])),
      groups: Object.fromEntries(choices.groups.map((g) => [g.value, g.label])),
    }),
    [types, choices],
  );

  // Saving: changes are collected in `pending` and sent 0.8 s after the last edit,
  // one request at a time, each with the revision the server gave us last.
  const flushRef = useRef<() => Promise<void>>(async () => undefined);
  useEffect(() => {
    flushRef.current = async () => {
      if (inFlight.current || !pending.current || conflicted.current) return;
      const body = pending.current;
      pending.current = null;
      inFlight.current = true;
      setSaveState("saving");
      try {
        const saved = await updateWorkflow(workflowId, { revision: revision.current, ...body });
        revision.current = saved.revision;
        setMeta(saved);
        queryClient.setQueryData(["automations", "workflow", workflowId], saved);
        setSaveState(pending.current ? "unsaved" : "saved");
      } catch (error) {
        if (error instanceof ApiError && error.code === "WORKFLOW_CHANGED") {
          conflicted.current = true;
          setSaveState("conflict");
        }
        else {
          pending.current = { ...body, ...pending.current };
          setSaveState("error");
        }
      } finally {
        inFlight.current = false;
        if (pending.current) timer.current = window.setTimeout(() => void flushRef.current(), 1500);
      }
    };
  }, [workflowId, queryClient]);

  const queueSave = useCallback((patch: { definition?: Definition; name?: string; description?: string | null }) => {
    pending.current = { ...pending.current, ...patch };
    if (conflicted.current) return;
    setSaveState("unsaved");
    if (timer.current) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => void flushRef.current(), 800);
  }, []);

  const change = useCallback(
    (next: Definition) => {
      setDefinition(next);
      queueSave({ definition: next });
    },
    [queueSave],
  );

  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (saveState === "unsaved" || saveState === "saving") event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [saveState]);

  const deleteSelection = useCallback(() => {
    if (!definition || !selection || readOnly) return;
    if (selection.kind === "node") {
      change({
        nodes: definition.nodes.filter((n) => n.id !== selection.id),
        edges: definition.edges.filter((e) => e.source !== selection.id && e.target !== selection.id),
      });
    } else {
      change({ ...definition, edges: definition.edges.filter((e) => e.id !== selection.id) });
    }
    setSelection(null);
  }, [definition, selection, readOnly, change]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.key === "Delete" || event.key === "Backspace") && !isTyping(event.target)) {
        event.preventDefault();
        deleteSelection();
      }
      if (event.key === "Escape") setSelection(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [deleteSelection]);

  const addNode = useCallback(
    (typeKey: string, position?: { x: number; y: number }) => {
      if (!definition || readOnly) return;
      const type = types[typeKey];
      if (!type) return;
      if (type.kind === "trigger" && definition.nodes.some((n) => types[n.type]?.kind === "trigger")) {
        toast.error("A workflow has one trigger. Delete the current one first.");
        return;
      }
      const id = newNodeId(definition);
      const after = selection?.kind === "node" ? selection.id : undefined;
      const node: WorkflowNode = {
        id,
        type: typeKey,
        position: position ?? nextPosition(definition, after),
        config: structuredClone(type.default_config),
      };
      const edges = [...definition.edges];
      const anchor = after ? definition.nodes.find((n) => n.id === after) : undefined;
      const anchorType = anchor ? types[anchor.type] : undefined;
      if (!position && anchor && anchorType && type.kind !== "trigger" && anchorType.handles.length === 1 &&
        !definition.edges.some((e) => e.source === anchor.id)) {
        edges.push({ id: `e-${anchor.id}-out-${id}`, source: anchor.id, target: id, handle: "out" });
      }
      change({ nodes: [...definition.nodes, node], edges });
      setSelection({ kind: "node", id });
    },
    [definition, readOnly, types, selection, change],
  );

  const toggle = useMutation({
    mutationFn: (on: boolean) => (on ? activateWorkflow(workflowId) : deactivateWorkflow(workflowId)),
    onSuccess: (saved, on) => {
      revision.current = saved.revision;
      setMeta(saved);
      toast.success(on ? `Active · version ${saved.version}` : "Workflow paused");
      void queryClient.invalidateQueries({ queryKey: ["automations"] });
    },
    onError: (error) => toast.error(error.message),
  });

  if (workflow.isError) return <FormAlert error={workflow.error} />;
  if (!definition || !meta || nodeTypes.isPending) return <Skeleton className="h-[70vh]" />;

  const selectedNode = selection?.kind === "node" ? definition.nodes.find((n) => n.id === selection.id) : undefined;
  const results = testRun
    ? Object.fromEntries(testRun.steps.map((s) => [s.node_id, { status: s.status, handle: s.output_handle }]))
    : undefined;
  const busy = saveState === "saving" || saveState === "unsaved";
  const library = GROUPS.map((group) => ({ group, items: (nodeTypes.data ?? []).filter((t) => t.group === group) })).filter(
    (g) => g.items.length,
  );

  return (
    <div className="-mx-6 -my-6 flex h-[calc(100vh-64px)] flex-col lg:-mx-8">
      {/* top bar */}
      <div className="flex flex-wrap items-center gap-3 border-b border-border bg-surface px-4 py-2.5">
        <Button variant="ghost" size="icon-sm" asChild aria-label="Back to automations">
          <Link href="/automations">
            <ArrowLeft aria-hidden="true" />
          </Link>
        </Button>
        <input
          aria-label="Workflow name"
          className="min-w-0 max-w-sm flex-1 rounded-control border border-transparent px-2 py-1 text-card-title font-semibold hover:border-border focus:border-primary focus:outline-none"
          value={name}
          maxLength={120}
          disabled={readOnly}
          onChange={(e) => {
            setName(e.target.value);
            if (e.target.value.trim()) queueSave({ name: e.target.value.trim() });
          }}
        />
        <WorkflowStatusBadge status={meta.status} />
        {meta.version ? <span className="text-label text-ink-muted">v{meta.version}</span> : null}
        <SaveIndicator state={saveState} onReload={() => window.location.reload()} />
        <div className="ml-auto flex items-center gap-2">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant={errors.length ? "destructive-outline" : "secondary"} size="sm">
                {errors.length ? <CircleAlert aria-hidden="true" /> : <Check aria-hidden="true" />}
                {errors.length ? `${errors.length} issue${errors.length > 1 ? "s" : ""}` : "No issues"}
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-80">
              <DropdownMenuLabel>Validation</DropdownMenuLabel>
              {issues.length === 0 ? <p className="px-2 py-1.5 text-table text-ink-muted">Everything looks good.</p> : null}
              {issues.map((issue, i) => (
                <DropdownMenuItem
                  key={`${issue.message}-${i}`}
                  onSelect={() => issue.node_id && setSelection({ kind: "node", id: issue.node_id })}
                >
                  <span className={cn("mt-1 size-2 shrink-0 rounded-full", issue.severity === "error" ? "bg-danger" : "bg-warning")} />
                  <span className="whitespace-normal">{issue.message}</span>
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => {
              setSelection(null);
              setPanelTab("test");
            }}
          >
            <FlaskConical aria-hidden="true" /> Test
          </Button>
          <Button variant="ghost" size="sm" asChild>
            <Link href={`/automations/runs?workflow=${workflowId}`}>
              <History aria-hidden="true" /> Runs
            </Link>
          </Button>
          {meta.status === "active" && meta.has_unpublished_changes && !readOnly ? (
            <Button size="sm" disabled={busy || errors.length > 0} loading={toggle.isPending} onClick={() => toggle.mutate(true)}>
              <Rocket aria-hidden="true" /> Publish changes
            </Button>
          ) : null}
          {!readOnly ? (
            <label
              className="flex items-center gap-2 rounded-control border border-border px-2.5 py-1 text-table font-medium"
              title={errors.length ? "Fix the issues before activating" : undefined}
            >
              Active
              <Switch
                checked={meta.status === "active"}
                disabled={toggle.isPending || busy || (meta.status !== "active" && errors.length > 0)}
                onCheckedChange={(on) => toggle.mutate(on)}
              />
            </label>
          ) : null}
        </div>
      </div>
      {meta.status === "active" && meta.has_unpublished_changes ? (
        <div className="flex items-center gap-2 border-b border-warning-bg bg-warning-bg/60 px-4 py-1.5 text-table text-warning-ink">
          <AlertTriangle className="size-4" aria-hidden="true" />
          Runs still use version {meta.version}. Your edits go live when you press Publish changes.
        </div>
      ) : null}

      <div className="flex min-h-0 flex-1">
        {/* node library */}
        {!readOnly ? (
          <aside className="hidden w-60 shrink-0 overflow-y-auto border-r border-border bg-surface p-3 md:block" aria-label="Step library">
            <p className="mb-2 px-1 text-label text-ink-muted">Drag onto the canvas, or click to add after the selected step.</p>
            {library.map(({ group, items }) => (
              <div key={group} className="mb-3">
                <p className="mb-1 px-1 text-label font-medium uppercase tracking-[0.04em] text-ink-muted">{group}</p>
                {items.map((t) => (
                  <button
                    key={t.key}
                    type="button"
                    draggable
                    onDragStart={(e) => {
                      e.dataTransfer.setData(DRAG_MIME, t.key);
                      e.dataTransfer.effectAllowed = "copy";
                    }}
                    onClick={() => addNode(t.key)}
                    className="flex w-full cursor-grab items-center gap-2 rounded-control px-2 py-1.5 text-left text-table hover:bg-subtle"
                    title={t.description}
                  >
                    <span className={cn("flex size-6 shrink-0 items-center justify-center rounded-badge", KIND_STYLES[t.kind].chip)}>
                      <NodeIcon type={t.key} className="size-3.5" />
                    </span>
                    <span className="truncate">{t.label}</span>
                  </button>
                ))}
              </div>
            ))}
          </aside>
        ) : null}

        {/* canvas */}
        <div className="relative min-w-0 flex-1 overflow-auto bg-canvas">
          <Canvas
            definition={definition}
            types={types}
            issues={byNode}
            readOnly={readOnly}
            selection={selection}
            lookup={lookup}
            results={results}
            onSelect={setSelection}
            onChange={change}
            onDropType={(key, position) => addNode(key, position)}
            onInvalid={(reason) => toast.error(reason)}
          />
          {definition.nodes.length === 0 ? (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center p-6">
              <div className="pointer-events-auto max-w-md">
                <EmptyState
                  icon={Zap}
                  title="Start with a trigger"
                  description="What should start this workflow? Pick one, then add steps after it."
                  action={
                    !readOnly ? (
                      <div className="flex flex-wrap justify-center gap-2">
                        {(nodeTypes.data ?? [])
                          .filter((t) => t.kind === "trigger")
                          .slice(0, 4)
                          .map((t) => (
                            <Button key={t.key} variant="secondary" size="sm" onClick={() => addNode(t.key, { x: 80, y: 200 })}>
                              {t.label}
                            </Button>
                          ))}
                      </div>
                    ) : undefined
                  }
                />
              </div>
            </div>
          ) : null}
        </div>

        {/* right panel */}
        <aside className="hidden w-[360px] shrink-0 border-l border-border bg-surface lg:flex lg:flex-col" aria-label="Settings">
          {selectedNode ? (
            <NodeSettings
              key={selectedNode.id}
              node={selectedNode}
              type={types[selectedNode.type]}
              issues={byNode[selectedNode.id] ?? []}
              readOnly={readOnly}
              choices={choices}
              result={testRun?.steps.find((s) => s.node_id === selectedNode.id)}
              onChange={(node) => change({ ...definition, nodes: definition.nodes.map((n) => (n.id === node.id ? node : n)) })}
              onDelete={deleteSelection}
              onManageGroups={() => setGroupsOpen(true)}
            />
          ) : (
            <Tabs value={panelTab} onValueChange={setPanelTab} className="flex min-h-0 flex-1 flex-col">
              <TabsList className="px-5">
                <TabsTrigger value="workflow">Workflow</TabsTrigger>
                <TabsTrigger value="test">Test</TabsTrigger>
              </TabsList>
              <TabsContent value="workflow" className="min-h-0 flex-1 overflow-y-auto px-5 py-4 text-table">
                <label htmlFor="wf-description" className="mb-1.5 block font-medium">
                  Description
                </label>
                <Textarea
                  id="wf-description"
                  rows={3}
                  maxLength={500}
                  disabled={readOnly}
                  value={description}
                  onChange={(e) => {
                    setDescription(e.target.value);
                    queueSave({ description: e.target.value.trim() || null });
                  }}
                />
                <h3 className="mb-1.5 mt-5 font-semibold">Versions</h3>
                {meta.versions.length === 0 ? (
                  <p className="text-ink-muted">Not activated yet. Activating saves version 1.</p>
                ) : (
                  <ul className="flex flex-col gap-1">
                    {meta.versions.map((v) => (
                      <li key={v.version} className="flex justify-between">
                        <span>
                          v{v.version}
                          {v.version === meta.version ? (
                            <Badge tone="green" className="ml-2">
                              Live
                            </Badge>
                          ) : null}
                        </span>
                        <span className="text-ink-muted">
                          {formatRelative(v.created_at)}
                          {v.published_by ? ` · ${v.published_by.full_name}` : ""}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
                <h3 className="mb-1.5 mt-5 font-semibold">How it works</h3>
                <ul className="list-disc space-y-1 pl-5 text-ink-secondary">
                  <li>Edits are saved as a draft automatically.</li>
                  <li>Activating freezes the draft as a new version. Runs already going keep their version.</li>
                  <li>Emails are only sent after a person approves them.</li>
                  <li>Failed steps are retried 3 times (30 s, 2 min, 10 min); then you can retry the run by hand.</li>
                </ul>
              </TabsContent>
              <TabsContent value="test" className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
                <TestPanel
                  workflowId={workflowId}
                  disabledReason={
                    readOnly
                      ? "Only Admins and the Owner can run tests."
                      : busy
                        ? "Saving your changes…"
                        : errors.length
                          ? "Fix the issues first."
                          : null
                  }
                  result={testRun}
                  onResult={setTestRun}
                />
              </TabsContent>
            </Tabs>
          )}
        </aside>
      </div>
      <GroupsDialog open={groupsOpen} onOpenChange={setGroupsOpen} />
    </div>
  );
}

function SaveIndicator({ state, onReload }: { state: SaveState; onReload: () => void }) {
  if (state === "conflict") {
    return (
      <span className="flex items-center gap-1.5 text-label text-danger-ink">
        Someone else saved this workflow.
        <button type="button" className="cursor-pointer underline" onClick={onReload}>
          Reload
        </button>
      </span>
    );
  }
  const text = { saved: "Saved", unsaved: "Unsaved changes", saving: "Saving…", error: "Couldn't save, retrying…" }[state];
  return (
    <span className={cn("flex items-center gap-1 text-label", state === "error" ? "text-danger-ink" : "text-ink-muted")} aria-live="polite">
      {state === "saving" ? <Loader2 className="size-3 animate-spin" aria-hidden="true" /> : null}
      {state === "saved" ? <Check className="size-3" aria-hidden="true" /> : null}
      {text}
    </span>
  );
}
