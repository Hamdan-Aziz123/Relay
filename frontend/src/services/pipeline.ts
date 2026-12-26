/** Pipeline board, stage moves and pipeline settings (backend: app/api/routes/pipeline.py). */

import { apiRequest } from "./api";
import type { MemberRef, Pipeline, Priority, LeadSource, Stage } from "./leads";

export type BoardSort = "last_activity" | "created" | "value" | "score" | "manual";

export const BOARD_SORT_LABELS: Record<BoardSort, string> = {
  last_activity: "Last activity",
  created: "Newest",
  value: "Deal value",
  score: "AI score",
  manual: "Manual order",
};

export interface BoardCard {
  id: string;
  stage_id: string;
  version: number;
  full_name: string;
  score: number | null;
  qualification_status: string;
  priority: Priority | null;
  interest: string | null;
  location: string | null;
  source: LeadSource;
  deal_value: number | null;
  currency: string;
  owner: MemberRef | null;
  last_activity_at: string;
  next_follow_up_at: string | null;
  next_follow_up_note: string | null;
}

export interface BoardColumn {
  stage: Stage;
  count: number;
  total_value: number;
  cards: BoardCard[];
  next_offset: number | null;
}

export interface Board {
  pipeline: Pipeline;
  pipelines: { id: string; name: string; is_default: boolean }[];
  columns: BoardColumn[];
  total_count: number;
  total_value: number;
  currency: string;
  lost_reasons: string[];
}

export interface BoardQuery {
  pipeline_id?: string;
  q?: string;
  owner?: string[];
  priority?: Priority[];
  created_from?: string;
  sort: BoardSort;
}

export interface StageMoveResult {
  card: BoardCard;
  from_stage: Stage;
  to_stage: Stage;
  previous_lost_reason: string | null;
  previous_lost_details: string | null;
}

export interface PipelineAdmin extends Pipeline {
  is_default: boolean;
  lead_counts: Record<string, number>;
}

function query(params: Record<string, unknown>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) for (const item of value) search.append(key, String(item));
    else search.set(key, String(value));
  }
  return search.toString();
}

export const getBoard = (params: BoardQuery) => apiRequest<Board>(`/pipeline?${query({ ...params })}`);

export const getColumnPage = (stageId: string, params: BoardQuery, offset: number) =>
  apiRequest<{ cards: BoardCard[]; next_offset: number | null }>(
    `/pipeline/columns/${stageId}?${query({ ...params, pipeline_id: undefined, offset })}`,
  );

export const moveLead = (
  leadId: string,
  body: {
    stage_id: string;
    version: number;
    lost_reason?: string | null;
    lost_details?: string | null;
    after_id?: string | null;
    before_id?: string | null;
  },
) => apiRequest<StageMoveResult>(`/leads/${leadId}/stage`, { method: "PATCH", json: body });

export const reopenLead = (leadId: string, body: { version: number; stage_id?: string }) =>
  apiRequest<StageMoveResult>(`/leads/${leadId}/reopen`, { method: "POST", json: body });

export const getManagedPipelines = () => apiRequest<PipelineAdmin[]>("/pipelines/manage");
export const createPipeline = (name: string) =>
  apiRequest<Pipeline>("/pipelines", { method: "POST", json: { name } });
export const updatePipeline = (id: string, body: { name?: string; is_default?: true }) =>
  apiRequest<null>(`/pipelines/${id}`, { method: "PATCH", json: body });
export const deletePipeline = (id: string) => apiRequest<null>(`/pipelines/${id}`, { method: "DELETE" });
export const addStage = (pipelineId: string, body: { name: string; color: string }) =>
  apiRequest<null>(`/pipelines/${pipelineId}/stages`, { method: "POST", json: body });
export const reorderStages = (pipelineId: string, stageIds: string[]) =>
  apiRequest<null>(`/pipelines/${pipelineId}/stage-order`, { method: "PUT", json: { stage_ids: stageIds } });
export const updateStage = (stageId: string, body: { name?: string; color?: string }) =>
  apiRequest<null>(`/pipeline-stages/${stageId}`, { method: "PATCH", json: body });
export const deleteStage = (stageId: string) => apiRequest<null>(`/pipeline-stages/${stageId}`, { method: "DELETE" });
