/** Choices for organization settings (same lists as backend/app/schemas/organization.py). */

export const INDUSTRIES = [
  "Real Estate",
  "Marketing Agency",
  "Professional Services",
  "Education",
  "Healthcare Services",
  "Retail",
  "Other",
] as const;

export const DATE_FORMATS = [
  { value: "DD MMM YYYY", example: "21 Dec 2026" },
  { value: "DD/MM/YYYY", example: "21/12/2026" },
  { value: "MM/DD/YYYY", example: "12/21/2026" },
  { value: "YYYY-MM-DD", example: "2026-12-21" },
] as const;

export const CURRENCIES = [
  { value: "PKR", label: "PKR — Pakistani Rupee" },
  { value: "USD", label: "USD — US Dollar" },
  { value: "AED", label: "AED — UAE Dirham" },
  { value: "SAR", label: "SAR — Saudi Riyal" },
  { value: "GBP", label: "GBP — British Pound" },
  { value: "EUR", label: "EUR — Euro" },
] as const;

/** Common time zones first; the browser supplies the full list when it can. */
export const COMMON_TIMEZONES = ["Asia/Karachi", "Asia/Dubai", "Asia/Riyadh", "Europe/London", "America/New_York", "UTC"];

export function allTimezones(): string[] {
  try {
    const list = (Intl as unknown as { supportedValuesOf?: (key: string) => string[] }).supportedValuesOf?.("timeZone");
    if (list && list.length > 0) {
      return [...COMMON_TIMEZONES, ...list.filter((zone) => !COMMON_TIMEZONES.includes(zone))];
    }
  } catch {
    /* older browser: fall through */
  }
  return COMMON_TIMEZONES;
}

/** "(GMT+5) Asia/Karachi" as on the boards. */
export function timezoneLabel(zone: string): string {
  try {
    const part = new Intl.DateTimeFormat("en-US", { timeZone: zone, timeZoneName: "shortOffset" })
      .formatToParts(new Date())
      .find((p) => p.type === "timeZoneName");
    return part ? `(${part.value}) ${zone}` : zone;
  } catch {
    return zone;
  }
}
