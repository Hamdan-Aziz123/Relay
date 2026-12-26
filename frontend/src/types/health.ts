/**
 * Types for the health endpoints. They mirror backend/app/schemas/health.py.
 *
 * From Phase 2 on, API types are generated automatically from the backend's
 * OpenAPI document (`npm run gen:api` → src/types/api.generated.ts), so the
 * frontend and backend can't drift apart. This small file is written by hand
 * only because Phase 1 has two endpoints.
 */

export type DependencyName = "postgres" | "redis" | "celery_worker" | "ollama" | "mailpit";
export type DependencyState = "ok" | "down";
export type OverallState = "ok" | "degraded" | "down";

export interface LivenessResponse {
  status: "ok";
  app: string;
  version: string;
  environment: string;
}

export interface DependencyStatus {
  name: DependencyName;
  label: string;
  status: DependencyState;
  required: boolean;
  latency_ms: number | null;
  detail: string;
}

export interface HealthReport {
  status: OverallState;
  checked_at: string;
  version: string;
  dependencies: DependencyStatus[];
}
