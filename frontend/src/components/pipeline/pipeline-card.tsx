"use client";

import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { CalendarClock, MoreHorizontal } from "lucide-react";
import Link from "next/link";

import { LeadScore, PriorityBadge } from "@/components/leads/lead-badges";
import { Avatar } from "@/components/ui/avatar";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { formatRelative } from "@/lib/dates";
import { formatMoney } from "@/lib/pipeline-rules";
import { cn } from "@/lib/utils";
import { SOURCE_LABELS, type Stage } from "@/services/leads";
import type { BoardCard } from "@/services/pipeline";

function followUpLabel(card: BoardCard): string | null {
  if (!card.next_follow_up_at) return null;
  const due = new Date(card.next_follow_up_at);
  const today = new Date();
  const sameDay = due.toDateString() === today.toDateString();
  if (due < today && !sameDay) return "Follow-up overdue";
  if (sameDay) return "Follow up today";
  return `Follow up ${due.toLocaleDateString("en-GB", { day: "numeric", month: "short" })}`;
}

/** The card's content (also used by the drag preview). */
export function CardBody({ card, dragging = false }: { card: BoardCard; dragging?: boolean }) {
  const followUp = followUpLabel(card);
  return (
    <div
      className={cn(
        "rounded-control border border-border bg-surface p-3 text-table shadow-card",
        dragging && "rotate-1 border-primary shadow-lg",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <Link
          href={`/leads/${card.id}`}
          draggable={false}
          className="min-w-0 truncate text-body font-semibold text-ink hover:underline"
        >
          {card.full_name}
        </Link>
        <LeadScore score={card.score} status={card.qualification_status} />
      </div>
      {card.interest ? <p className="mt-1 truncate text-ink-secondary">{card.interest}</p> : null}
      <p className="mt-0.5 truncate text-ink-muted">
        {[card.location, SOURCE_LABELS[card.source]].filter(Boolean).join(" · ")}
      </p>
      <p className="mt-2 font-medium tabular text-ink">{formatMoney(card.deal_value, card.currency)}</p>
      <div className="mt-2 flex items-center gap-2">
        {card.priority ? <PriorityBadge priority={card.priority} /> : null}
        {card.owner ? <Avatar name={card.owner.full_name} size="xs" /> : null}
        <span className={cn("ml-auto flex items-center gap-1 text-label", followUp ? "text-warning-ink" : "text-ink-muted")}>
          {followUp ? <CalendarClock className="size-3" aria-hidden="true" /> : null}
          {followUp ?? formatRelative(card.last_activity_at)}
        </span>
      </div>
    </div>
  );
}

/**
 * A draggable card (AIStates board: default / hover / dragging). Mouse: drag
 * to move, click the name to open. Keyboard: Tab to the card, Space to pick
 * up, arrows to move, Space to drop. The "…" menu offers "Move to" for anyone
 * who prefers not to drag.
 */
export function PipelineCard({
  card,
  stages,
  canMove,
  onMoveTo,
}: {
  card: BoardCard;
  stages: Stage[];
  canMove: boolean;
  onMoveTo: (stage: Stage) => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } = useSortable({
    id: card.id,
    data: { type: "card", stageId: card.stage_id },
    disabled: !canMove,
  });

  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Transform.toString(transform), transition }}
      className={cn("group relative", isDragging && "opacity-40")}
      {...attributes}
      {...listeners}
      aria-label={`${card.full_name}. ${canMove ? "Press Space to move between stages." : ""}`}
      title={canMove ? "Drag to move · click the name to open" : undefined}
    >
      <CardBody card={card} />
      {canMove ? (
        <div className="absolute bottom-2 right-2 opacity-0 focus-within:opacity-100 group-hover:opacity-100">
          <DropdownMenu>
            <DropdownMenuTrigger
              aria-label={`Move ${card.full_name} to another stage`}
              onPointerDown={(event) => event.stopPropagation()}
              onKeyDown={(event) => event.stopPropagation()}
              className="flex size-6 cursor-pointer items-center justify-center rounded-badge bg-surface text-ink-muted shadow-card hover:bg-subtle"
            >
              <MoreHorizontal className="size-3.5" aria-hidden="true" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuLabel>Move to</DropdownMenuLabel>
              {stages
                .filter((stage) => stage.id !== card.stage_id)
                .map((stage) => (
                  <DropdownMenuItem key={stage.id} onSelect={() => onMoveTo(stage)}>
                    {stage.name}
                  </DropdownMenuItem>
                ))}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      ) : null}
    </div>
  );
}
