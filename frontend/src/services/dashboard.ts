import { apiRequest } from "./api";
import type { NextAction } from "./leads";

export type DashboardRange = "7d" | "30d" | "90d" | "365d";

export interface Kpi {
  key: string;
  label: string;
  value: number;
  previous: number | null;
  delta_pct: number | null;
  unit: "count" | "pkr" | "percent";
}

export interface DashboardOverview {
  range: DashboardRange;
  period_start: string;
  period_end: string;
  scope: "all" | "assigned";
  timezone: string;
  currency: string;
  kpis: Kpi[];
  weekly: { week_start: string; new: number; qualified: number; won: number }[];
  pipeline_name: string | null;
  pipeline: { stage_id: string; name: string; kind: string; color: string; count: number; value: number }[];
  sources: { source: string; count: number }[];
  recent_activity: { lead_id: string; lead_name: string; summary: string; actor: string | null; type: string; created_at: string }[];
  ai: { tasks: number; succeeded: number; needs_review: number; failed: number; avg_duration_ms: number | null; qualified_leads: number };
  workflows: {
    runs: number;
    completed: number;
    failed: number;
    failed_open: number;
    waiting_for_approval: number;
    recent_failures: { run_id: string; workflow_name: string; lead_name: string | null; error_summary: string | null; started_at: string }[];
  } | null;
  next_actions: { lead_id: string; lead_name: string; owner_name: string | null; action: NextAction }[];
  generated_at: string;
}

export const getDashboard = (range: DashboardRange) => apiRequest<DashboardOverview>(`/dashboard/overview?range=${range}`);
export const dashboardCsvUrl = (range: DashboardRange) => `/api/v1/dashboard/export.csv?range=${range}`;
