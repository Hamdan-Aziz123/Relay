import { API_BASE, apiRequest } from "./api";

/** CSV lead import (Phase 10). */
export type ImportField =
  | "full_name"
  | "first_name"
  | "last_name"
  | "email"
  | "phone"
  | "company_name"
  | "location"
  | "interest"
  | "budget"
  | "timeline"
  | "requirements"
  | "priority"
  | "ignore";
export type ImportStatus = "uploaded" | "ready" | "importing" | "completed" | "failed" | "cancelled";
export type RowOutcome = "create" | "attach" | "merge_in_file" | "skip";

export interface ImportOptions {
  owner_membership_id: string | null;
  stage_id: string | null;
  qualify_with_ai: boolean;
  run_automations: boolean;
}

export interface RowError {
  row: number;
  message: string;
}

export interface LeadImport {
  id: string;
  filename: string;
  status: ImportStatus;
  headers: string[];
  sample: string[][];
  mapping: Record<string, ImportField>;
  options: ImportOptions;
  total_rows: number;
  processed_rows: number;
  created_count: number;
  attached_count: number;
  skipped_count: number;
  errors: RowError[];
  created_by: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface PreviewRow {
  row: number;
  name: string | null;
  email: string | null;
  phone: string | null;
  outcome: RowOutcome;
  detail: string;
}

export interface ImportPreview {
  lead_import: LeadImport;
  total_rows: number;
  create: number;
  attach: number;
  merge_in_file: number;
  skip: number;
  rows: PreviewRow[];
  errors: RowError[];
}

export const MAX_CSV_BYTES = 2 * 1024 * 1024;

export const OUTCOME_LABELS: Record<RowOutcome, string> = {
  create: "New lead",
  attach: "Added to existing lead",
  merge_in_file: "Same person as an earlier row",
  skip: "Skipped",
};

export const listImports = () =>
  apiRequest<{ items: LeadImport[]; fields: { key: ImportField; label: string }[] }>("/lead-imports");
export const getImport = (id: string) => apiRequest<LeadImport>(`/lead-imports/${id}`);
export const uploadImport = (file: File) =>
  apiRequest<LeadImport>("/lead-imports", {
    method: "POST",
    file: new Blob([file], { type: "text/csv" }),
    headers: { "X-Filename": encodeURIComponent(file.name) },
  });
export const previewImport = (id: string, mapping: Record<string, ImportField>, options: ImportOptions) =>
  apiRequest<ImportPreview>(`/lead-imports/${id}/preview`, { method: "POST", json: { mapping, options } });
export const startImport = (id: string) => apiRequest<LeadImport>(`/lead-imports/${id}/start`, { method: "POST" });
export const cancelImport = (id: string) => apiRequest<LeadImport>(`/lead-imports/${id}/cancel`, { method: "POST" });
export const errorsCsvUrl = (id: string) => `${API_BASE}/lead-imports/${id}/errors.csv`;

/** Check a picked file in the browser first (the server checks again). */
export function csvProblem(file: File): string | null {
  if (!/\.(csv|txt)$/i.test(file.name)) return "Choose a .csv file. In Excel use File → Save As → CSV.";
  if (file.size === 0) return "The file is empty.";
  if (file.size > MAX_CSV_BYTES) return "The file must be 2 MB or smaller. Split it into smaller files.";
  return null;
}

/** A small example file people can download and fill in. */
export const TEMPLATE_CSV =
  "Name,Email,Phone,City,Interest,Budget,Notes\n" +
  "Ayesha Khan,ayesha@example.com,0300 1234567,Lahore,3-bed apartment,2 crore,Wants a park-facing unit\n";
