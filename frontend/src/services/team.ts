/** Team, invitations, roles (incl. custom roles, Phase 9) and organization settings. */

import { apiRequest } from "./api";
import type { Me, Organization, RoleRef, Scope } from "./auth";

/** A system role (admin, sales_manager, sales_agent) or a custom role key ("custom_…"). */
export type AssignableRole = string;

export interface Member {
  id: string;
  user_id: string;
  full_name: string;
  email: string;
  role: RoleRef;
  status: "active" | "deactivated";
  joined_at: string;
  last_active_at: string | null;
  is_you: boolean;
  can_manage: boolean;
}

export interface PendingInvitation {
  id: string;
  email: string;
  full_name: string | null;
  role: RoleRef;
  invited_by_name: string | null;
  expires_at: string;
  last_sent_at: string;
  status: "pending" | "expired";
}

export interface TeamData {
  members: Member[];
  invitations: PendingInvitation[];
  seats: { used: number; pending: number; limit: number };
}

export interface DirectoryMember {
  membership_id: string;
  user_id: string;
  full_name: string;
  role: RoleRef;
}

export interface RoleInfo {
  id: string;
  key: string;
  name: string;
  description: string;
  is_system: boolean;
  member_count: number;
  permissions: Record<string, Scope>;
  can_edit: boolean;
}

export interface RolesData {
  roles: RoleInfo[];
  groups: { title: string; rows: { permission: string; label: string }[] }[];
  scopable: string[];
  owner_only: string[];
  can_manage: boolean;
}

export type PermissionChoice = Scope | "none";

export interface InvitationPreview {
  organization_name: string;
  email: string;
  full_name: string | null;
  role: RoleRef;
  invited_by_name: string | null;
  expires_at: string;
  account_exists: boolean;
  signed_in_email: string | null;
}

export function getTeam(filters: { search?: string; role?: string; status?: string }) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  const query = params.toString();
  return apiRequest<TeamData>(`/team/members${query ? `?${query}` : ""}`);
}

export const getDirectory = () => apiRequest<DirectoryMember[]>("/team/directory");

export const updateMember = (id: string, body: { role_key?: AssignableRole; status?: "active" | "deactivated" }) =>
  apiRequest<null>(`/team/members/${id}`, { method: "PATCH", json: body });

export const inviteMember = (body: { email: string; full_name?: string; role_key: AssignableRole; message?: string }) =>
  apiRequest<PendingInvitation>("/team/invitations", { method: "POST", json: body });

export const resendInvitation = (id: string) =>
  apiRequest<null>(`/team/invitations/${id}/resend`, { method: "POST" });

export const revokeInvitation = (id: string) => apiRequest<null>(`/team/invitations/${id}`, { method: "DELETE" });

export const getRoles = () => apiRequest<RolesData>("/roles");
export const createRole = (body: { name: string; description?: string; copy_from?: string }) =>
  apiRequest<RolesData>("/roles", { method: "POST", json: body });
export const updateRole = (key: string, body: { name?: string; description?: string; permissions?: Record<string, PermissionChoice> }) =>
  apiRequest<RolesData>(`/roles/${key}`, { method: "PATCH", json: body });
export const deleteRole = (key: string) => apiRequest<null>(`/roles/${key}`, { method: "DELETE" });

const SYSTEM_ASSIGNABLE = ["admin", "sales_manager", "sales_agent"];

/** Roles that can be given in an invitation or role change: 3 system roles + custom roles. */
export function assignableRoles(data: RolesData | undefined): { key: string; name: string; description: string }[] {
  if (!data) return [];
  return data.roles
    .filter((r) => SYSTEM_ASSIGNABLE.includes(r.key) || !r.is_system)
    .map((r) => ({ key: r.key, name: r.name, description: r.description || "Custom role" }));
}

export const getInvitation = (token: string) =>
  apiRequest<InvitationPreview>(`/invitations/${encodeURIComponent(token)}`);

export const acceptInvitation = (token: string, body: { full_name?: string; password?: string }) =>
  apiRequest<Me>(`/invitations/${encodeURIComponent(token)}/accept`, { method: "POST", json: body });

export const updateOrganization = (body: Partial<Omit<Organization, "id" | "slug" | "seat_limit" | "created_at">>) =>
  apiRequest<Organization>("/organizations/current", { method: "PATCH", json: body });
