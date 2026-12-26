import { describe, expect, it } from "vitest";

import { addDays, dayKey, formatTime, minutesOfDay, startOfMonthGrid, startOfWeek, weekdayOf, zonedToIso } from "./tz";

const PKT = "Asia/Karachi";

describe("time zone helpers", () => {
  it("turns Karachi wall time into UTC and back", () => {
    expect(zonedToIso("2027-01-04", "15:00", PKT)).toBe("2027-01-04T10:00:00.000Z");
    expect(minutesOfDay("2027-01-04T10:00:00Z", PKT)).toBe(15 * 60);
    expect(formatTime("2027-01-04T10:00:00Z", PKT)).toBe("3:00 PM");
  });

  it("puts a late-evening UTC time on the next Karachi day", () => {
    expect(dayKey("2027-01-04T20:30:00Z", PKT)).toBe("2027-01-05");
  });

  it("works with day keys", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(weekdayOf("2027-01-04")).toBe(1); // a Monday
    expect(startOfWeek("2027-01-07")).toBe("2027-01-04");
    expect(startOfMonthGrid("2027-01-20")).toBe("2026-12-28");
  });
});
