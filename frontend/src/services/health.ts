import type { HealthReport } from "@/types/health";

import { apiRequest } from "./api";

/** GET /api/v1/health/dependencies — 503 still carries a full report. */
export function getHealthReport(): Promise<HealthReport> {
  return apiRequest<HealthReport>("/health/dependencies", { acceptStatuses: [503] });
}
