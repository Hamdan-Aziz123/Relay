/** AI qualification and AI Agent settings (backend: app/api/routes/ai.py). */

import { apiRequest } from "./api";

export type AITaskStatus = "queued" | "running" | "succeeded" | "needs_review" | "failed";
export type FactorKey = "intent" | "budget" | "timeline" | "contact" | "clarity";
export type RequiredField = "intent" | "budget" | "location" | "timeline" | "property_type" | "contact_phone";

export interface AITask {
  id: string;
  type: string;
  entity_type: string;
  entity_id: string;
  entity_name: string | null;
  status: AITaskStatus;
  trigger: string;
  attempts: number;
  model: string | null;
  prompt_version: string | null;
  error_code: string | null;
  error_message: string | null;
  duration_ms: number | null;
  queued_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface ScoreFactor {
  key: FactorKey;
  label: string;
  weight: number;
  value: number;
  points: number;
  reason: string;
}

export interface Extracted {
  intent: string;
  budget_amount: number | null;
  currency: string | null;
  location: string | null;
  preferred_area: string | null;
  property_type: string | null;
  size: string | null;
  requirements: string | null;
  timeline_text: string | null;
  timeline_months: number | null;
  urgency: string;
  missing_info: string[];
  key_details: string[];
  summary: string;
  next_action: string | null;
}

export interface Qualification {
  id: string;
  status: "completed" | "needs_review";
  score: number;
  priority: "low" | "medium" | "high";
  confidence: number;
  extracted: Extracted;
  field_confidences: Record<string, number>;
  factors: ScoreFactor[];
  summary: string;
  missing_info: string[];
  next_action: string | null;
  review_reasons: string[];
  model: string | null;
  prompt_version: string | null;
  duration_ms: number | null;
  created_at: string;
}

export interface LeadQualification {
  lead_id: string;
  qualification_status: string;
  latest: Qualification | null;
  history: Qualification[];
  task: AITask | null;
  can_reanalyze: boolean;
}

export interface AIAgentConfig {
  agent_name: string;
  business_name: string;
  business_description: string;
  industry: string;
  default_language: string;
  business_services: string[];
  qualification_instructions: string;
  required_fields: RequiredField[];
  scoring_weights: Record<FactorKey, number>;
  priority_rules: { high_min: number; medium_min: number; budget_min: number; budget_max: number };
  confidence_threshold: number;
  provider: "ollama" | "rules";
  model: string;
  temperature: number;
  timeout_s: number;
  auto_qualify_new_leads: boolean;
  tone: "professional" | "friendly" | "formal" | "conversational";
  email_instructions: string;
  email_signature: string;
  response_length: "short" | "medium" | "detailed";
  require_email_approval: boolean;
  agents_can_self_approve: boolean;
  analyze_sentiment: boolean;
  /** Summarize a conversation every N messages; 0 = off (Phase 10). */
  auto_summary_after: number;
  version: number;
  updated_at: string;
}

export type AIAgentConfigUpdate = Partial<Omit<AIAgentConfig, "updated_at" | "priority_rules">> & {
  priority_rules?: Partial<AIAgentConfig["priority_rules"]>;
};

export interface PreviewResult {
  status: "completed" | "needs_review";
  score: number;
  priority: string;
  confidence: number;
  extracted: Extracted;
  factors: ScoreFactor[];
  missing_info: string[];
  review_reasons: string[];
  summary: string;
  model: string;
  provider: string;
  duration_ms: number;
}

export interface AIStatus {
  available: boolean;
  provider: string;
  configured_model: string;
  model_installed: boolean;
  models: { name: string; size_bytes: number | null; quantization: string | null }[];
  error_code: string | null;
  message: string | null;
}

export interface AITestResult {
  ok: boolean;
  provider: string;
  model: string;
  duration_ms: number | null;
  error_code: string | null;
  message: string | null;
}

export const FACTOR_KEYS: FactorKey[] = ["intent", "budget", "timeline", "contact", "clarity"];
export const FACTOR_LABELS: Record<FactorKey, { label: string; hint: string }> = {
  intent: { label: "Purchase intent", hint: "Clear buy/rent intent detected" },
  budget: { label: "Budget suitability", hint: "Budget within your listings range" },
  timeline: { label: "Timeline", hint: "Shorter timelines score higher" },
  contact: { label: "Contact completeness", hint: "Email and phone present" },
  clarity: { label: "Requirement clarity", hint: "Type, size and area specified" },
};
export const DEFAULT_WEIGHTS: Record<FactorKey, number> = { intent: 30, budget: 25, timeline: 20, contact: 15, clarity: 10 };
export const REQUIRED_FIELD_LABELS: Record<RequiredField, string> = {
  intent: "Intent",
  budget: "Budget",
  location: "Location",
  timeline: "Timeline",
  property_type: "Property type",
  contact_phone: "Contact phone",
};

/** True while the lead's AI job hasn't finished: the UI keeps checking. */
export function isAnalyzing(status: string): boolean {
  return status === "pending" || status === "processing";
}

export const getLeadQualification = (leadId: string) =>
  apiRequest<LeadQualification>(`/leads/${leadId}/qualification`);
export const reanalyzeLead = (leadId: string) =>
  apiRequest<{ task_id: string; status: AITaskStatus }>(`/leads/${leadId}/qualify`, { method: "POST" });
export const getAITasks = (limit = 25, filters: { type?: string; status?: string } = {}) => {
  const query = new URLSearchParams({ limit: String(limit) });
  if (filters.type) query.set("type", filters.type);
  if (filters.status) query.set("status", filters.status);
  return apiRequest<AITask[]>(`/ai/tasks?${query.toString()}`);
};
export const getAIAgentConfig = () => apiRequest<AIAgentConfig>("/ai-agent/config");
export const updateAIAgentConfig = (body: AIAgentConfigUpdate) =>
  apiRequest<AIAgentConfig>("/ai-agent/config", { method: "PATCH", json: body });
export const previewQualification = (body: {
  sample: string;
  qualification_instructions?: string;
  required_fields?: RequiredField[];
  scoring_weights?: Record<FactorKey, number>;
  confidence_threshold?: number;
}) => apiRequest<PreviewResult>("/ai/qualification/preview", { method: "POST", json: body });
export const getAIStatus = () => apiRequest<AIStatus>("/integrations/ai/status");
export const testAIConnection = () => apiRequest<AITestResult>("/integrations/ai/test", { method: "POST" });

/** "PKR 20,000,000"; null → "—". */
export function formatBudget(amount: number | null, currency: string | null): string {
  if (amount === null) return "—";
  return `${currency ?? "PKR"} ${Math.round(amount).toLocaleString("en-US")}`;
}

/** "within 3 months" from the AI's text, or from the number of months. */
export function formatTimeline(text: string | null, months: number | null): string {
  if (text) return text;
  if (months === null) return "—";
  if (months < 1) return "Within weeks";
  return `Within ${Math.round(months)} month${Math.round(months) === 1 ? "" : "s"}`;
}

/** Weights must add up to exactly 100 before they can be saved. */
export function weightsTotal(weights: Record<FactorKey, number>): number {
  return FACTOR_KEYS.reduce((sum, key) => sum + (Number.isFinite(weights[key]) ? weights[key] : 0), 0);
}
