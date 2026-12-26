/** Leads, inquiries, timeline and notes (backend: app/api/routes/leads.py). */

import { apiRequest, API_BASE } from "./api";

export type LeadSource =
  | "website_form"
  | "manual"
  | "referral"
  | "email"
  | "social_media"
  | "campaign"
  | "phone_call"
  | "import"
  | "other";
export type Priority = "low" | "medium" | "high";
export type LeadView = "all" | "mine" | "unassigned" | "needs_review" | "archived";
export type SortField = "created_at" | "last_activity_at" | "full_name" | "score";

export const SOURCE_LABELS: Record<LeadSource, string> = {
  website_form: "Website",
  manual: "Manual entry",
  referral: "Referral",
  email: "Email",
  social_media: "Social Media",
  campaign: "Campaign",
  phone_call: "Phone call",
  import: "Import",
  other: "Other",
};

export const PRIORITY_LABELS: Record<Priority, string> = { low: "Low", medium: "Medium", high: "High" };

export interface Stage {
  id: string;
  name: string;
  kind: "open" | "won" | "lost";
  color: string;
  position: number;
}

export interface Pipeline {
  id: string;
  name: string;
  stages: Stage[];
}

export interface MemberRef {
  membership_id: string;
  full_name: string;
}

export interface LeadListItem {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  company_name: string | null;
  source: LeadSource;
  stage: Stage;
  score: number | null;
  priority: Priority | null;
  qualification_status: string;
  owner: MemberRef | null;
  last_activity_at: string;
  last_activity_summary: string | null;
  created_at: string;
  archived_at: string | null;
  /** A suggestion only (Phase 10): rules first, the AI's idea last. */
  next_action: NextAction | null;
}

export interface NextAction {
  code: string;
  label: string;
  tone: "urgent" | "warning" | "info" | "ai";
}

export interface LeadDetail extends LeadListItem {
  first_name: string;
  last_name: string | null;
  location: string | null;
  interest: string | null;
  budget_amount: number | null;
  budget_currency: string;
  budget_text: string | null;
  timeline_text: string | null;
  requirements: string | null;
  deal_value: number | null;
  lost_reason: string | null;
  lost_details: string | null;
  version: number;
  next_follow_up_at: string | null;
  next_follow_up_note: string | null;
  last_contacted_at: string | null;
  possible_duplicate_of: { id: string; full_name: string } | null;
  inquiry_count: number;
  note_count: number;
  pipeline: Pipeline;
  permissions: {
    can_edit: boolean;
    can_assign: boolean;
    can_move_stage: boolean;
    can_archive: boolean;
    can_delete: boolean;
  };
}

export interface LeadFilters {
  view: LeadView;
  q?: string;
  stage?: string[];
  priority?: Priority[];
  source?: LeadSource[];
  owner?: string[]; // membership ids or "unassigned"
  created_from?: string; // YYYY-MM-DD
  created_to?: string;
}

export interface LeadQuery extends LeadFilters {
  sort: SortField;
  order: "asc" | "desc";
  page: number;
  page_size: 10 | 25 | 50 | 100;
}

export interface LeadPage {
  items: LeadListItem[];
  total: number;
  page: number;
  page_size: number;
}

export type LeadCounts = Record<LeadView, number>;

export interface Activity {
  id: string;
  type: string;
  summary: string;
  actor_type: "user" | "system" | "ai" | "customer";
  actor_name: string | null;
  details: Record<string, unknown>;
  created_at: string;
}

export interface InquiryRecord {
  id: string;
  reference_code: string;
  source: LeadSource;
  full_name: string | null;
  email: string | null;
  phone: string | null;
  company_name: string | null;
  interest: string | null;
  budget_text: string | null;
  location: string | null;
  timeline_text: string | null;
  message: string | null;
  consent: boolean;
  matched_by: "email" | "phone" | "none";
  created_at: string;
}

export interface NoteRecord {
  id: string;
  body: string;
  author_name: string | null;
  author_membership_id: string | null;
  created_at: string;
  updated_at: string;
  can_edit: boolean;
}

export interface DuplicateMatch {
  matched_by: "email" | "phone";
  lead_id: string | null;
  full_name: string | null;
  stage_name: string | null;
  owner_name: string | null;
}

export interface LeadInput {
  first_name: string;
  last_name?: string | null;
  email?: string | null;
  phone?: string | null;
  company_name?: string | null;
  source?: LeadSource;
  budget?: string | null;
  location?: string | null;
  requirements?: string | null;
  owner_membership_id?: string | null;
  stage_id?: string | null;
}

export interface LeadUpdate extends Partial<Omit<LeadInput, "first_name">> {
  first_name?: string;
  interest?: string | null;
  timeline_text?: string | null;
  deal_value?: number | null;
  priority?: Priority | null;
  next_follow_up_at?: string | null;
  next_follow_up_note?: string | null;
  lost_reason?: string | null;
  lost_details?: string | null;
  reopen?: boolean;
}

/** Filters → query string (?view=all&stage=a&stage=b...). */
export function toSearchParams(filters: Partial<LeadQuery>): URLSearchParams {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value === undefined || value === null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) params.append(key, String(item));
    } else {
      params.set(key, String(value));
    }
  }
  return params;
}

export const getPipelines = () => apiRequest<Pipeline[]>("/pipelines");
export const listLeads = (query: LeadQuery) => apiRequest<LeadPage>(`/leads?${toSearchParams(query).toString()}`);
export const getLeadCounts = () => apiRequest<LeadCounts>("/leads/counts");
export const getLead = (id: string) => apiRequest<LeadDetail>(`/leads/${id}`);
export const createLead = (body: LeadInput) =>
  apiRequest<{ lead: LeadDetail; created: boolean; matched_by: string; message: string }>("/leads", {
    method: "POST",
    json: body,
  });
export const updateLead = (id: string, body: LeadUpdate) =>
  apiRequest<LeadDetail>(`/leads/${id}`, { method: "PATCH", json: body });
export const archiveLead = (id: string) => apiRequest<LeadDetail>(`/leads/${id}/archive`, { method: "POST" });
export const restoreLead = (id: string) => apiRequest<LeadDetail>(`/leads/${id}/restore`, { method: "POST" });
export const deleteLead = (id: string) => apiRequest<null>(`/leads/${id}`, { method: "DELETE" });
export const bulkLeads = (body: {
  lead_ids: string[];
  action: "assign" | "change_stage" | "archive" | "restore";
  owner_membership_id?: string | null;
  unassign?: boolean;
  stage_id?: string;
  lost_reason?: string;
  lost_details?: string | null;
}) => apiRequest<{ updated: number; skipped: number }>("/leads/bulk", { method: "POST", json: body });
export function checkDuplicate(email: string, phone: string) {
  const params = new URLSearchParams();
  if (email) params.set("email", email);
  if (phone) params.set("phone", phone);
  return apiRequest<{ match: DuplicateMatch | null }>(`/leads/duplicate-check?${params.toString()}`);
}
export const getActivities = (id: string) => apiRequest<Activity[]>(`/leads/${id}/activities`);
export const getInquiries = (id: string) => apiRequest<InquiryRecord[]>(`/leads/${id}/inquiries`);
export const getNotes = (id: string) => apiRequest<NoteRecord[]>(`/leads/${id}/notes`);
export const addNote = (id: string, body: string) =>
  apiRequest<NoteRecord>(`/leads/${id}/notes`, { method: "POST", json: { body } });
export const editNote = (id: string, noteId: string, body: string) =>
  apiRequest<NoteRecord>(`/leads/${id}/notes/${noteId}`, { method: "PATCH", json: { body } });
export const deleteNote = (id: string, noteId: string) =>
  apiRequest<null>(`/leads/${id}/notes/${noteId}`, { method: "DELETE" });

/** Link for "Export": the browser downloads the CSV with the current filters. */
export function exportUrl(filters: LeadFilters): string {
  return `${API_BASE}/leads/export.csv?${toSearchParams(filters).toString()}`;
}
