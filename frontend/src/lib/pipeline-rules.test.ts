import { describe, expect, it } from "vitest";

import type { Board, BoardCard } from "@/services/pipeline";
import type { Stage } from "@/services/leads";

import { checkMove, formatMoney, moveCardInBoard, replaceCard } from "./pipeline-rules";

const stage = (id: string, name: string, kind: Stage["kind"] = "open", position = 1): Stage => ({
  id,
  name,
  kind,
  color: "blue",
  position,
});
const NEW = stage("new", "New");
const QUALIFIED = stage("qualified", "Qualified", "open", 2);
const WON = stage("won", "Won", "won", 5);
const LOST = stage("lost", "Lost", "lost", 6);

function card(id: string, stageId: string, value: number | null = 1_000_000): BoardCard {
  return {
    id,
    stage_id: stageId,
    version: 1,
    full_name: id,
    score: null,
    qualification_status: "pending",
    priority: null,
    interest: null,
    location: null,
    source: "manual",
    deal_value: value,
    currency: "PKR",
    owner: null,
    last_activity_at: "2026-12-26T10:00:00Z",
    next_follow_up_at: null,
    next_follow_up_note: null,
  };
}

function board(): Board {
  return {
    pipeline: { id: "p", name: "Sales", stages: [NEW, QUALIFIED, WON, LOST] },
    pipelines: [{ id: "p", name: "Sales", is_default: true }],
    columns: [
      { stage: NEW, count: 2, total_value: 3_000_000, cards: [card("a", "new"), card("b", "new", 2_000_000)], next_offset: null },
      { stage: QUALIFIED, count: 1, total_value: 1_000_000, cards: [card("c", "qualified")], next_offset: null },
      { stage: WON, count: 0, total_value: 0, cards: [], next_offset: null },
      { stage: LOST, count: 0, total_value: 0, cards: [], next_offset: null },
    ],
    total_count: 3,
    total_value: 4_000_000,
    currency: "PKR",
    lost_reasons: ["Other"],
  };
}

describe("checkMove (same rules as the server)", () => {
  it("allows open → open and open → Won", () => {
    expect(checkMove(NEW, QUALIFIED)).toEqual({ kind: "ok" });
    expect(checkMove(QUALIFIED, WON)).toEqual({ kind: "ok" });
  });

  it("asks for a reason when moving to Lost", () => {
    expect(checkMove(NEW, LOST)).toEqual({ kind: "needs_reason" });
  });

  it("refuses moves out of Won/Lost until the deal is reopened", () => {
    const result = checkMove(WON, NEW);
    expect(result.kind).toBe("reopen_required");
    expect(result).toMatchObject({ message: "Can’t move Won → New. Reopen the deal first.", canReopen: true });
    expect(checkMove(WON, LOST)).toMatchObject({ kind: "reopen_required", canReopen: false });
  });

  it("does nothing when dropped on the same stage", () => {
    expect(checkMove(NEW, NEW)).toEqual({ kind: "noop" });
  });
});

describe("moveCardInBoard (optimistic update)", () => {
  it("moves the card, counts and totals, and reports neighbours", () => {
    const original = board();
    const { board: next, neighbours } = moveCardInBoard(original, "b", "qualified", 0);
    expect(next.columns[0]?.cards.map((c) => c.id)).toEqual(["a"]);
    expect(next.columns[0]?.count).toBe(1);
    expect(next.columns[0]?.total_value).toBe(1_000_000);
    expect(next.columns[1]?.cards.map((c) => c.id)).toEqual(["b", "c"]);
    expect(next.columns[1]?.count).toBe(2);
    expect(next.columns[1]?.total_value).toBe(3_000_000);
    expect(next.columns[1]?.cards[0]?.stage_id).toBe("qualified");
    expect(neighbours).toEqual({ after_id: null, before_id: "c" });
    expect(next.total_value).toBe(4_000_000);
    // The original is untouched, so a failed request can roll back to it.
    expect(original.columns[0]?.cards.map((c) => c.id)).toEqual(["a", "b"]);
  });

  it("reorders inside one column without changing counts", () => {
    const { board: next, neighbours } = moveCardInBoard(board(), "a", "new", 1);
    expect(next.columns[0]?.cards.map((c) => c.id)).toEqual(["b", "a"]);
    expect(next.columns[0]?.count).toBe(2);
    expect(neighbours).toEqual({ after_id: "b", before_id: null });
  });

  it("removes won value from the open pipeline total", () => {
    const { board: next } = moveCardInBoard(board(), "c", "won", 0);
    expect(next.total_value).toBe(3_000_000);
  });

  it("replaces a card with the server copy", () => {
    const updated = { ...card("c", "qualified"), version: 2 };
    expect(replaceCard(board(), updated).columns[1]?.cards[0]?.version).toBe(2);
  });
});

it("formats money like the cards", () => {
  expect(formatMoney(45_000_000, "PKR")).toBe("PKR 45,000,000");
  expect(formatMoney(null, "PKR")).toBe("PKR —");
});
