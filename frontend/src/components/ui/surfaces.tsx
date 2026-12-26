import * as React from "react";

import { cn } from "@/lib/utils";

/** Card: white panel, 12px radius, border (flat — shadows are for floating things). */
export function Card({ className, ...props }: React.HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={cn("min-w-0 rounded-card border border-border bg-surface p-5", className)}
      {...props}
    />
  );
}

export function CardHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="mb-4 flex items-start justify-between gap-4">
      <div className="min-w-0">
        <h2 className="text-card-title font-semibold">{title}</h2>
        {description ? <p className="mt-0.5 text-table text-ink-muted">{description}</p> : null}
      </div>
      {action}
    </div>
  );
}

/** Loading placeholder; give it the size of the content it replaces. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cn("animate-pulse rounded-badge bg-border", className)} />;
}

export function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded-[4px] border border-border bg-canvas px-[5px] font-sans text-[11px] text-ink-muted">
      {children}
    </kbd>
  );
}

/** Small uppercase label used for section groups ("BRAND", "ASSIGNED TO"). */
export function Eyebrow({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("text-label font-semibold uppercase tracking-[0.06em] text-ink-muted", className)}>
      {children}
    </div>
  );
}
