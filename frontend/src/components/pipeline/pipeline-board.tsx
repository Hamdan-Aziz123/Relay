"use client";

import {
  closestCorners,
  DndContext,
  DragOverlay,
  KeyboardSensor,
  PointerSensor,
  useDroppable,
  useSensor,
  useSensors,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { useQueryClient } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { StageBadge } from "@/components/leads/lead-badges";
import { LostReasonDialog } from "@/components/pipeline/lost-reason-dialog";
import { Button } from "@/components/ui/button";
import { useCurrentUser } from "@/hooks/use-current-user";
import { formatPkrShort } from "@/lib/format";
import { checkMove, moveCardInBoard, replaceCard, type Neighbours } from "@/lib/pipeline-rules";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import type { Stage } from "@/services/leads";
import {
  getColumnPage,
  moveLead,
  reopenLead,
  type Board,
  type BoardCard,
  type BoardColumn,
  type BoardQuery,
  type StageMoveResult,
} from "@/services/pipeline";

import { CardBody, PipelineCard } from "./pipeline-card";

interface PendingLost {
  card: BoardCard;
  stage: Stage;
  index: number;
}

function money(value: number, currency: string): string {
  return currency === "PKR" ? formatPkrShort(value) : `${currency} ${value.toLocaleString("en-US")}`;
}

/**
 * The drag-and-drop board (Pipeline + AIStates boards).
 *
 * Optimistic update: the card moves in the browser at once, the API is
 * called, and if the server says no the board snaps back to its saved copy.
 * The server is the source of truth for every rule.
 */
export function PipelineBoard({
  board,
  queryKey,
  query,
}: {
  board: Board;
  queryKey: readonly unknown[];
  query: BoardQuery;
}) {
  const queryClient = useQueryClient();
  const { me, scope } = useCurrentUser();
  const [activeCard, setActiveCard] = useState<BoardCard | null>(null);
  const [overStageId, setOverStageId] = useState<string | null>(null);
  const [pendingLost, setPendingLost] = useState<PendingLost | null>(null);
  const [collapsed, setCollapsed] = useState<Set<string>>(
    () => new Set(board.columns.filter((c) => c.stage.kind === "lost").map((c) => c.stage.id)),
  );
  const [loadingMore, setLoadingMore] = useState<string | null>(null);

  const sensors = useSensors(
    // A small distance, so a click on the name still opens the lead.
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const moveScope = scope("pipeline.move_stage");
  const canMove = (card: BoardCard) =>
    moveScope === "all" || (moveScope === "assigned" && card.owner?.membership_id === me?.membership_id);
  const stages = board.columns.map((c) => c.stage);
  const stageById = (id: string) => stages.find((s) => s.id === id);
  const manual = query.sort === "manual";

  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["pipeline"] });
    void queryClient.invalidateQueries({ queryKey: ["leads"] });
  }

  function handleError(error: unknown, snapshot: Board | undefined) {
    if (snapshot) queryClient.setQueryData(queryKey, snapshot);
    const message = error instanceof Error ? error.message : "The move was not saved.";
    toast.error(message);
    if (error instanceof ApiError && (error.code === "VERSION_CONFLICT" || error.status === 404)) refresh();
  }

  async function undo(result: StageMoveResult) {
    try {
      const { card, from_stage: from, to_stage: to } = result;
      if (to.kind !== "open" && from.kind === "open") {
        await reopenLead(card.id, { version: card.version, stage_id: from.id });
      } else {
        await moveLead(card.id, {
          stage_id: from.id,
          version: card.version,
          lost_reason: result.previous_lost_reason,
          lost_details: result.previous_lost_details,
        });
      }
      toast.success(`${card.full_name} moved back to ${from.name}`);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Couldn’t undo the move.");
    } finally {
      refresh();
    }
  }

  function successToast(result: StageMoveResult) {
    if (result.from_stage.id === result.to_stage.id) return;
    toast.success(`${result.card.full_name} moved to ${result.to_stage.name} · activity logged`, {
      action: { label: "Undo", onClick: () => void undo(result) },
      duration: 8000,
    });
  }

  /** Optimistic move, then the API call; rollback on error. */
  async function commitMove(card: BoardCard, stage: Stage, index: number, lost?: { reason: string; details: string | null }) {
    const snapshot = queryClient.getQueryData<Board>(queryKey);
    let neighbours: Neighbours = { after_id: null, before_id: null };
    if (snapshot) {
      const moved = moveCardInBoard(snapshot, card.id, stage.id, index);
      neighbours = moved.neighbours;
      queryClient.setQueryData(queryKey, moved.board);
    }
    try {
      const result = await moveLead(card.id, {
        stage_id: stage.id,
        version: card.version,
        lost_reason: lost?.reason ?? null,
        lost_details: lost?.details ?? null,
        ...(manual ? neighbours : {}),
      });
      queryClient.setQueryData<Board>(queryKey, (current) => (current ? replaceCard(current, result.card) : current));
      successToast(result);
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
      if (!manual) void queryClient.invalidateQueries({ queryKey }); // re-sort by the chosen order
    } catch (error) {
      handleError(error, snapshot);
    }
  }

  async function reopenTo(card: BoardCard, stage: Stage) {
    try {
      const result = await reopenLead(card.id, { version: card.version, stage_id: stage.id });
      successToast(result);
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Couldn’t reopen the lead.");
    } finally {
      refresh();
    }
  }

  /** Every way of moving (drag, keyboard, "Move to" menu) comes here. */
  function requestMove(card: BoardCard, stage: Stage, index: number) {
    const from = stageById(card.stage_id);
    if (!from) return;
    if (from.id === stage.id) {
      if (manual) void commitMove(card, stage, index); // reorder inside the column
      return;
    }
    const check = checkMove(from, stage);
    if (check.kind === "reopen_required") {
      // AIStates "Invalid move": nothing is saved, the card stays in its column.
      toast.error(check.message, {
        description: check.canReopen ? `Reopen ${card.full_name} and move it to ${stage.name}?` : undefined,
        action: check.canReopen ? { label: "Reopen", onClick: () => void reopenTo(card, stage) } : undefined,
        duration: 8000,
      });
      return;
    }
    if (check.kind === "needs_reason") {
      setPendingLost({ card, stage, index });
      return;
    }
    void commitMove(card, stage, index);
  }

  function findCard(id: string): BoardCard | undefined {
    for (const column of board.columns) {
      const card = column.cards.find((c) => c.id === id);
      if (card) return card;
    }
    return undefined;
  }

  function targetOf(event: DragOverEvent | DragEndEvent): { stage: Stage; index: number } | null {
    const over = event.over;
    if (!over) return null;
    const data = over.data.current as { type?: string; stageId?: string } | undefined;
    const stageId = data?.stageId;
    const stage = stageId ? stageById(stageId) : undefined;
    if (!stage) return null;
    const column = board.columns.find((c) => c.stage.id === stage.id);
    if (!column) return null;
    if (data?.type === "card") {
      const index = column.cards.findIndex((c) => c.id === over.id);
      return { stage, index: index === -1 ? column.cards.length : index };
    }
    // Dropped on the column itself: top of the list, like a new card.
    return { stage, index: 0 };
  }

  function onDragStart(event: DragStartEvent) {
    setActiveCard(findCard(String(event.active.id)) ?? null);
  }

  function onDragOver(event: DragOverEvent) {
    setOverStageId(targetOf(event)?.stage.id ?? null);
  }

  function onDragEnd(event: DragEndEvent) {
    const card = findCard(String(event.active.id));
    const target = targetOf(event);
    setActiveCard(null);
    setOverStageId(null);
    if (card && target) requestMove(card, target.stage, target.index);
  }

  async function loadMore(column: BoardColumn) {
    if (column.next_offset === null) return;
    setLoadingMore(column.stage.id);
    try {
      const page = await getColumnPage(column.stage.id, query, column.next_offset);
      queryClient.setQueryData<Board>(queryKey, (current) =>
        current
          ? {
              ...current,
              columns: current.columns.map((c) =>
                c.stage.id === column.stage.id
                  ? {
                      ...c,
                      cards: [...c.cards, ...page.cards.filter((p) => !c.cards.some((x) => x.id === p.id))],
                      next_offset: page.next_offset,
                    }
                  : c,
              ),
            }
          : current,
      );
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Couldn’t load more leads.");
    } finally {
      setLoadingMore(null);
    }
  }

  return (
    <>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCorners}
        onDragStart={onDragStart}
        onDragOver={onDragOver}
        onDragEnd={onDragEnd}
        onDragCancel={() => {
          setActiveCard(null);
          setOverStageId(null);
        }}
        accessibility={{
          screenReaderInstructions: {
            draggable: "Press Space to pick up the lead. Use the arrow keys to move it, Space to drop, Escape to cancel.",
          },
        }}
      >
        <div className="flex min-h-[60vh] gap-4 overflow-x-auto pb-4" role="list" aria-label="Pipeline stages">
          {board.columns.map((column) => (
            <StageColumn
              key={column.stage.id}
              column={column}
              currency={board.currency}
              stages={stages}
              collapsed={collapsed.has(column.stage.id)}
              highlighted={overStageId === column.stage.id && activeCard?.stage_id !== column.stage.id}
              onToggle={() => {
                const next = new Set(collapsed);
                if (next.has(column.stage.id)) next.delete(column.stage.id);
                else next.add(column.stage.id);
                setCollapsed(next);
              }}
              canMove={canMove}
              onMoveTo={(card, stage) => requestMove(card, stage, 0)}
              onLoadMore={() => void loadMore(column)}
              loadingMore={loadingMore === column.stage.id}
            />
          ))}
        </div>
        <DragOverlay>{activeCard ? <CardBody card={activeCard} dragging /> : null}</DragOverlay>
      </DndContext>
      <LostReasonDialog
        stage={pendingLost?.stage ?? null}
        reasons={board.lost_reasons}
        onCancel={() => setPendingLost(null)}
        onConfirm={(reason, details) => {
          if (pendingLost) void commitMove(pendingLost.card, pendingLost.stage, pendingLost.index, { reason, details });
          setPendingLost(null);
        }}
      />
    </>
  );
}

function StageColumn({
  column,
  currency,
  stages,
  collapsed,
  highlighted,
  onToggle,
  canMove,
  onMoveTo,
  onLoadMore,
  loadingMore,
}: {
  column: BoardColumn;
  currency: string;
  stages: Stage[];
  collapsed: boolean;
  highlighted: boolean;
  onToggle: () => void;
  canMove: (card: BoardCard) => boolean;
  onMoveTo: (card: BoardCard, stage: Stage) => void;
  onLoadMore: () => void;
  loadingMore: boolean;
}) {
  const { setNodeRef } = useDroppable({ id: `column-${column.stage.id}`, data: { type: "column", stageId: column.stage.id } });
  const remaining = column.count - column.cards.length;

  if (collapsed) {
    return (
      <section
        ref={setNodeRef}
        role="listitem"
        aria-label={`${column.stage.name} stage, collapsed`}
        className={cn(
          "flex w-14 shrink-0 flex-col items-center gap-3 rounded-card border border-border bg-subtle py-3",
          highlighted && "border-primary bg-hover",
        )}
      >
        <button
          type="button"
          onClick={onToggle}
          aria-label={`Expand ${column.stage.name}`}
          className="flex size-7 cursor-pointer items-center justify-center rounded-badge text-ink-muted hover:bg-surface"
        >
          <ChevronRight className="size-4" aria-hidden="true" />
        </button>
        <span className="text-table font-semibold text-ink-secondary [writing-mode:vertical-rl]">
          {column.stage.name} · {column.count}
        </span>
        {highlighted ? <span className="sr-only">Drop to move to {column.stage.name}</span> : null}
      </section>
    );
  }

  return (
    <section
      ref={setNodeRef}
      role="listitem"
      aria-label={`${column.stage.name} stage`}
      className={cn(
        "flex w-72 shrink-0 flex-col rounded-card border border-border bg-subtle",
        highlighted && "border-primary bg-hover ring-2 ring-primary/30",
      )}
    >
      <header className="border-b border-border px-3 py-2.5">
        <div className="flex items-center gap-2">
          <StageBadge stage={column.stage} />
          <span className="text-table font-semibold tabular text-ink-secondary">{column.count.toLocaleString("en-US")}</span>
          <button
            type="button"
            onClick={onToggle}
            aria-label={`Collapse ${column.stage.name}`}
            className="ml-auto flex size-7 cursor-pointer items-center justify-center rounded-badge text-ink-muted hover:bg-surface"
          >
            <ChevronLeft className="size-4" aria-hidden="true" />
          </button>
        </div>
        <p className="mt-1 text-label text-ink-muted">{money(column.total_value, currency)} total</p>
      </header>
      <SortableContext items={column.cards.map((c) => c.id)} strategy={verticalListSortingStrategy}>
        <div className="flex flex-1 flex-col gap-2 p-2">
          {column.cards.map((card) => (
            <PipelineCard
              key={card.id}
              card={card}
              stages={stages}
              canMove={canMove(card)}
              onMoveTo={(stage) => onMoveTo(card, stage)}
            />
          ))}
          {highlighted ? (
            <div className="rounded-control border-2 border-dashed border-primary bg-surface/60 p-3 text-center text-table font-medium text-primary">
              Drop to move to {column.stage.name}
            </div>
          ) : null}
          {column.cards.length === 0 && !highlighted ? (
            <p className="px-2 py-6 text-center text-table text-ink-muted">No leads in {column.stage.name}</p>
          ) : null}
          {column.next_offset !== null && remaining > 0 ? (
            <Button variant="ghost" size="sm" loading={loadingMore} onClick={onLoadMore}>
              Load {remaining.toLocaleString("en-US")} more
            </Button>
          ) : null}
        </div>
      </SortableContext>
    </section>
  );
}
