/** Sign-in, the current user and account calls (backend: app/api/routes/auth.py). */

import { apiRequest } from "./api";

export type Scope = "all" | "assigned";

export interface RoleRef {
  key: string;
  name: string;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  industry: string;
  website: string | null;
  phone: string | null;
  description: string | null;
  timezone: string;
  currency: string;
  date_format: string;
  language: string;
  seat_limit: number;
  logo_url?: string | null;
  created_at: string;
}

export interface OrganizationChoice {
  id: string;
  name: string;
  slug: string;
  industry: string;
  role: RoleRef;
  member_count: number;
}

export interface Me {
  user: {
    id: string;
    email: string;
    full_name: string;
    timezone: string;
    email_signature: string | null;
    avatar_url?: string | null;
    /** False until the link in the sign-up email is opened (Phase 11). */
    email_verified?: boolean;
  };
  organization: Organization | null;
  role: RoleRef | null;
  membership_id: string | null;
  permissions: Record<string, Scope>;
  organizations: OrganizationChoice[];
  session: { id: string; remember: boolean; created_at: string; expires_at: string };
}

export interface SessionRow {
  id: string;
  created_at: string;
  last_seen_at: string;
  expires_at: string;
  user_agent: string | null;
  ip_address: string | null;
  remember: boolean;
  current: boolean;
}

export const getMe = () => apiRequest<Me>("/auth/me");

export const login = (body: { email: string; password: string; remember_me: boolean }) =>
  apiRequest<Me>("/auth/login", { method: "POST", json: body });

export const signup = (body: {
  full_name: string;
  email: string;
  password: string;
  organization_name: string;
  accept_terms: boolean;
}) => apiRequest<Me>("/auth/signup", { method: "POST", json: body });

export const logout = () => apiRequest<null>("/auth/logout", { method: "POST" });

export const updateProfile = (body: { full_name?: string; timezone?: string; email_signature?: string | null }) =>
  apiRequest<Me>("/auth/me", { method: "PATCH", json: body });

export const switchOrganization = (organizationId: string) =>
  apiRequest<Me>("/auth/switch-organization", { method: "POST", json: { organization_id: organizationId } });

export const createOrganization = (body: { name: string; industry: string }) =>
  apiRequest<Me>("/auth/organizations", { method: "POST", json: body });

export const changePassword = (body: { current_password: string; new_password: string }) =>
  apiRequest<null>("/auth/password/change", { method: "POST", json: body });

export const forgotPassword = (email: string) =>
  apiRequest<{ message: string }>("/auth/password/forgot", { method: "POST", json: { email } });

export const verifyEmail = (token: string) =>
  apiRequest<null>("/auth/verify-email", { method: "POST", json: { token } });
export const resendVerification = () =>
  apiRequest<{ message: string }>("/auth/verify-email/resend", { method: "POST" });
export const resetPassword = (body: { token: string; new_password: string }) =>
  apiRequest<null>("/auth/password/reset", { method: "POST", json: body });

export const listSessions = () => apiRequest<SessionRow[]>("/auth/sessions");

export const revokeSession = (id: string) => apiRequest<null>(`/auth/sessions/${id}`, { method: "DELETE" });
