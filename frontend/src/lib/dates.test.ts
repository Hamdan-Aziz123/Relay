import { describe, expect, it } from "vitest";

import { formatDate, formatExpiry, formatRelative } from "./dates";

const now = new Date("2026-12-23T12:00:00Z");

describe("dates", () => {
  it("formats dates like the designs", () => {
    expect(formatDate("2026-01-03T10:00:00Z", "UTC")).toBe("3 Jan 2026");
    expect(formatDate(null)).toBe("—");
  });

  it("formats relative times", () => {
    expect(formatRelative("2026-12-23T11:59:40Z", now)).toBe("Now");
    expect(formatRelative("2026-12-23T11:48:00Z", now)).toBe("12 min ago");
    expect(formatRelative("2026-12-23T11:00:00Z", now)).toBe("1 h ago");
    expect(formatRelative("2026-12-22T10:00:00Z", now)).toBe("Yesterday");
    expect(formatRelative("2026-12-20T12:00:00Z", now)).toBe("3 days ago");
    expect(formatRelative("2026-10-20T12:00:00Z", now)).toBe("2 months ago");
    expect(formatRelative(null, now)).toBe("Never");
  });

  it("formats invitation expiry", () => {
    expect(formatExpiry("2026-12-28T13:00:00Z", now)).toBe("expires in 5 days");
    expect(formatExpiry("2026-12-24T13:00:00Z", now)).toBe("expires in 1 day");
    expect(formatExpiry("2026-12-23T15:00:00Z", now)).toBe("expires in 3 h");
    expect(formatExpiry("2026-12-22T12:00:00Z", now)).toBe("expired");
  });
});
