"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";

import { getMe, type Me, type Scope } from "@/services/auth";

export const ME_QUERY_KEY = ["auth", "me"] as const;

/**
 * The signed-in user, their active organization, role and permissions.
 * Fetched once and shared by every component (TanStack Query cache).
 *
 * `can("leads.edit")` only decides what the interface *shows*; the API checks
 * every request again on the server.
 */
export function useCurrentUser() {
  const query = useQuery({ queryKey: ME_QUERY_KEY, queryFn: getMe, retry: false, staleTime: 60_000 });
  const me = query.data;
  return {
    ...query,
    me,
    can: (permission: string): boolean => Boolean(me?.permissions[permission]),
    scope: (permission: string): Scope | undefined => me?.permissions[permission],
  };
}

/** After sign-in, switching organization etc.: store the new "me" and refresh everything else. */
export function useApplyMe() {
  const queryClient = useQueryClient();
  return (me: Me) => {
    queryClient.setQueryData(ME_QUERY_KEY, me);
    void queryClient.invalidateQueries({ predicate: (q) => q.queryKey[0] !== ME_QUERY_KEY[0] });
  };
}
