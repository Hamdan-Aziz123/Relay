import { cn, initials } from "@/lib/utils";

/** Initials avatars with the soft colour pairs from the board. */
const PALETTE = [
  "bg-info-bg text-blue-ink",
  "bg-violet-tint text-violet-ink",
  "bg-teal-tint text-teal-ink",
  "bg-warning-bg text-amber-ink",
  "bg-pink-tint text-pink-ink",
  "bg-indigo-tint text-indigo-ink",
];

const SIZES = {
  xs: "size-6 text-[10px]",
  sm: "size-7 text-[11px]",
  md: "size-8 text-label",
  lg: "size-10 text-card-title",
} as const;

function colourFor(name: string): string {
  let hash = 0;
  for (const char of name) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return PALETTE[hash % PALETTE.length]!;
}

export function Avatar({
  name,
  size = "md",
  className,
  src,
}: {
  name: string;
  size?: keyof typeof SIZES;
  className?: string;
  /** Uploaded profile photo (Phase 9); initials are shown when there is none. */
  src?: string | null;
}) {
  if (src) {
    return (
      // eslint-disable-next-line @next/next/no-img-element -- small same-origin image behind sign-in
      <img src={src} alt={name} className={cn("shrink-0 rounded-full object-cover", SIZES[size], className)} />
    );
  }
  return (
    <span
      role="img"
      aria-label={name}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full font-semibold",
        SIZES[size],
        colourFor(name),
        className,
      )}
    >
      {initials(name)}
    </span>
  );
}

export function AvatarStack({ names, max = 4 }: { names: string[]; max?: number }) {
  const shown = names.slice(0, max);
  const extra = names.length - shown.length;
  return (
    <div className="flex">
      {shown.map((name, index) => (
        <span key={name} className={cn("flex rounded-full border-2 border-surface", index > 0 && "-ml-2")}>
          <Avatar name={name} size="sm" />
        </span>
      ))}
      {extra > 0 ? (
        <span className="-ml-2 flex size-8 items-center justify-center rounded-full border-2 border-surface bg-subtle text-[11px] font-semibold text-ink-secondary">
          +{extra}
        </span>
      ) : null}
    </div>
  );
}
