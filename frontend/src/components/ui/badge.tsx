import { cva, type VariantProps } from "class-variance-authority";
import { Sparkles } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

/**
 * Quiet badges: tinted background, dark text, and a dot or icon so status
 * never relies on colour alone (design system rule).
 */
const badgeVariants = cva(
  "inline-flex items-center gap-[5px] whitespace-nowrap rounded-full px-2 py-0.5 text-label font-medium leading-[18px] [&_svg]:size-3 [&_svg]:shrink-0",
  {
    variants: {
      tone: {
        blue: "bg-info-bg text-info-ink",
        violet: "bg-violet-tint text-violet-ink",
        ai: "bg-ai-tint text-ai-ink",
        cyan: "bg-cyan-tint text-cyan-ink",
        amber: "bg-warning-bg text-warning-ink",
        green: "bg-success-bg text-success-ink",
        red: "bg-danger-bg text-danger-ink",
        slate: "bg-subtle text-ink-secondary",
      },
    },
    defaultVariants: { tone: "slate" },
  },
);

export type BadgeTone = NonNullable<VariantProps<typeof badgeVariants>["tone"]>;

export interface BadgeProps
  extends React.HTMLAttributes<HTMLSpanElement>,
    VariantProps<typeof badgeVariants> {
  /** Show a small coloured dot before the text (default when no icon is given). */
  dot?: boolean;
  icon?: React.ReactNode;
}

export function Badge({ className, tone, dot = true, icon, children, ...props }: BadgeProps) {
  return (
    <span className={cn(badgeVariants({ tone }), className)} {...props}>
      {icon ?? (dot ? <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-current" /> : null)}
      {children}
    </span>
  );
}

/** Pipeline stage → badge colour (from the board). */
export const STAGE_TONES: Record<string, BadgeTone> = {
  New: "blue",
  Qualified: "violet",
  Contacted: "cyan",
  Proposal: "amber",
  Won: "green",
  Lost: "slate",
};

export const PRIORITY_TONES: Record<string, BadgeTone> = {
  High: "red",
  Medium: "amber",
  Low: "slate",
};

/** AI score chip: green ≥ 70, amber 40–69, slate below (matches default priority bands). */
export function ScoreBadge({ score, className }: { score: number; className?: string }) {
  const tone = score >= 70 ? "bg-success-bg text-success-ink" : score >= 40 ? "bg-warning-bg text-warning-ink" : "bg-subtle text-ink-secondary";
  return (
    <span
      title="AI score"
      aria-label={`AI score ${score}`}
      className={cn("tabular inline-flex items-center gap-1 rounded-badge px-2 py-0.5 text-label font-semibold", tone, className)}
    >
      <Sparkles className="size-3" aria-hidden="true" />
      {score}
    </span>
  );
}

export { badgeVariants };
