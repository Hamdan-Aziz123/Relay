"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ChevronDown, Loader2, RefreshCw, Sparkles, WifiOff } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import {
  formatBudget,
  formatTimeline,
  getLeadQualification,
  isAnalyzing,
  reanalyzeLead,
  type LeadQualification,
  type Qualification,
} from "@/services/ai";

const INTENT_LABELS: Record<string, string> = {
  buy: "Purchase",
  sell: "Sell",
  rent: "Rent",
  invest: "Investment",
  service: "Service",
  unknown: "Unclear",
};

function seconds(ms: number | null): string {
  return ms === null ? "" : `${(ms / 1000).toFixed(1)} s`;
}

/**
 * AI Qualification card (LeadDetail board) in every state: queued/analyzing,
 * completed, needs review, failed, AI unavailable (retrying), not analyzed yet.
 * While the AI works the card checks back every 3 seconds.
 */
export function QualificationCard({ leadId }: { leadId: string }) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["leads", "qualification", leadId],
    queryFn: () => getLeadQualification(leadId),
    refetchInterval: (q) => (q.state.data && isAnalyzing(q.state.data.qualification_status) ? 3000 : false),
  });
  const status = query.data?.qualification_status;
  const previous = useRef(status);

  // When the AI finishes, refresh the lead (score, priority, filled fields) and lists.
  useEffect(() => {
    if (previous.current && isAnalyzing(previous.current) && status && !isAnalyzing(status)) {
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
      void queryClient.invalidateQueries({ queryKey: ["pipeline"] });
    }
    previous.current = status;
  }, [status, queryClient]);

  const reanalyze = useMutation({
    mutationFn: () => reanalyzeLead(leadId),
    onSuccess: () => {
      toast.success("Queued for AI analysis");
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
    },
    onError: (error) => toast.error(error.message),
  });

  if (query.isPending) return <Skeleton className="h-64" />;
  if (query.isError) {
    return (
      <Card>
        <FormAlert error={query.error} />
      </Card>
    );
  }

  const data = query.data;
  const latest = data.latest;
  const analyzing = isAnalyzing(data.qualification_status);
  const retrying = analyzing && (data.task?.attempts ?? 0) > 0 && data.task?.error_code;
  const action = data.can_reanalyze ? (
    <Button variant="secondary" size="sm" loading={reanalyze.isPending} disabled={analyzing} onClick={() => reanalyze.mutate()}>
      <RefreshCw aria-hidden="true" /> {latest || data.task ? "Re-analyze" : "Analyze"}
    </Button>
  ) : null;

  return (
    <Card aria-live="polite">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-card-title font-semibold">AI Qualification</h2>
            <Badge tone="ai" dot={false} icon={<Sparkles className="size-3" aria-hidden="true" />}>
              AI generated
            </Badge>
            <StatusBadge status={data.qualification_status} />
          </div>
          <Meta data={data} />
        </div>
        {action}
      </div>

      {retrying ? (
        <Notice tone="amber" icon={<WifiOff className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}>
          AI service unavailable: {data.task?.error_message} Relay will try again automatically
          (attempt {data.task?.attempts} of 3).
        </Notice>
      ) : null}
      {analyzing ? <Analyzing /> : null}
      {!analyzing && data.qualification_status === "failed" ? (
        <Notice tone="red" icon={<AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}>
          AI qualification failed{data.task?.error_message ? `: ${data.task.error_message}` : "."}{" "}
          {data.can_reanalyze ? "Fix the cause, then choose Re-analyze." : "Ask a manager to re-analyze."}
          {latest ? " The result below is from the previous analysis." : ""}
        </Notice>
      ) : null}
      {!analyzing && data.qualification_status === "needs_review" && !latest ? (
        <Notice tone="amber" icon={<AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}>
          The AI couldn’t read this inquiry reliably. Please review it yourself
          {data.can_reanalyze ? " or choose Re-analyze" : ""}.
        </Notice>
      ) : null}

      {latest ? (
        <Result q={latest} stale={analyzing} />
      ) : !analyzing && data.qualification_status !== "failed" && data.qualification_status !== "needs_review" ? (
        <p className="text-table text-ink-muted">
          Not analyzed yet. {data.can_reanalyze ? "Choose Analyze to let the local AI read this lead’s inquiry." : ""}
        </p>
      ) : null}
    </Card>
  );
}

function StatusBadge({ status }: { status: string }) {
  if (status === "processing") return <Badge tone="ai">Analyzing</Badge>;
  if (status === "pending") return <Badge tone="ai">Queued</Badge>;
  if (status === "completed") return <Badge tone="green">Completed</Badge>;
  if (status === "needs_review") return <Badge tone="amber">Needs review</Badge>;
  if (status === "failed") return <Badge tone="red">Failed</Badge>;
  return null;
}

function Meta({ data }: { data: LeadQualification }) {
  const latest = data.latest;
  if (!latest) return null;
  return (
    <p className="mt-1 text-table text-ink-muted">
      Analyzed {formatRelative(latest.created_at).toLowerCase()}
      {latest.model ? ` · ${latest.model}` : ""}
      {latest.duration_ms !== null ? ` · ${seconds(latest.duration_ms)}` : ""}
    </p>
  );
}

function Analyzing() {
  return (
    <div className="mb-4 flex items-center gap-3 rounded-control border border-ai-border bg-ai-tint px-3 py-3 text-table text-ai-ink">
      <Loader2 className="size-4 shrink-0 animate-spin" aria-hidden="true" />
      <span>
        Analyzing the inquiry with your local AI model. This usually takes 10–30 seconds; you can leave this page.
      </span>
    </div>
  );
}

function Notice({ tone, icon, children }: { tone: "amber" | "red"; icon: React.ReactNode; children: React.ReactNode }) {
  return (
    <div
      role="status"
      className={cn(
        "mb-4 flex items-start gap-2 rounded-control border px-3 py-2.5 text-table",
        tone === "amber" ? "border-warning-border bg-warning-bg text-warning-ink" : "border-danger-border bg-danger-bg text-danger-ink",
      )}
    >
      {icon}
      <p>{children}</p>
    </div>
  );
}

function Confidence({ value }: { value: number | undefined }) {
  if (value === undefined) return null;
  const pct = Math.round(value * 100);
  return (
    <span className={cn("text-label tabular", pct < 50 ? "text-warning-ink" : "text-ink-muted")} title="AI confidence for this field">
      {pct}%
    </span>
  );
}

function Result({ q, stale }: { q: Qualification; stale: boolean }) {
  const [open, setOpen] = useState(false);
  const x = q.extracted;
  const fc = q.field_confidences;
  const fields: [string, string, number | undefined][] = [
    ["Intent", INTENT_LABELS[x.intent] ?? x.intent, fc.intent],
    ["Budget", formatBudget(x.budget_amount, x.currency), fc.budget],
    ["Location", [x.location, x.preferred_area].filter(Boolean).join(" · ") || "—", fc.location],
    ["Timeline", formatTimeline(x.timeline_text, x.timeline_months), fc.timeline],
    ["Requirements", x.requirements ?? ([x.size, x.property_type].filter(Boolean).join(" ") || "—"), fc.property_type],
    ["Urgency", x.urgency === "unknown" ? "Unclear" : x.urgency[0]!.toUpperCase() + x.urgency.slice(1), undefined],
  ];

  return (
    <div className={cn(stale && "opacity-60")}>
      {q.status === "needs_review" ? (
        <Notice tone="amber" icon={<AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}>
          Needs review: {q.review_reasons.join("; ")}. Check the details before acting on this score.
        </Notice>
      ) : null}
      <div className="grid gap-5 md:grid-cols-[150px_1fr]">
        <div>
          <p className="text-[40px] font-semibold leading-none tabular">{q.score}</p>
          <p className="mt-1 text-table text-ink-muted">of 100 · {q.priority[0]!.toUpperCase() + q.priority.slice(1)} priority</p>
          <p className="mt-2 text-label text-ink-muted">Score from your scoring rules, using AI-extracted data.</p>
          <p className="mt-1 text-label text-ink-muted">AI confidence {Math.round(q.confidence * 100)}%</p>
        </div>
        <dl className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
          {fields.map(([label, value, conf]) => (
            <div key={label} className="min-w-0">
              <dt className="flex items-center justify-between gap-2 text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
                {label} <Confidence value={conf} />
              </dt>
              <dd className="mt-0.5 truncate text-body text-ink">{value}</dd>
            </div>
          ))}
        </dl>
      </div>

      {q.summary ? (
        <div className="mt-4">
          <h3 className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">Summary</h3>
          <p className="mt-1 text-body text-ink-secondary">{q.summary}</p>
        </div>
      ) : null}
      {q.missing_info.length ? (
        <div className="mt-4">
          <h3 className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">Missing information</h3>
          <ul className="mt-1.5 flex flex-wrap gap-1.5">
            {q.missing_info.map((item) => (
              <li key={item} className="rounded-badge border border-border bg-subtle px-2 py-0.5 text-label text-ink-secondary">
                {item}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {q.next_action ? (
        <div className="mt-4 rounded-control border border-ai-border bg-ai-tint px-3 py-2.5">
          <h3 className="text-label font-medium uppercase tracking-[0.04em] text-ai-ink">Suggested next action</h3>
          <p className="mt-0.5 text-table text-ink">{q.next_action}</p>
          <p className="mt-1 text-label text-ink-muted">A suggestion only. Nothing is done automatically.</p>
        </div>
      ) : null}

      <button
        type="button"
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="mt-4 inline-flex cursor-pointer items-center gap-1 text-table font-medium text-primary hover:text-primary-hover"
      >
        How is this scored?
        <ChevronDown className={cn("size-4 transition-transform", open && "rotate-180")} aria-hidden="true" />
      </button>
      {open ? (
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-table">
            <thead>
              <tr className="text-left text-label uppercase tracking-[0.04em] text-ink-muted">
                <th scope="col" className="py-1.5 font-medium">Factor</th>
                <th scope="col" className="py-1.5 font-medium">Why</th>
                <th scope="col" className="py-1.5 text-right font-medium">Weight</th>
                <th scope="col" className="py-1.5 text-right font-medium">Points</th>
              </tr>
            </thead>
            <tbody>
              {q.factors.map((f) => (
                <tr key={f.key} className="border-t border-border">
                  <td className="py-1.5 font-medium">{f.label}</td>
                  <td className="py-1.5 text-ink-secondary">{f.reason}</td>
                  <td className="py-1.5 text-right tabular text-ink-muted">
                    {f.weight} × {f.value}
                  </td>
                  <td className="py-1.5 text-right font-semibold tabular">{Math.round(f.points * 10) / 10}</td>
                </tr>
              ))}
              <tr className="border-t border-border">
                <td colSpan={3} className="py-1.5 font-semibold">
                  Total
                </td>
                <td className="py-1.5 text-right font-semibold tabular">{q.score}</td>
              </tr>
            </tbody>
          </table>
          <p className="mt-2 text-label text-ink-muted">
            The AI only reads facts from the inquiry. The score is calculated by Relay from your weights (AI Agent → Lead
            Scoring). A fact the AI wasn’t at least 50% sure about doesn’t count.
          </p>
        </div>
      ) : null}
    </div>
  );
}
