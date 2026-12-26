import { apiRequest } from "./api";
import type { MemberRef } from "./leads";

export type WorkflowStatus = "draft" | "active" | "paused";
export type RunStatus = "running" | "waiting_for_approval" | "completed" | "failed" | "cancelled";
export type StepStatus = "pending" | "running" | "waiting" | "completed" | "failed" | "skipped" | "cancelled";
export type NodeKind = "trigger" | "condition" | "ai" | "action" | "approval" | "flow";
export type FieldType =
  | "text"
  | "textarea"
  | "number"
  | "select"
  | "boolean"
  | "member"
  | "group"
  | "stage"
  | "rules"
  | "time";

export interface FieldSpec {
  key: string;
  label: string;
  type: FieldType;
  required: boolean;
  help: string | null;
  options: { value: string; label: string }[];
  min: number | null;
  max: number | null;
  show_if: { key: string; value: string } | null;
}

export interface ConditionExtra {
  fields: Record<string, { label: string; kind: "number" | "select" | "text" | "boolean"; options: [string, string][] }>;
  operators: Record<string, string[]>;
  operator_labels: Record<string, string>;
}

export interface NodeType {
  key: string;
  kind: NodeKind;
  label: string;
  description: string;
  group: string;
  handles: string[];
  fields: FieldSpec[];
  default_config: Record<string, unknown>;
  dev_only: boolean;
  extra: Partial<ConditionExtra> & Record<string, unknown>;
}

export interface WorkflowNode {
  id: string;
  type: string;
  label?: string | null;
  position: { x: number; y: number };
  config: Record<string, unknown>;
}

export interface WorkflowEdge {
  id: string;
  source: string;
  target: string;
  handle: string;
}

export interface Definition {
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
}

export interface Issue {
  message: string;
  node_id: string | null;
  severity: "error" | "warning";
}

export interface WorkflowItem {
  id: string;
  name: string;
  description: string | null;
  status: WorkflowStatus;
  trigger_type: string | null;
  trigger_label: string | null;
  version: number | null;
  runs_7d: number;
  failed_7d: number;
  success_rate: number | null;
  last_run_at: string | null;
  last_run_status: RunStatus | null;
  created_by: MemberRef | null;
  updated_at: string;
}

export interface WorkflowDetail extends WorkflowItem {
  draft_definition: Definition;
  revision: number;
  issues: Issue[];
  has_unpublished_changes: boolean;
  versions: { version: number; created_at: string; published_by: MemberRef | null }[];
  can_manage: boolean;
}

export interface WorkflowStats {
  total: number;
  active: number;
  runs_today: number;
  success_rate_7d: number | null;
  failed_open: number;
  waiting_for_approval: number;
}

export interface Template {
  key: string;
  name: string;
  description: string;
  trigger: string;
  steps: number;
  node_types: string[];
}

export interface RunItem {
  id: string;
  workflow_id: string;
  workflow_name: string;
  lead: { id: string; full_name: string } | null;
  status: RunStatus;
  is_test: boolean;
  version_number: number | null;
  trigger_type: string;
  started_at: string;
  finished_at: string | null;
  error_summary: string | null;
  steps_done: number;
  steps_total: number;
}

export interface StepRun {
  id: string;
  node_id: string;
  node_type: string;
  label: string;
  status: StepStatus;
  attempt: number;
  max_attempts: number;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  output_handle: string | null;
  error_code: string | null;
  error_message: string | null;
  error_help: string | null;
  technical_details: string | null;
  attempt_log: { attempt: number; at: string; code: string; message: string }[];
  idempotency_key: string;
  run_at: string;
  started_at: string | null;
  finished_at: string | null;
  waiting_for_approval: boolean;
  can_decide: boolean;
}

export interface RunDetail extends RunItem {
  definition: Definition;
  trigger_payload: Record<string, unknown>;
  steps: StepRun[];
  previous_runs: RunItem[];
  can_retry: boolean;
  can_cancel: boolean;
  show_technical: boolean;
}

export interface AssignmentGroup {
  id: string;
  name: string;
  members: MemberRef[];
}

export type WorkflowTab = "all" | "active" | "draft" | "paused" | "failed";

export const RUN_STATUS_LABELS: Record<RunStatus, string> = {
  running: "Running",
  waiting_for_approval: "Waiting for approval",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const STEP_STATUS_LABELS: Record<StepStatus, string> = {
  pending: "Queued",
  running: "Running",
  waiting: "Waiting",
  completed: "Done",
  failed: "Failed",
  skipped: "Skipped",
  cancelled: "Cancelled",
};

export const WORKFLOW_STATUS_LABELS: Record<WorkflowStatus, string> = {
  draft: "Draft",
  active: "Active",
  paused: "Paused",
};

export const getWorkflowStats = () => apiRequest<WorkflowStats>("/workflows/stats");
export const listWorkflows = (tab: WorkflowTab) => apiRequest<WorkflowItem[]>(`/workflows?tab=${tab}`);
export const getWorkflow = (id: string) => apiRequest<WorkflowDetail>(`/workflows/${id}`);
export const createWorkflow = (body: { name?: string; template_key?: string }) =>
  apiRequest<WorkflowDetail>("/workflows", { method: "POST", json: body });
export const updateWorkflow = (
  id: string,
  body: { revision: number; name?: string; description?: string | null; definition?: Definition },
) => apiRequest<WorkflowDetail>(`/workflows/${id}`, { method: "PATCH", json: body });
export const activateWorkflow = (id: string) =>
  apiRequest<WorkflowDetail>(`/workflows/${id}/activate`, { method: "POST" });
export const deactivateWorkflow = (id: string) =>
  apiRequest<WorkflowDetail>(`/workflows/${id}/deactivate`, { method: "POST" });
export const duplicateWorkflow = (id: string) =>
  apiRequest<WorkflowDetail>(`/workflows/${id}/duplicate`, { method: "POST" });
export const deleteWorkflow = (id: string) => apiRequest<null>(`/workflows/${id}`, { method: "DELETE" });
export const testWorkflow = (id: string, leadId: string) =>
  apiRequest<RunDetail>(`/workflows/${id}/test`, { method: "POST", json: { lead_id: leadId } });
export const getNodeTypes = () => apiRequest<NodeType[]>("/workflows/node-types");
export const getTemplates = () => apiRequest<Template[]>("/workflow-templates");

export const listRuns = (params: {
  workflow_id?: string;
  status?: RunStatus;
  lead_id?: string;
  include_tests?: boolean;
  page?: number;
}) => {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") query.set(key, String(value));
  }
  return apiRequest<{ items: RunItem[]; total: number }>(`/workflow-runs?${query.toString()}`);
};
export const getRun = (id: string) => apiRequest<RunDetail>(`/workflow-runs/${id}`);
export const retryRun = (id: string) => apiRequest<RunDetail>(`/workflow-runs/${id}/retry`, { method: "POST" });
export const cancelRun = (id: string) => apiRequest<RunDetail>(`/workflow-runs/${id}/cancel`, { method: "POST" });
export const decideStep = (runId: string, stepId: string, decision: "approved" | "rejected", comment?: string) =>
  apiRequest<RunDetail>(`/workflow-runs/${runId}/steps/${stepId}/decision`, {
    method: "POST",
    json: { decision, comment: comment || null },
  });

export const listGroups = () => apiRequest<AssignmentGroup[]>("/assignment-groups");
export const saveGroup = (body: { name: string; member_ids: string[] }, id?: string) =>
  apiRequest<AssignmentGroup>(id ? `/assignment-groups/${id}` : "/assignment-groups", {
    method: id ? "PUT" : "POST",
    json: body,
  });
export const deleteGroup = (id: string) => apiRequest<null>(`/assignment-groups/${id}`, { method: "DELETE" });

export const getDevFlags = () =>
  apiRequest<{ available: boolean; simulate_email_outage: boolean }>("/integrations/dev-flags");
export const setDevFlags = (simulate_email_outage: boolean) =>
  apiRequest<{ available: boolean; simulate_email_outage: boolean }>("/integrations/dev-flags", {
    method: "PATCH",
    json: { simulate_email_outage },
  });
