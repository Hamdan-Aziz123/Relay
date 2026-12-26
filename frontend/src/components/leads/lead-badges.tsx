import { Badge, ScoreBadge, type BadgeTone } from "@/components/ui/badge";
import { Sparkles } from "lucide-react";

import { PRIORITY_LABELS, type NextAction, type Priority, type Stage } from "@/services/leads";

const STAGE_COLOR_TONES: Record<string, BadgeTone> = {
  blue: "blue",
  violet: "violet",
  cyan: "cyan",
  teal: "cyan",
  amber: "amber",
  green: "green",
  slate: "slate",
  red: "red",
};

/** Stage badge in the stage's colour (New blue, Qualified violet, … from the board). */
export function StageBadge({ stage }: { stage: Pick<Stage, "name" | "color"> }) {
  return <Badge tone={STAGE_COLOR_TONES[stage.color] ?? "slate"}>{stage.name}</Badge>;
}

const PRIORITY_TONES: Record<Priority, BadgeTone> = { high: "red", medium: "amber", low: "slate" };

export function PriorityBadge({ priority }: { priority: Priority | null }) {
  if (!priority) return <span className="text-ink-disabled">—</span>;
  return <Badge tone={PRIORITY_TONES[priority]}>{PRIORITY_LABELS[priority]}</Badge>;
}

/**
 * AI score column. While the AI works the cell says "Analyzing"; a lead that
 * hasn't been analysed shows "—" rather than a misleading 0.
 */
export function LeadScore({ score, status }: { score: number | null; status: string }) {
  if (status === "processing") return <span className="text-table font-medium text-ai-ink">Analyzing…</span>;
  if (status === "pending") return <span className="text-table text-ai-ink">Queued</span>;
  if (score !== null) {
    return (
      <span className="inline-flex items-center gap-1">
        <ScoreBadge score={score} />
        {status === "needs_review" ? (
          <span className="text-label font-medium text-warning-ink" title="AI result needs a person to check it">
            Review
          </span>
        ) : null}
      </span>
    );
  }
  if (status === "needs_review") return <span className="text-table font-medium text-warning-ink">Review</span>;
  if (status === "failed") return <span className="text-table text-danger-ink" title="AI qualification failed">AI failed</span>;
  return <span className="text-ink-disabled">—</span>;
}

const NEXT_TONES: Record<NextAction["tone"], BadgeTone> = {
  urgent: "red",
  warning: "amber",
  info: "blue",
  ai: "ai",
};

/** "What to do next" (Phase 10). AI ideas are labelled as suggestions. */
export function NextActionBadge({ action }: { action: NextAction | null | undefined }) {
  if (!action) return <span className="text-ink-disabled">—</span>;
  if (action.tone === "ai") {
    return (
      <Badge tone="ai" icon={<Sparkles aria-hidden="true" />} title={`AI suggests: ${action.label}`} className="max-w-full">
        <span className="truncate">AI: {action.label}</span>
      </Badge>
    );
  }
  return (
    <Badge tone={NEXT_TONES[action.tone]} title={action.label} className="max-w-full">
      <span className="truncate">{action.label}</span>
    </Badge>
  );
}
