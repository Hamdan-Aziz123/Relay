import { Badge, ScoreBadge, type BadgeTone } from "@/components/ui/badge";
import { PRIORITY_LABELS, type Priority, type Stage } from "@/services/leads";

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
 * AI score column. Until AI qualification exists (Phase 5) there is no score;
 * "Waiting" makes clear the lead hasn't been analysed rather than scoring 0.
 */
export function LeadScore({ score, status }: { score: number | null; status: string }) {
  if (score !== null) return <ScoreBadge score={score} />;
  if (status === "processing") return <span className="text-table text-ai-ink">Analyzing</span>;
  if (status === "pending") return <span className="text-table text-ink-muted">Waiting</span>;
  return <span className="text-ink-disabled">—</span>;
}
