"use client";

import { Trash2 } from "lucide-react";
import { useCallback, useRef, useState } from "react";

import { cn } from "@/lib/utils";
import {
  HANDLE_LABELS,
  KIND_STYLES,
  NODE_W,
  canConnect,
  canvasSize,
  edgePath,
  handleOffset,
  inputPoint,
  nodeHeight,
  outputPoint,
  summarize,
} from "@/lib/workflow-graph";
import type { Definition, Issue, NodeType, StepStatus, WorkflowNode } from "@/services/workflows";

import { NodeIcon } from "../node-icon";

export const DRAG_MIME = "application/x-relay-node";

type Selection = { kind: "node"; id: string } | { kind: "edge"; id: string } | null;

interface Props {
  definition: Definition;
  types: Record<string, NodeType>;
  issues: Record<string, Issue[]>;
  readOnly: boolean;
  selection: Selection;
  lookup: Parameters<typeof summarize>[2];
  /** Step results from the last test run, shown as small badges on the nodes. */
  results?: Record<string, { status: StepStatus; handle: string | null }>;
  onSelect: (selection: Selection) => void;
  onChange: (definition: Definition) => void;
  onDropType: (typeKey: string, position: { x: number; y: number }) => void;
  onInvalid: (reason: string) => void;
}

const RESULT_STYLES: Partial<Record<StepStatus, string>> = {
  completed: "bg-success-bg text-success-ink",
  failed: "bg-danger-bg text-danger-ink",
  waiting: "bg-warning-bg text-warning-ink",
  pending: "bg-subtle text-ink-secondary",
};

/**
 * The builder canvas (Builder + BuilderStates boards). Plain HTML + SVG, no
 * graph library: nodes are positioned boxes, edges are SVG curves. Drag a node
 * by its body, drag from a right-hand dot to another node to connect, click a
 * line to select it, Delete removes the selection.
 */
export function Canvas({
  definition,
  types,
  issues,
  readOnly,
  selection,
  lookup,
  results,
  onSelect,
  onChange,
  onDropType,
  onInvalid,
}: Props) {
  const surface = useRef<HTMLDivElement>(null);
  const [drag, setDrag] = useState<{ id: string; dx: number; dy: number; x: number; y: number } | null>(null);
  const [link, setLink] = useState<{ source: string; handle: string; x: number; y: number } | null>(null);
  const [badLink, setBadLink] = useState<string | null>(null);
  const size = canvasSize(definition);

  const toCanvas = useCallback((clientX: number, clientY: number) => {
    const rect = surface.current!.getBoundingClientRect();
    return { x: clientX - rect.left, y: clientY - rect.top };
  }, []);

  const nodes = definition.nodes.map((n) =>
    drag && n.id === drag.id ? { ...n, position: { x: drag.x, y: drag.y } } : n,
  );
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));

  function startDrag(event: React.PointerEvent, node: WorkflowNode) {
    if (readOnly || event.button !== 0) return;
    const point = toCanvas(event.clientX, event.clientY);
    (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
    setDrag({ id: node.id, dx: point.x - node.position.x, dy: point.y - node.position.y, x: node.position.x, y: node.position.y });
  }

  function moveDrag(event: React.PointerEvent) {
    if (drag) {
      const point = toCanvas(event.clientX, event.clientY);
      setDrag({
        ...drag,
        x: Math.max(8, Math.round((point.x - drag.dx) / 8) * 8),
        y: Math.max(8, Math.round((point.y - drag.dy) / 8) * 8),
      });
    } else if (link) {
      const point = toCanvas(event.clientX, event.clientY);
      setLink({ ...link, x: point.x, y: point.y });
    }
  }

  function endDrag(event: React.PointerEvent) {
    if (drag) {
      const original = definition.nodes.find((n) => n.id === drag.id);
      if (original && (original.position.x !== drag.x || original.position.y !== drag.y)) {
        onChange({
          ...definition,
          nodes: definition.nodes.map((n) => (n.id === drag.id ? { ...n, position: { x: drag.x, y: drag.y } } : n)),
        });
      }
      setDrag(null);
    }
    if (link) {
      const element = document.elementFromPoint(event.clientX, event.clientY);
      const target = element?.closest<HTMLElement>("[data-node-id]")?.dataset.nodeId;
      if (target && target !== link.source) {
        const result = canConnect(definition, types, link.source, link.handle, target);
        if (result.ok) {
          onChange({
            ...definition,
            edges: [
              ...definition.edges,
              { id: `e-${link.source}-${link.handle}-${target}`, source: link.source, target, handle: link.handle },
            ],
          });
        } else {
          setBadLink(target);
          onInvalid(result.reason);
          window.setTimeout(() => setBadLink(null), 1200);
        }
      }
      setLink(null);
    }
  }

  function startLink(event: React.PointerEvent, node: WorkflowNode, handle: string) {
    if (readOnly) return;
    event.stopPropagation();
    surface.current?.setPointerCapture(event.pointerId);
    const point = outputPoint(node, types[node.type], handle);
    setLink({ source: node.id, handle, x: point.x, y: point.y });
  }

  return (
    <div
      ref={surface}
      className="relative bg-[radial-gradient(circle,var(--color-border)_1px,transparent_1px)] [background-size:16px_16px]"
      style={{ width: size.width, height: size.height }}
      onPointerMove={moveDrag}
      onPointerUp={endDrag}
      onPointerDown={(e) => {
        if (e.target === surface.current) onSelect(null);
      }}
      onDragOver={(e) => {
        if (!readOnly && e.dataTransfer.types.includes(DRAG_MIME)) e.preventDefault();
      }}
      onDrop={(e) => {
        const key = e.dataTransfer.getData(DRAG_MIME);
        if (!key || readOnly) return;
        e.preventDefault();
        const point = toCanvas(e.clientX, e.clientY);
        onDropType(key, { x: Math.max(8, Math.round((point.x - NODE_W / 2) / 8) * 8), y: Math.max(8, Math.round((point.y - 30) / 8) * 8) });
      }}
      role="application"
      aria-label="Workflow canvas"
    >
      <svg className="pointer-events-none absolute inset-0" width={size.width} height={size.height} aria-hidden="true">
        {definition.edges.map((edge) => {
          const source = byId[edge.source];
          const target = byId[edge.target];
          if (!source || !target) return null;
          const a = outputPoint(source, types[source.type], edge.handle);
          const b = inputPoint(target, types[target.type]);
          const selected = selection?.kind === "edge" && selection.id === edge.id;
          const path = edgePath(a.x, a.y, b.x, b.y);
          return (
            <g key={edge.id}>
              <path
                d={path}
                fill="none"
                stroke="transparent"
                strokeWidth={14}
                className="pointer-events-auto cursor-pointer"
                onPointerDown={(e) => {
                  e.stopPropagation();
                  onSelect({ kind: "edge", id: edge.id });
                }}
              />
              <path
                d={path}
                fill="none"
                strokeWidth={selected ? 2.5 : 1.75}
                className={cn(
                  selected ? "stroke-primary" : edge.handle === "no" || edge.handle === "rejected" ? "stroke-ink-muted" : "stroke-border-strong",
                )}
                strokeDasharray={edge.handle === "missing" ? "5 4" : undefined}
                markerEnd="url(#relay-arrow)"
              />
            </g>
          );
        })}
        {link ? (
          <path
            d={edgePath(outputPoint(byId[link.source]!, types[byId[link.source]!.type], link.handle).x, outputPoint(byId[link.source]!, types[byId[link.source]!.type], link.handle).y, link.x, link.y)}
            fill="none"
            strokeWidth={2}
            strokeDasharray="6 4"
            className="stroke-primary"
          />
        ) : null}
        <defs>
          <marker id="relay-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" className="fill-border-strong" />
          </marker>
        </defs>
      </svg>

      {nodes.map((node) => {
        const type = types[node.type];
        const kind = type?.kind ?? "action";
        const style = KIND_STYLES[kind];
        const nodeIssues = issues[node.id] ?? [];
        const hasError = nodeIssues.some((i) => i.severity === "error");
        const selected = selection?.kind === "node" && selection.id === node.id;
        const result = results?.[node.id];
        return (
          <div
            key={node.id}
            data-node-id={node.id}
            className={cn(
              "absolute select-none rounded-card border bg-surface shadow-card transition-shadow",
              selected ? "border-primary ring-2 ring-primary/25" : hasError ? "border-danger-border" : "border-border",
              badLink === node.id && "border-danger ring-2 ring-danger/30",
              drag?.id === node.id && "shadow-modal",
              !readOnly && "cursor-grab active:cursor-grabbing",
            )}
            style={{ left: node.position.x, top: node.position.y, width: NODE_W, height: nodeHeight(type) }}
            onPointerDown={(e) => {
              e.stopPropagation();
              onSelect({ kind: "node", id: node.id });
              startDrag(e, node);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") onSelect({ kind: "node", id: node.id });
            }}
            tabIndex={0}
            role="button"
            aria-label={`${type?.label ?? node.type}${hasError ? ", has a problem" : ""}`}
          >
            <span className={cn("absolute inset-y-0 left-0 w-1 rounded-l-card", style.bar)} aria-hidden="true" />
            <div className="flex items-start gap-2.5 py-2.5 pl-4 pr-3">
              <span className={cn("mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-control", style.chip)}>
                <NodeIcon type={node.type} className="size-4" />
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-table font-semibold text-ink">{node.label || type?.label || node.type}</p>
                <p className="truncate text-label text-ink-secondary">{summarize(node, type, lookup)}</p>
              </div>
              {result ? (
                <span className={cn("rounded-full px-1.5 text-[10px] font-medium leading-4", RESULT_STYLES[result.status] ?? "bg-subtle")}>
                  {result.handle && result.handle !== "out" ? HANDLE_LABELS[result.handle] ?? result.handle : result.status === "completed" ? "✓" : result.status}
                </span>
              ) : hasError ? (
                <span className="size-2 rounded-full bg-danger" title={nodeIssues[0]?.message} aria-hidden="true" />
              ) : null}
            </div>

            {kind !== "trigger" ? (
              <span
                className="absolute -left-[6px] size-3 rounded-full border-2 border-surface bg-border-strong"
                style={{ top: Math.min(nodeHeight(type) / 2, 38) - 6 }}
                aria-hidden="true"
              />
            ) : null}
            {(type?.handles ?? ["out"]).map((handle, index) => (
              <div key={handle} className="absolute right-0 flex items-center" style={{ top: handleOffset(type, index) - 8 }}>
                {HANDLE_LABELS[handle] ? (
                  <span className="mr-2 text-[11px] font-medium text-ink-secondary">{HANDLE_LABELS[handle]}</span>
                ) : null}
                <button
                  type="button"
                  aria-label={`Connect ${HANDLE_LABELS[handle] || "next step"} from ${type?.label ?? node.type}`}
                  disabled={readOnly}
                  className={cn(
                    "-mr-[7px] size-3.5 rounded-full border-2 border-surface",
                    handle === "no" || handle === "rejected" ? "bg-ink-muted" : handle === "missing" ? "bg-warning" : "bg-primary",
                    !readOnly && "cursor-crosshair hover:scale-125",
                  )}
                  onPointerDown={(e) => startLink(e, node, handle)}
                />
              </div>
            ))}
          </div>
        );
      })}

      {selection?.kind === "edge" && !readOnly ? (
        <EdgeDelete
          definition={definition}
          types={types}
          nodes={byId}
          edgeId={selection.id}
          onDelete={() => {
            onChange({ ...definition, edges: definition.edges.filter((e) => e.id !== selection.id) });
            onSelect(null);
          }}
        />
      ) : null}
    </div>
  );
}

function EdgeDelete({
  definition,
  types,
  nodes,
  edgeId,
  onDelete,
}: {
  definition: Definition;
  types: Record<string, NodeType>;
  nodes: Record<string, WorkflowNode>;
  edgeId: string;
  onDelete: () => void;
}) {
  const edge = definition.edges.find((e) => e.id === edgeId);
  const source = edge ? nodes[edge.source] : undefined;
  const target = edge ? nodes[edge.target] : undefined;
  if (!edge || !source || !target) return null;
  const a = outputPoint(source, types[source.type], edge.handle);
  const b = inputPoint(target, types[target.type]);
  return (
    <button
      type="button"
      onPointerDown={(e) => e.stopPropagation()}
      onClick={onDelete}
      className="absolute flex size-7 -translate-x-1/2 -translate-y-1/2 cursor-pointer items-center justify-center rounded-full border border-border bg-surface text-danger-ink shadow-card hover:bg-danger-bg"
      style={{ left: (a.x + b.x) / 2, top: (a.y + b.y) / 2 }}
      aria-label="Remove this connection"
    >
      <Trash2 className="size-3.5" aria-hidden="true" />
    </button>
  );
}
