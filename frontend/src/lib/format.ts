/**
 * Money formatting for Pakistani Rupees, as shown in the designs:
 *   20,000,000 → "PKR 2 Cr"      (1 crore = 10,000,000)
 *   4,500,000  → "PKR 45 Lakh"   (1 lakh  = 100,000)
 *   85,000     → "PKR 85,000"
 *
 * formatPkrFull gives the exact amount with South Asian digit grouping:
 *   20000000 → "PKR 2,00,00,000"
 */

const CRORE = 10_000_000;
const LAKH = 100_000;

function trimNumber(value: number, maxDecimals: number): string {
  return Number(value.toFixed(maxDecimals)).toString();
}

export function formatPkrShort(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "PKR —";
  const sign = amount < 0 ? "-" : "";
  const value = Math.abs(amount);
  if (value >= CRORE) return `${sign}PKR ${trimNumber(value / CRORE, 2)} Cr`;
  if (value >= LAKH) return `${sign}PKR ${trimNumber(value / LAKH, 2)} Lakh`;
  return `${sign}PKR ${new Intl.NumberFormat("en-US").format(value)}`;
}

export function formatPkrFull(amount: number): string {
  return `PKR ${new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(amount)}`;
}

/** Milliseconds → "8 ms", "1.2 s". */
export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${ms} ms`;
  return `${trimNumber(ms / 1000, 1)} s`;
}
