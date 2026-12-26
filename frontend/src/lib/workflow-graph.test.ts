import { describe, expect, it } from "vitest";

import type { Definition, NodeType } from "@/services/workflows";

import { canConnect, edgePath, newNodeId, nextPosition, summarize } from "./workflow-graph";

const type = (key: string, kind: NodeType["kind"], handles = ["out"]): NodeType => ({
  key,
  kind,
  label: key,
  description: "",
  group: "",
  handles,
  fields: [],
  default_config: {},
  dev_only: false,
  extra: {},
});

const TYPES: Record<string, NodeType> = {
  "trigger.lead_created": type("trigger.lead_created", "trigger"),
  "action.add_note": type("action.add_note", "action"),
  "condition.check": {
    ...type("condition.check", "condition", ["yes", "no", "missing"]),
    extra: {
      fields: { score: { label: "Lead score", kind: "number", options: [] } },
      operators: { number: ["gte"] },
      operator_labels: { gte: "≥" },
    },
  },
};

const node = (id: string, t: string, x = 0, config: Record<string, unknown> = {}) => ({
  id,
  type: t,
  position: { x, y: 100 },
  config,
});

const graph: Definition = {
  nodes: [node("n1", "trigger.lead_created"), node("n2", "action.add_note", 300), node("n3", "action.add_note", 600)],
  edges: [
    { id: "a", source: "n1", target: "n2", handle: "out" },
    { id: "b", source: "n2", target: "n3", handle: "out" },
  ],
};

describe("canConnect", () => {
  it("refuses loops, the trigger as target, self links and duplicates", () => {
    expect(canConnect(graph, TYPES, "n3", "out", "n2")).toEqual({
      ok: false,
      reason: "That would make a loop. Workflows must flow one way.",
    });
    expect(canConnect(graph, TYPES, "n2", "out", "n1").ok).toBe(false);
    expect(canConnect(graph, TYPES, "n2", "out", "n2").ok).toBe(false);
    expect(canConnect(graph, TYPES, "n1", "out", "n2").ok).toBe(false);
    expect(canConnect(graph, TYPES, "n1", "out", "n3")).toEqual({ ok: true });
  });
});

describe("helpers", () => {
  it("numbers new nodes after the highest id", () => {
    expect(newNodeId(graph)).toBe("n4");
    expect(newNodeId({ nodes: [], edges: [] })).toBe("n1");
  });

  it("summarises a condition in words", () => {
    const condition = node("c", "condition.check", 0, { match: "all", rules: [{ field: "score", operator: "gte", value: 60 }] });
    expect(summarize(condition, TYPES["condition.check"])).toBe("Lead score ≥ 60");
  });

  it("places a new node to the right without overlapping", () => {
    const spot = nextPosition(graph, "n1");
    expect(spot.x).toBeGreaterThan(0);
    expect(graph.nodes.some((n) => n.position.x === spot.x && n.position.y === spot.y)).toBe(false);
  });

  it("draws a curve between handles", () => {
    expect(edgePath(0, 0, 200, 50)).toMatch(/^M 0 0 C /);
  });
});
