import { cn } from "@/lib/utils";

/** The Relay mark from the design board: two linked squares on primary blue. */
export function RelayLogo({ size = 32, className }: { size?: number; className?: string }) {
  return (
    <span
      className={cn("flex shrink-0 items-center justify-center bg-primary-fill", className)}
      style={{ width: size, height: size, borderRadius: Math.round(size * 0.28) }}
    >
      <svg
        role="img"
        aria-label="Relay logo"
        width={Math.round(size * 0.62)}
        height={Math.round(size * 0.62)}
        viewBox="0 0 24 24"
        fill="none"
        stroke="#FFFFFF"
        strokeWidth="2.4"
        strokeLinecap="round"
      >
        <rect x="3" y="3" width="8" height="8" rx="2.5" />
        <rect x="13" y="13" width="8" height="8" rx="2.5" />
        <path d="M7 11v2.5a2.5 2.5 0 0 0 2.5 2.5H13" />
      </svg>
    </span>
  );
}
