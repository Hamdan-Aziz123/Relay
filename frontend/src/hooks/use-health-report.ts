"use client";

import { useQuery } from "@tanstack/react-query";

import { getHealthReport } from "@/services/health";

/**
 * TanStack Query fetches the report, caches it, shows loading/error states and
 * refreshes it every 15 seconds while the page is open.
 */
export function useHealthReport() {
  return useQuery({
    queryKey: ["health", "dependencies"],
    queryFn: getHealthReport,
    refetchInterval: 15_000,
    retry: false,
  });
}
