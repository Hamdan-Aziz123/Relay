/** Inbox, drafts and approvals (backend: app/api/routes/inbox.py). */

import { apiRequest } from "./api";
import type { MemberRef, Stage } from "./leads";

export type InboxView = "all" | "unread" | "mine" | "needs_response" | "archived";
export type DraftStatus =
  | "generating"
  | "draft"
  | "submitted"
  | "approved"
  | "rejected"
  | "withdrawn"
  | "sending"
  | "sent"
  | "failed";
export type RefineAction = "regenerate" | "shorter" | "more_professional" | "improve_tone";
export type Sentiment = "positive" | "neutral" | "negative";

export interface LeadBrief {
  id: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  company_name: string | null;
  location: string | null;
  budget_amount: number | null;
  budget_currency: string;
  score: number | null;
  priority: "low" | "medium" | "high" | null;
  qualification_status: string;
  stage: Stage;
  owner: MemberRef | null;
}

export interface ConversationListItem {
  id: string;
  subject: string;
  status: "open" | "closed" | "archived";
  lead: LeadBrief;
  last_message_at: string;
  last_message_preview: string | null;
  unread_count: number;
  needs_response: boolean;
  sentiment_latest: Sentiment | null;
  has_pending_approval: boolean;
}

export interface ConversationPage {
  items: ConversationListItem[];
  total: number;
  page: number;
  page_size: number;
  counts: Record<InboxView, number>;
}

export interface InboxMessage {
  id: string;
  direction: "inbound" | "outbound" | "internal_note";
  author: MemberRef | null;
  from_address: string | null;
  to_address: string | null;
  subject: string | null;
  body_text: string;
  sentiment: Sentiment | null;
  sentiment_confidence: number | null;
  delivery_status: string | null;
  sent_at: string | null;
  created_at: string;
}

export interface Approval {
  decision: "approved" | "rejected" | "not_required";
  decided_by: MemberRef | null;
  comment: string | null;
  draft_version: number;
  decided_at: string;
}

export interface Draft {
  id: string;
  source: "ai" | "manual";
  status: DraftStatus;
  version: number;
  subject: string;
  body: string;
  instructions: string | null;
  assumptions: string[];
  needs_info: string[];
  edited: boolean;
  error_message: string | null;
  created_by: MemberRef | null;
  submitted_at: string | null;
  approvals: Approval[];
  created_at: string;
  updated_at: string;
}

export interface ConversationSummary {
  overview?: string;
  requirements?: string[];
  decisions?: string[];
  outstanding_questions?: string[];
  commitments?: string[];
  next_steps?: string[];
}

export interface ConversationDetail {
  id: string;
  subject: string;
  status: "open" | "closed" | "archived";
  lead: LeadBrief;
  unread_count: number;
  needs_response: boolean;
  sentiment_latest: Sentiment | null;
  summary: ConversationSummary | null;
  summary_updated_at: string | null;
  summary_status: "queued" | "running" | "failed" | null;
  active_draft: Draft | null;
  permissions: { can_reply: boolean; can_approve: boolean; approval_required: boolean };
  simulator_enabled: boolean;
  created_at: string;
}

export const INBOX_VIEWS: { key: InboxView; label: string }[] = [
  { key: "all", label: "All" },
  { key: "unread", label: "Unread" },
  { key: "mine", label: "Assigned to me" },
  { key: "needs_response", label: "Needs response" },
  { key: "archived", label: "Archived" },
];

export const DRAFT_STATUS_LABELS: Record<DraftStatus, string> = {
  generating: "Writing…",
  draft: "Draft",
  submitted: "Waiting for approval",
  approved: "Approved",
  rejected: "Changes requested",
  withdrawn: "Withdrawn",
  sending: "Sending…",
  sent: "Sent",
  failed: "Failed",
};

/** True while the server is still working on the draft: the page keeps checking. */
export function draftBusy(draft: Draft | null): boolean {
  return draft !== null && (draft.status === "generating" || draft.status === "sending" || draft.status === "approved");
}

function query(params: Record<string, string | number | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== "") search.set(key, String(value));
  return search.toString();
}

export const listConversations = (params: { view: InboxView; q?: string; lead_id?: string; page?: number }) =>
  apiRequest<ConversationPage>(`/conversations?${query(params)}`);
export const getConversation = (id: string) => apiRequest<ConversationDetail>(`/conversations/${id}`);
export const getMessages = (id: string) => apiRequest<InboxMessage[]>(`/conversations/${id}/messages`);
export const markRead = (id: string) => apiRequest<null>(`/conversations/${id}/read`, { method: "POST" });
export const updateConversation = (id: string, body: { status?: "open" | "closed" | "archived"; needs_response?: boolean }) =>
  apiRequest<ConversationDetail>(`/conversations/${id}`, { method: "PATCH", json: body });
export const addInternalNote = (id: string, body: string) =>
  apiRequest<InboxMessage[]>(`/conversations/${id}/notes`, { method: "POST", json: { body } });
export const summarizeConversation = (id: string) =>
  apiRequest<{ task_id: string; status: string }>(`/conversations/${id}/summarize`, { method: "POST" });

export const generateDraft = (conversationId: string, instructions?: string) =>
  apiRequest<Draft>(`/conversations/${conversationId}/drafts`, { method: "POST", json: { instructions: instructions || null } });
export const createManualDraft = (conversationId: string, subject: string, body: string) =>
  apiRequest<Draft>(`/conversations/${conversationId}/drafts/manual`, { method: "POST", json: { subject, body } });
export const refineDraft = (id: string, action: RefineAction) =>
  apiRequest<Draft>(`/drafts/${id}/refine`, { method: "POST", json: { action } });
export const editDraft = (id: string, body: { version: number; subject?: string; body?: string }) =>
  apiRequest<Draft>(`/drafts/${id}`, { method: "PATCH", json: body });
export const submitDraft = (id: string) => apiRequest<Draft>(`/drafts/${id}/submit`, { method: "POST" });
export const approveDraft = (id: string, comment?: string) =>
  apiRequest<Draft>(`/drafts/${id}/approve`, { method: "POST", json: { comment: comment || null } });
export const rejectDraft = (id: string, comment: string) =>
  apiRequest<Draft>(`/drafts/${id}/reject`, { method: "POST", json: { comment } });
export const withdrawDraft = (id: string) => apiRequest<Draft>(`/drafts/${id}/withdraw`, { method: "POST" });
export const sendDraft = (id: string) => apiRequest<Draft>(`/drafts/${id}/send`, { method: "POST" });
export const retrySend = (id: string) => apiRequest<Draft>(`/drafts/${id}/retry-send`, { method: "POST" });

export const simulateCustomerReply = (body: { from_email: string; subject?: string; body: string; conversation_id?: string }) =>
  apiRequest<{ conversation_id: string; message_id: string }>("/dev/inbound-email", { method: "POST", json: body });
export const sendTestEmail = () =>
  apiRequest<{ ok: boolean; to: string; message: string; mailpit_url: string | null }>("/integrations/email/test", {
    method: "POST",
  });
