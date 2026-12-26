"use client";

import { useQuery } from "@tanstack/react-query";

import { getPipelines } from "@/services/leads";
import { getDirectory } from "@/services/team";

/** Pipelines and stages of the organization (rarely change: cached 5 minutes). */
export function usePipelines() {
  return useQuery({ queryKey: ["pipelines"], queryFn: getPipelines, staleTime: 300_000 });
}

/** Active colleagues, for "Assigned to" pickers. */
export function useDirectory() {
  return useQuery({ queryKey: ["team", "directory"], queryFn: getDirectory, staleTime: 60_000 });
}
