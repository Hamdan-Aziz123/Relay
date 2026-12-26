/**
 * Pure helpers for the workflow builder: geometry, connection rules and short
 * node summaries. The server validates again on every save; these rules only
 * give instant feedback while dragging (BuilderStates board: invalid connection).
 */
import type { Definition, Issue, NodeKind, NodeType, WorkflowNode } from "@/services/workflows";

export const NODE_W = 236;
const HEADER_H = 64;
const HANDLE_GAP = 24;

export const KIND_STYLES: Record<NodeKind, { label: string; bar: string; chip: string; icon: string }> = {
  trigger: { label: "Trigger", bar: "bg-primary", chip: "bg-info-bg text-info-ink", icon: "text-primary" },
  ai: { label: "AI", bar: "bg-ai", chip: "bg-ai-tint text-ai-ink", icon: "text-ai" },
  condition: { label: "Condition", bar: "bg-warning", chip: "bg-warning-bg text-warning-ink", icon: "text-warning-ink" },
  approval: { label: "Approval", bar: "bg-warning", chip: "bg-warning-bg text-warning-ink", icon: "text-warning-ink" },
  action: { label: "Action", bar: "bg-success", chip: "bg-success-bg text-success-ink", icon: "text-success-ink" },
  flow: { label: "Flow", bar: "bg-ink-muted", chip: "bg-subtle text-ink-secondary", icon: "text-ink-secondary" },
};

export const HANDLE_LABELS: Record<string, string> = {
  out: "",
  yes: "Yes",
  no: "No",
  missing: "Missing",
  approved: "Approved",
  rejected: "Rejected",
};

export function nodeHeight(type: NodeType | undefined): number {
  const outputs = type?.handles.length ?? 1;
  return outputs > 1 ? HEADER_H + 8 + outputs * HANDLE_GAP : HEADER_H + 12;
}

/** Where an output handle sits (canvas coordinates). */
export function outputPoint(node: WorkflowNode, type: NodeType | undefined, handle: string) {
  const handles = type?.handles ?? ["out"];
  const height = nodeHeight(type);
  if (handles.length === 1) return { x: node.position.x + NODE_W, y: node.position.y + height / 2 };
  const index = Math.max(0, handles.indexOf(handle));
  return { x: node.position.x + NODE_W, y: node.position.y + HEADER_H + 8 + index * HANDLE_GAP + HANDLE_GAP / 2 };
}

export function handleOffset(type: NodeType | undefined, index: number): number {
  const handles = type?.handles ?? ["out"];
  if (handles.length === 1) return nodeHeight(type) / 2;
  return HEADER_H + 8 + index * HANDLE_GAP + HANDLE_GAP / 2;
}

export function inputPoint(node: WorkflowNode, type: NodeType | undefined) {
  return { x: node.position.x, y: node.position.y + Math.min(nodeHeight(type) / 2, 38) };
}

export function edgePath(x1: number, y1: number, x2: number, y2: number): string {
  const bend = Math.max(48, Math.abs(x2 - x1) / 2);
  return `M ${x1} ${y1} C ${x1 + bend} ${y1}, ${x2 - bend} ${y2}, ${x2} ${y2}`;
}

export function newNodeId(definition: Definition): string {
  const numbers = definition.nodes
    .map((n) => /^n(\d+)$/.exec(n.id)?.[1])
    .filter((v): v is string => Boolean(v))
    .map(Number);
  return `n${(numbers.length ? Math.max(...numbers) : 0) + 1}`;
}

function reaches(definition: Definition, from: string, to: string): boolean {
  const seen = new Set<string>();
  const stack = [from];
  while (stack.length) {
    const current = stack.pop()!;
    if (current === to) return true;
    if (seen.has(current)) continue;
    seen.add(current);
    for (const e of definition.edges) if (e.source === current) stack.push(e.target);
  }
  return false;
}

export type ConnectResult = { ok: true } | { ok: false; reason: string };

export function canConnect(
  definition: Definition,
  types: Record<string, NodeType>,
  source: string,
  handle: string,
  target: string,
): ConnectResult {
  if (source === target) return { ok: false, reason: "A step can't connect to itself." };
  const targetNode = definition.nodes.find((n) => n.id === target);
  const sourceNode = definition.nodes.find((n) => n.id === source);
  if (!targetNode || !sourceNode) return { ok: false, reason: "That step no longer exists." };
  if (types[targetNode.type]?.kind === "trigger") return { ok: false, reason: "Nothing can lead into the trigger." };
  if (definition.edges.some((e) => e.source === source && e.target === target && e.handle === handle)) {
    return { ok: false, reason: "These steps are already connected." };
  }
  if (reaches(definition, target, source)) {
    return { ok: false, reason: "That would make a loop. Workflows must flow one way." };
  }
  return { ok: true };
}

export function issuesByNode(issues: Issue[]): Record<string, Issue[]> {
  const out: Record<string, Issue[]> = {};
  for (const issue of issues) {
    if (!issue.node_id) continue;
    (out[issue.node_id] ??= []).push(issue);
  }
  return out;
}

const UNIT_SINGULAR: Record<string, string> = { minutes: "minute", hours: "hour", days: "day" };

/** One short line under the node title, e.g. "Score ≥ 60" or "Daily at 09:00". */
export function summarize(
  node: WorkflowNode,
  type: NodeType | undefined,
  lookup: { condition?: NodeType; stages?: Record<string, string>; members?: Record<string, string>; groups?: Record<string, string> } = {},
): string {
  const c = node.config as Record<string, unknown>;
  if (!type) return "Unknown step";
  switch (type.key) {
    case "condition.check": {
      const extra = lookup.condition?.extra ?? type.extra;
      const rules = (c.rules as { field: string; operator: string; value: unknown }[] | undefined) ?? [];
      if (!rules.length) return "Add a rule";
      const text = rules.map((r) => {
        const field = extra.fields?.[r.field];
        const op = extra.operator_labels?.[r.operator] ?? r.operator;
        if (field?.kind === "boolean") return `${field.label} ${op}`;
        let value = Array.isArray(r.value) ? r.value.join(", ") : String(r.value ?? "");
        const stageName = r.field === "stage" ? lookup.stages?.[value] : undefined;
        if (stageName) value = stageName;
        return `${field?.label ?? r.field} ${op} ${value}`;
      });
      return text.join(c.match === "any" ? " or " : " and ");
    }
    case "trigger.schedule":
      return c.frequency === "hourly" ? "Every hour" : `Daily at ${String(c.time ?? "09:00")}`;
    case "trigger.lead_created":
      return c.source && c.source !== "any" ? `Source: ${String(c.source)}` : "Any source";
    case "trigger.stage_changed":
      return c.to_stage_id ? `To ${lookup.stages?.[String(c.to_stage_id)] ?? "a stage"}` : "Any stage";
    case "trigger.priority_changed":
      return c.to && c.to !== "any" ? `To ${String(c.to)}` : "Any priority";
    case "flow.delay": {
      const amount = Number(c.amount ?? 1);
      const unit = String(c.unit ?? "hours");
      return `Wait ${amount} ${amount === 1 ? UNIT_SINGULAR[unit] ?? unit : unit}`;
    }
    case "flow.approval":
      return `${c.approver_role === "admin" ? "Admin or Owner" : "Manager or above"} · ${String(c.timeout_hours ?? 24)} h`;
    case "action.notify":
      return String(c.title ?? "");
    case "action.add_note":
      return String(c.body ?? "");
    case "action.set_priority":
      return `Set to ${String(c.priority ?? "high")}`;
    case "action.update_stage":
      return c.stage_id ? `Move to ${lookup.stages?.[String(c.stage_id)] ?? "stage"}` : "Pick a stage";
    case "action.assign_lead":
      if (c.mode === "member") return c.member_id ? `To ${lookup.members?.[String(c.member_id)] ?? "a person"}` : "Pick a person";
      return c.group_id ? `Round-robin · ${lookup.groups?.[String(c.group_id)] ?? "group"}` : "Pick a group";
    default:
      return type.description;
  }
}

export function canvasSize(definition: Definition): { width: number; height: number } {
  let width = 1400;
  let height = 760;
  for (const n of definition.nodes) {
    width = Math.max(width, n.position.x + NODE_W + 360);
    height = Math.max(height, n.position.y + 300);
  }
  return { width, height };
}

/** A free spot to the right of the selected (or last) node. */
export function nextPosition(definition: Definition, after?: string): { x: number; y: number } {
  const anchor = definition.nodes.find((n) => n.id === after) ?? definition.nodes.at(-1);
  if (!anchor) return { x: 60, y: 200 };
  let position = { x: anchor.position.x + NODE_W + 64, y: anchor.position.y };
  while (definition.nodes.some((n) => Math.abs(n.position.x - position.x) < 40 && Math.abs(n.position.y - position.y) < 60)) {
    position = { x: position.x, y: position.y + 120 };
  }
  return position;
}
