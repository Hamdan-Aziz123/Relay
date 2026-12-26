"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { useDeferredValue, useState } from "react";

import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form-controls";
import { listLeads } from "@/services/leads";
import { HANDLE_LABELS } from "@/lib/workflow-graph";
import { testWorkflow, type RunDetail } from "@/services/workflows";

import { StepStatusIcon } from "../run-status";

/** Test tab: a dry run against a real lead. Conditions use real data; actions only say what they would do. */
export function TestPanel({
  workflowId,
  disabledReason,
  result,
  onResult,
}: {
  workflowId: string;
  disabledReason: string | null;
  result: RunDetail | null;
  onResult: (run: RunDetail) => void;
}) {
  const [search, setSearch] = useState("");
  const [lead, setLead] = useState<{ id: string; full_name: string } | null>(null);
  const q = useDeferredValue(search.trim());
  const leads = useQuery({
    queryKey: ["leads", "workflow-test", q],
    queryFn: () => listLeads({ view: "all", q: q || undefined, sort: "last_activity_at", order: "desc", page: 1, page_size: 10 }),
  });
  const run = useMutation({ mutationFn: () => testWorkflow(workflowId, lead!.id), onSuccess: onResult });

  return (
    <div className="flex flex-col gap-4 text-table">
      <p className="text-ink-secondary">
        A test run uses the <b>draft</b> you see now. Conditions read the real lead; AI, emails, notes and
        assignments are <b>not</b> done, the step only says what it would do.
      </p>
      <div>
        <label htmlFor="test-lead" className="mb-1.5 block font-medium">
          Sample lead
        </label>
        <Input id="test-lead" placeholder="Search leads…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <ul className="mt-1.5 max-h-44 overflow-y-auto rounded-control border border-border">
          {leads.data?.items.map((l) => (
            <li key={l.id}>
              <button
                type="button"
                onClick={() => setLead({ id: l.id, full_name: l.full_name })}
                className={`w-full cursor-pointer px-3 py-1.5 text-left hover:bg-subtle ${lead?.id === l.id ? "bg-hover font-medium" : ""}`}
              >
                {l.full_name}
                <span className="ml-1 text-ink-muted">{l.score !== null ? `· score ${l.score}` : ""}</span>
              </button>
            </li>
          ))}
          {leads.data?.items.length === 0 ? <li className="px-3 py-2 text-ink-muted">No leads found.</li> : null}
        </ul>
      </div>
      {disabledReason ? <p className="text-warning-ink">{disabledReason}</p> : null}
      <Button variant="secondary" disabled={!lead || Boolean(disabledReason)} loading={run.isPending} onClick={() => run.mutate()}>
        <FlaskConical aria-hidden="true" /> Test with {lead ? lead.full_name : "a lead"}
      </Button>
      {run.error ? <FormAlert error={run.error} /> : null}
      {result ? (
        <ol className="flex flex-col gap-2">
          {result.steps.map((s) => (
            <li key={s.id} className="flex items-start gap-2">
              <StepStatusIcon status={s.status} />
              <div className="min-w-0">
                <p className="font-medium">
                  {s.label}
                  {s.output_handle && s.output_handle !== "out" ? (
                    <span className="ml-1 text-ink-muted">→ {HANDLE_LABELS[s.output_handle] ?? s.output_handle}</span>
                  ) : null}
                </p>
                {typeof s.output.would === "string" ? <p className="text-label text-ink-secondary">Would: {s.output.would}</p> : null}
                {s.error_message ? <p className="text-label text-danger-ink">{s.error_message}</p> : null}
              </div>
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
