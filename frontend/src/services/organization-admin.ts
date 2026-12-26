import { apiRequest } from "./api";
import type { Me, Organization } from "./auth";

export interface AuditEntry {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  actor_name: string | null;
  actor_email: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export const uploadLogo = (file: File) =>
  apiRequest<Organization>("/organizations/current/logo", { method: "PUT", file });
export const removeLogo = () => apiRequest<Organization>("/organizations/current/logo", { method: "DELETE" });
export const uploadAvatar = (file: File) => apiRequest<Me>("/auth/me/avatar", { method: "PUT", file });
export const removeAvatar = () => apiRequest<Me>("/auth/me/avatar", { method: "DELETE" });
export const deleteOrganization = (confirm_name: string) =>
  apiRequest<null>("/organizations/current/delete", { method: "POST", json: { confirm_name } });
export const getAuditLog = (params: { action?: string; page?: number }) => {
  const query = new URLSearchParams();
  if (params.action) query.set("action", params.action);
  query.set("page", String(params.page ?? 1));
  return apiRequest<{ items: AuditEntry[]; total: number; actions: string[] }>(
    `/organizations/current/audit-logs?${query.toString()}`,
  );
};

export const MAX_IMAGE_BYTES = 512 * 1024;
export const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp"];

/** Check a picked image in the browser first (the server checks again). */
export function imageProblem(file: File): string | null {
  if (!IMAGE_TYPES.includes(file.type)) return "Use a PNG, JPEG or WebP image.";
  if (file.size > MAX_IMAGE_BYTES) return "The image must be 512 KB or smaller.";
  return null;
}
