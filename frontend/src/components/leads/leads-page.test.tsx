import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LeadScore, PriorityBadge, StageBadge } from "./lead-badges";
import { pageList } from "./leads-page";

describe("pageList", () => {
  it("shows every page when there are few", () => {
    expect(pageList(1, 3)).toEqual([1, 2, 3]);
  });

  it("collapses long ranges like the board (1 2 3 … 129)", () => {
    expect(pageList(1, 129)).toEqual([1, 2, "…", 129]);
    expect(pageList(2, 129)).toEqual([1, 2, 3, "…", 129]);
    expect(pageList(60, 129)).toEqual([1, 2, "…", 59, 60, 61, "…", 129]);
    expect(pageList(129, 129)).toEqual([1, 2, "…", 128, 129]);
  });
});

describe("lead badges", () => {
  it("shows stage and priority as text, not colour alone", () => {
    render(
      <>
        <StageBadge stage={{ name: "Qualified", color: "violet" }} />
        <PriorityBadge priority="high" />
      </>,
    );
    expect(screen.getByText("Qualified")).toBeInTheDocument();
    expect(screen.getByText("High")).toBeInTheDocument();
  });

  it("says when a lead is waiting for AI instead of showing a zero score", () => {
    render(<LeadScore score={null} status="pending" />);
    expect(screen.getByText("Waiting")).toBeInTheDocument();
  });
});
