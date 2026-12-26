import { apiRequest } from "./api";

/** ⌘K search, personal page settings and the organization's sessions (Phase 10). */
export interface SearchResults {
  query: string;
  leads: { id: string; name: string; detail: string | null; stage: string }[];
  conversations: { id: string; subject: string; lead_name: string }[];
  workflows: { id: string; name: string; status: string }[];
}

export interface UiPrefs {
  dashboard_hidden: string[];
}

export interface OrgSession {
  id: string;
  user_name: string;
  user_email: string;
  role: string;
  created_at: string;
  last_seen_at: string;
  user_agent: string | null;
  ip_address: string | null;
  current: boolean;
  can_revoke: boolean;
}

export const search = (q: string) => apiRequest<SearchResults>(`/search?q=${encodeURIComponent(q)}`);
export const getUiPrefs = () => apiRequest<UiPrefs>("/me/ui-preferences");
export const setUiPrefs = (prefs: UiPrefs) => apiRequest<UiPrefs>("/me/ui-preferences", { method: "PUT", json: prefs });
export const getOrgSessions = () => apiRequest<OrgSession[]>("/organizations/current/sessions");
export const revokeOrgSession = (id: string) =>
  apiRequest<null>(`/organizations/current/sessions/${id}`, { method: "DELETE" });
