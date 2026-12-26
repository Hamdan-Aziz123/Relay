/** Calendar and meetings (backend: app/api/routes/calendar.py). */

import { API_BASE, apiRequest } from "./api";
import type { MemberRef } from "./leads";

export type MeetingType = "site_visit" | "call" | "proposal" | "internal";
export type MeetingStatus = "pending" | "confirmed" | "rescheduled" | "cancelled" | "completed";

export interface Meeting {
  id: string;
  title: string;
  type: MeetingType;
  status: MeetingStatus;
  starts_at: string;
  ends_at: string;
  timezone: string;
  location: string | null;
  description: string | null;
  lead: { id: string; full_name: string; email: string | null; phone: string | null } | null;
  host: MemberRef;
  cancel_reason: string | null;
  outside_hours: boolean;
  sequence: number;
  can_edit: boolean;
  created_at: string;
  updated_at: string;
}

export interface MeetingDetail extends Meeting {
  reminders: { kind: "customer_email" | "host_in_app"; send_at: string; status: string; sent_at: string | null }[];
  history: { action: string; actor: MemberRef | null; details: Record<string, unknown>; created_at: string }[];
}

export interface Availability {
  host: MemberRef;
  date: string;
  timezone: string;
  working: boolean;
  work_start: string | null;
  work_end: string | null;
  busy: { starts_at: string; ends_at: string; title: string | null }[];
  free: { starts_at: string; ends_at: string }[];
}

export interface CalendarSettings {
  timezone: string;
  work_days: number[];
  work_start: string; // "09:00:00"
  work_end: string;
  buffer_minutes: number;
  default_duration_minutes: number;
  customer_reminder_hours: number;
  host_reminder_minutes: number;
  send_customer_emails: boolean;
  providers: { key: string; name: string; status: "active" | "coming_later" }[];
}

export interface MeetingInput {
  title: string;
  type: MeetingType;
  starts_at: string;
  ends_at: string;
  lead_id?: string | null;
  host_membership_id?: string | null;
  location?: string | null;
  description?: string | null;
  needs_confirmation?: boolean;
  allow_outside_hours?: boolean;
}

export const MEETING_TYPE_LABELS: Record<MeetingType, string> = {
  site_visit: "Site visit",
  call: "Call",
  proposal: "Proposal meeting",
  internal: "Internal",
};

export const MEETING_STATUS_LABELS: Record<MeetingStatus, string> = {
  pending: "Pending confirmation",
  confirmed: "Confirmed",
  rescheduled: "Rescheduled",
  cancelled: "Cancelled",
  completed: "Completed",
};

/** Colour per meeting type (left border / dot). */
export const MEETING_TYPE_STYLES: Record<MeetingType, string> = {
  site_visit: "border-l-[#16a34a] bg-success-bg",
  call: "border-l-primary bg-info-bg",
  proposal: "border-l-ai bg-ai-tint",
  internal: "border-l-[#64748b] bg-subtle",
};

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  return search.toString();
}

export const getCalendarSettings = () => apiRequest<CalendarSettings>("/calendar/settings");
export const updateCalendarSettings = (body: Partial<Omit<CalendarSettings, "timezone" | "providers">>) =>
  apiRequest<CalendarSettings>("/calendar/settings", { method: "PATCH", json: body });
export const getAvailability = (params: { date: string; host_id?: string; duration?: number }) =>
  apiRequest<Availability>(
    `/calendar/availability?${query({ date: params.date, host_id: params.host_id, duration: params.duration?.toString() })}`,
  );
export const listMeetings = (params: { from: string; to: string; host_id?: string; type?: string; status?: string; lead_id?: string }) =>
  apiRequest<Meeting[]>(`/meetings?${query(params)}`);
export const getMeeting = (id: string) => apiRequest<MeetingDetail>(`/meetings/${id}`);
export const createMeeting = (body: MeetingInput) => apiRequest<MeetingDetail>("/meetings", { method: "POST", json: body });
export const updateMeeting = (id: string, body: Partial<MeetingInput> & { sequence: number; status?: "confirmed" | "completed" }) =>
  apiRequest<MeetingDetail>(`/meetings/${id}`, { method: "PATCH", json: body });
export const cancelMeeting = (id: string, reason: string) =>
  apiRequest<MeetingDetail>(`/meetings/${id}/cancel`, { method: "POST", json: { reason } });
export const meetingIcsUrl = (id: string) => `${API_BASE}/meetings/${id}.ics`;
export const exportIcsUrl = (from: string, to: string, hostId?: string) =>
  `${API_BASE}/calendar/export.ics?${query({ from, to, host_id: hostId })}`;
