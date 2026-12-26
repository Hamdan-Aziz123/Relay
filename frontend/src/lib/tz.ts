/**
 * Time-zone helpers for the calendar, using only the browser's built-in Intl.
 *
 * Meetings are stored in UTC. The calendar shows them in the ORGANIZATION's
 * time zone (Asia/Karachi by default), even if your laptop is set to another
 * zone, so "15:00" means the same thing to everyone in the team.
 *
 * Day keys are plain strings like "2027-01-04".
 */

export interface ZonedParts {
  year: number;
  month: number; // 1-12
  day: number;
  hour: number;
  minute: number;
  weekday: number; // ISO: 1 = Monday … 7 = Sunday
}

const WEEKDAYS: Record<string, number> = { Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6, Sun: 7 };
const formatters = new Map<string, Intl.DateTimeFormat>();

function partsFormatter(timeZone: string): Intl.DateTimeFormat {
  let f = formatters.get(timeZone);
  if (!f) {
    f = new Intl.DateTimeFormat("en-US", {
      timeZone,
      hourCycle: "h23",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      weekday: "short",
    });
    formatters.set(timeZone, f);
  }
  return f;
}

export function zonedParts(date: Date, timeZone: string): ZonedParts {
  const map: Record<string, string> = {};
  for (const part of partsFormatter(timeZone).formatToParts(date)) map[part.type] = part.value;
  return {
    year: Number(map.year),
    month: Number(map.month),
    day: Number(map.day),
    hour: Number(map.hour) % 24,
    minute: Number(map.minute),
    weekday: WEEKDAYS[map.weekday ?? "Mon"] ?? 1,
  };
}

const pad = (n: number) => String(n).padStart(2, "0");

/** "2027-01-04" for the day this moment falls on in `timeZone`. */
export function dayKey(date: Date | string, timeZone: string): string {
  const p = zonedParts(typeof date === "string" ? new Date(date) : date, timeZone);
  return `${p.year}-${pad(p.month)}-${pad(p.day)}`;
}

/** Minutes since midnight in `timeZone`. */
export function minutesOfDay(date: Date | string, timeZone: string): number {
  const p = zonedParts(typeof date === "string" ? new Date(date) : date, timeZone);
  return p.hour * 60 + p.minute;
}

/** The UTC moment for a wall-clock time in `timeZone`, as an ISO string. */
export function zonedToIso(day: string, time: string, timeZone: string): string {
  const [y, m, d] = day.split("-").map(Number) as [number, number, number];
  const [hh, mm] = time.split(":").map(Number) as [number, number];
  const wanted = Date.UTC(y, m - 1, d, hh, mm);
  let guess = wanted;
  for (let i = 0; i < 3; i++) {
    const p = zonedParts(new Date(guess), timeZone);
    const shown = Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute);
    guess += wanted - shown;
  }
  return new Date(guess).toISOString();
}

export function addDays(day: string, days: number): string {
  const [y, m, d] = day.split("-").map(Number) as [number, number, number];
  const date = new Date(Date.UTC(y, m - 1, d + days));
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`;
}

/** ISO weekday (1 = Monday) of a day key. */
export function weekdayOf(day: string): number {
  const [y, m, d] = day.split("-").map(Number) as [number, number, number];
  const js = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return js === 0 ? 7 : js;
}

export function startOfWeek(day: string): string {
  return addDays(day, 1 - weekdayOf(day));
}

export function startOfMonthGrid(day: string): string {
  return startOfWeek(`${day.slice(0, 8)}01`);
}

/** "3:00 PM" in `timeZone`. */
export function formatTime(date: Date | string, timeZone: string): string {
  // Some browsers put a narrow no-break space before "PM"; use a normal space.
  return new Intl.DateTimeFormat("en-US", { timeZone, hour: "numeric", minute: "2-digit" })
    .format(typeof date === "string" ? new Date(date) : date)
    .replace(/\u202f/g, " ");
}

/** "Mon 4 Jan" for a day key. */
export function formatDay(day: string, options: Intl.DateTimeFormatOptions = { weekday: "short", day: "numeric", month: "short" }): string {
  const [y, m, d] = day.split("-").map(Number) as [number, number, number];
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", ...options }).format(new Date(Date.UTC(y, m - 1, d)));
}

/** "15:30" ↔ minutes. */
export function hhmm(minutes: number): string {
  return `${pad(Math.floor(minutes / 60))}:${pad(minutes % 60)}`;
}
export function toMinutes(value: string): number {
  const [h, m] = value.split(":").map(Number) as [number, number];
  return h * 60 + m;
}
