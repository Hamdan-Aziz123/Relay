/**
 * Pipeline rules on the browser side (AIStates board).
 *
 * These only make the board feel instant: the card moves at once and invalid
 * drops snap back. The server checks the same rules again on every move
 * (backend/app/services/pipeline_service.py), because the browser can't be
 * trusted to be up to date or honest.
 */

import type { Board, BoardCard } from "@/services/pipeline";
import type { Stage } from "@/services/leads";

export type MoveCheck =
  | { kind: "ok" }
  | { kind: "noop" }
  | { kind: "needs_reason" }
  | { kind: "reopen_required"; message: string; canReopen: boolean };

/** What should happen when a card from `from` is dropped on `to`? */
export function checkMove(from: Stage, to: Stage): MoveCheck {
  if (from.id === to.id) return { kind: "noop" };
  if (from.kind !== "open") {
    return {
      kind: "reopen_required",
      message: `Can’t move ${from.name} → ${to.name}. Reopen the deal first.`,
      canReopen: to.kind === "open",
    };
  }
  if (to.kind === "lost") return { kind: "needs_reason" };
  return { kind: "ok" };
}

export interface Neighbours {
  after_id: string | null; // card just above the drop point
  before_id: string | null; // card just below
}

/**
 * Move a card inside the cached board (optimistic update). Returns a new board
 * object (the old one is kept for rollback) and the neighbours at the drop point.
 */
export function moveCardInBoard(
  board: Board,
  cardId: string,
  toStageId: string,
  toIndex: number,
): { board: Board; neighbours: Neighbours } {
  let moving: BoardCard | undefined;
  const without = board.columns.map((column) => {
    const index = column.cards.findIndex((card) => card.id === cardId);
    if (index === -1) return column;
    moving = column.cards[index];
    const cards = column.cards.filter((card) => card.id !== cardId);
    if (column.stage.id === toStageId) return { ...column, cards };
    return {
      ...column,
      cards,
      count: column.count - 1,
      total_value: column.total_value - (moving?.deal_value ?? 0),
    };
  });
  if (!moving) return { board, neighbours: { after_id: null, before_id: null } };
  const card = moving;
  const fromStageId = card.stage_id;
  let neighbours: Neighbours = { after_id: null, before_id: null };

  const columns = without.map((column) => {
    if (column.stage.id !== toStageId) return column;
    const index = Math.max(0, Math.min(toIndex, column.cards.length));
    const cards = [...column.cards];
    cards.splice(index, 0, { ...card, stage_id: toStageId });
    neighbours = { after_id: cards[index - 1]?.id ?? null, before_id: cards[index + 1]?.id ?? null };
    if (fromStageId === toStageId) return { ...column, cards };
    return { ...column, cards, count: column.count + 1, total_value: column.total_value + (card.deal_value ?? 0) };
  });

  return {
    board: {
      ...board,
      columns,
      total_value: columns.filter((c) => c.stage.kind === "open").reduce((sum, c) => sum + c.total_value, 0),
    },
    neighbours,
  };
}

/** Replace one card with the server's copy (new version, etc.). */
export function replaceCard(board: Board, card: BoardCard): Board {
  return {
    ...board,
    columns: board.columns.map((column) => ({
      ...column,
      cards: column.cards.map((existing) => (existing.id === card.id ? card : existing)),
    })),
  };
}

/** "PKR 45,000,000" as on the cards (exact amount, international grouping). */
export function formatMoney(value: number | null, currency: string): string {
  if (value === null) return `${currency} —`;
  return `${currency} ${new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(value)}`;
}
