import { describe, expect, it } from "vitest";

import { DRAFT_STATUS_LABELS, draftBusy, INBOX_VIEWS, type Draft } from "@/services/inbox";

function draft(status: Draft["status"]): Draft {
  return {
    id: "d1",
    source: "ai",
    status,
    version: 1,
    subject: "",
    body: "",
    instructions: null,
    assumptions: [],
    needs_info: [],
    edited: false,
    error_message: null,
    created_by: null,
    submitted_at: null,
    approvals: [],
    created_at: "2026-12-26T10:00:00Z",
    updated_at: "2026-12-26T10:00:00Z",
  };
}

describe("inbox helpers", () => {
  it("keeps checking while the server works on a draft", () => {
    expect(draftBusy(draft("generating"))).toBe(true);
    expect(draftBusy(draft("sending"))).toBe(true);
    expect(draftBusy(draft("submitted"))).toBe(false);
    expect(draftBusy(null)).toBe(false);
  });

  it("labels every draft state and every inbox filter", () => {
    expect(DRAFT_STATUS_LABELS.submitted).toBe("Waiting for approval");
    expect(INBOX_VIEWS.map((v) => v.key)).toEqual(["all", "unread", "mine", "needs_response", "archived"]);
  });
});
