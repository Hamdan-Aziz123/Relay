"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { LeadScore, PriorityBadge, StageBadge } from "@/components/leads/lead-badges";
import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { listLeads, SOURCE_LABELS, type SortField } from "@/services/leads";
import type { Board, BoardQuery } from "@/services/pipeline";

const SORT_MAP: Record<BoardQuery["sort"], SortField> = {
  last_activity: "last_activity_at",
  created: "created_at",
  score: "score",
  value: "created_at", // the list API sorts by date, name or score
  manual: "created_at",
};

/** List view of the same pipeline: the leads table filtered to this pipeline's stages. */
export function PipelineList({ board, query }: { board: Board; query: BoardQuery }) {
  const [page, setPage] = useState(1);
  const stageIds = board.pipeline.stages.map((s) => s.id);
  useEffect(() => setPage(1), [query]);

  const leads = useQuery({
    queryKey: ["leads", "pipeline-list", board.pipeline.id, query, page],
    queryFn: () =>
      listLeads({
        view: "all",
        stage: stageIds,
        q: query.q,
        owner: query.owner,
        priority: query.priority,
        created_from: query.created_from,
        sort: SORT_MAP[query.sort],
        order: "desc",
        page,
        page_size: 25,
      }),
    placeholderData: keepPreviousData,
  });

  if (leads.isError) return <FormAlert error={leads.error} />;
  if (leads.isPending) return <Skeleton className="h-80 w-full" />;
  const { items, total } = leads.data;
  const pages = Math.max(1, Math.ceil(total / 25));

  return (
    <Card className="overflow-x-auto p-0">
      <table className="w-full min-w-[900px] border-separate border-spacing-0 text-table">
        <thead>
          <tr className="text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
            {["Customer", "Stage", "AI Score", "Priority", "Source", "Assigned To", "Last Activity"].map((heading) => (
              <th key={heading} scope="col" className="border-b border-border bg-canvas px-4 py-2.5 font-medium">
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {items.map((lead) => (
            <tr key={lead.id} className="hover:bg-canvas">
              <td className="border-b border-border px-4 py-3">
                <Link href={`/leads/${lead.id}`} className="font-medium text-ink hover:underline">
                  {lead.full_name}
                </Link>
                <span className="block text-ink-muted">{lead.email ?? lead.phone ?? "—"}</span>
              </td>
              <td className="border-b border-border px-4 py-3">
                <StageBadge stage={lead.stage} />
              </td>
              <td className="border-b border-border px-4 py-3">
                <LeadScore score={lead.score} status={lead.qualification_status} />
              </td>
              <td className="border-b border-border px-4 py-3">
                <PriorityBadge priority={lead.priority} />
              </td>
              <td className="border-b border-border px-4 py-3 text-ink-secondary">{SOURCE_LABELS[lead.source]}</td>
              <td className="border-b border-border px-4 py-3">
                {lead.owner ? (
                  <span className="flex items-center gap-2">
                    <Avatar name={lead.owner.full_name} size="xs" />
                    {lead.owner.full_name}
                  </span>
                ) : (
                  <span className="text-ink-muted">Unassigned</span>
                )}
              </td>
              <td className="border-b border-border px-4 py-3 text-ink-secondary">{formatRelative(lead.last_activity_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {items.length === 0 ? <p className="p-6 text-center text-ink-muted">No leads match these filters.</p> : null}
      <div className="flex items-center gap-3 border-t border-border px-4 py-3 text-table text-ink-secondary">
        <span>
          {total.toLocaleString("en-US")} lead{total === 1 ? "" : "s"} · page {page} of {pages}
        </span>
        <span className="ml-auto flex gap-2">
          <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage(page - 1)}>
            Previous
          </Button>
          <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => setPage(page + 1)}>
            Next
          </Button>
        </span>
      </div>
    </Card>
  );
}
