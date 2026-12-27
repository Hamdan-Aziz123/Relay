/**
 * Small SVG charts for the dashboard. Plain SVG keeps the app free of a chart
 * library (nothing extra to install) and every number stays readable as text.
 */
import { formatPkrShort } from "@/lib/format";
import { cn } from "@/lib/utils";

const SERIES = [
  { key: "new", label: "New", className: "fill-primary", dot: "bg-primary" },
  { key: "qualified", label: "Qualified", className: "fill-ai", dot: "bg-ai" },
  { key: "won", label: "Won", className: "fill-success", dot: "bg-success" },
] as const;

type Week = { week_start: string; new: number; qualified: number; won: number };

function shortDate(iso: string) {
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short" }).format(new Date(`${iso}T00:00:00`));
}

export function WeeklyChart({ weeks }: { weeks: Week[] }) {
  const width = 720;
  const height = 220;
  const top = 12;
  const bottom = 28;
  const left = 28;
  const max = Math.max(1, ...weeks.map((w) => Math.max(w.new, w.qualified, w.won)));
  const step = Math.max(1, Math.ceil(max / 4));
  const ceiling = step * 4;
  const groupWidth = (width - left) / Math.max(1, weeks.length);
  const barWidth = Math.min(14, (groupWidth - 8) / 3);
  const y = (v: number) => top + (height - top - bottom) * (1 - v / ceiling);

  return (
    <div>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-56 w-full" role="img" aria-label="New, qualified and won leads per week">
        {[0, 1, 2, 3, 4].map((i) => (
          <g key={i}>
            <line x1={left} x2={width} y1={y(i * step)} y2={y(i * step)} className="stroke-border" strokeDasharray={i ? "3 3" : undefined} />
            <text x={left - 6} y={y(i * step) + 4} textAnchor="end" className="fill-ink-muted text-[10px]">
              {i * step}
            </text>
          </g>
        ))}
        {weeks.map((w, index) => {
          const x0 = left + index * groupWidth + (groupWidth - barWidth * 3 - 4) / 2;
          return (
            <g key={w.week_start}>
              {SERIES.map((series, s) => {
                const value = w[series.key];
                return (
                  <rect
                    key={series.key}
                    x={x0 + s * (barWidth + 2)}
                    y={y(value)}
                    width={barWidth}
                    height={Math.max(0, y(0) - y(value))}
                    rx={2}
                    className={series.className}
                  >
                    <title>{`Week of ${shortDate(w.week_start)}: ${value} ${series.label.toLowerCase()}`}</title>
                  </rect>
                );
              })}
              {index % 2 === 0 || weeks.length <= 8 ? (
                <text x={left + index * groupWidth + groupWidth / 2} y={height - 8} textAnchor="middle" className="fill-ink-muted text-[10px]">
                  {shortDate(w.week_start)}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
      <Legend items={SERIES.map((s) => ({ label: s.label, dot: s.dot }))} />
    </div>
  );
}

export function Legend({ items }: { items: { label: string; dot: string; value?: string }[] }) {
  return (
    <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-label text-ink-secondary">
      {items.map((item) => (
        <li key={item.label} className="flex items-center gap-1.5">
          <span className={cn("size-2.5 rounded-sm", item.dot)} aria-hidden="true" />
          {item.label}
          {item.value ? <span className="font-medium text-ink">{item.value}</span> : null}
        </li>
      ))}
    </ul>
  );
}

const STAGE_BAR: Record<string, string> = {
  blue: "bg-primary",
  violet: "bg-ai",
  cyan: "bg-cyan",
  teal: "bg-teal",
  amber: "bg-warning",
  green: "bg-success",
  slate: "bg-ink-muted",
  red: "bg-danger",
};

export function PipelineBars({ stages }: { stages: { stage_id: string; name: string; color: string; count: number; value: number }[] }) {
  const max = Math.max(1, ...stages.map((s) => s.count));
  return (
    <ul className="flex flex-col gap-2.5">
      {stages.map((s) => (
        <li key={s.stage_id} className="grid grid-cols-[110px_minmax(0,1fr)_auto] items-center gap-3 text-table">
          <span className="truncate text-ink-secondary">{s.name}</span>
          <span className="h-2.5 overflow-hidden rounded-full bg-subtle" aria-hidden="true">
            <span className={cn("block h-full rounded-full", STAGE_BAR[s.color] ?? "bg-primary")} style={{ width: `${(s.count / max) * 100}%` }} />
          </span>
          <span className="w-36 text-right tabular">
            <span className="font-semibold">{s.count}</span>
            <span className="ml-2 text-ink-muted">{s.value ? formatPkrShort(s.value) : "—"}</span>
          </span>
        </li>
      ))}
    </ul>
  );
}

/** CSS variables from globals.css, so the donut follows light / dark mode. */
const DONUT_COLORS = [1, 2, 3, 4, 5, 6, 7, 8, 9].map((n) => `var(--chart-${n})`);

export function Donut({ items }: { items: { label: string; count: number }[] }) {
  const total = items.reduce((sum, i) => sum + i.count, 0);
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  return (
    <div className="flex flex-wrap items-center gap-6">
      <svg viewBox="0 0 140 140" className="size-36 shrink-0" role="img" aria-label="New leads by source">
        <circle cx="70" cy="70" r={radius} fill="none" strokeWidth="18" className="stroke-subtle" />
        {total > 0
          ? items.map((item, index) => {
              const length = (item.count / total) * circumference;
              const circle = (
                <circle
                  key={item.label}
                  cx="70"
                  cy="70"
                  r={radius}
                  fill="none"
                  strokeWidth="18"
                  style={{ stroke: DONUT_COLORS[index % DONUT_COLORS.length] }}
                  strokeDasharray={`${length} ${circumference - length}`}
                  strokeDashoffset={-offset}
                  transform="rotate(-90 70 70)"
                >
                  <title>{`${item.label}: ${item.count}`}</title>
                </circle>
              );
              offset += length;
              return circle;
            })
          : null}
        <text x="70" y="68" textAnchor="middle" className="fill-ink text-[20px] font-semibold">
          {total}
        </text>
        <text x="70" y="86" textAnchor="middle" className="fill-ink-muted text-[10px]">
          new leads
        </text>
      </svg>
      <ul className="flex min-w-0 flex-1 flex-col gap-1.5 text-table">
        {items.map((item, index) => (
          <li key={item.label} className="flex items-center gap-2">
            <span className="size-2.5 shrink-0 rounded-sm" style={{ background: DONUT_COLORS[index % DONUT_COLORS.length] }} aria-hidden="true" />
            <span className="min-w-0 flex-1 truncate text-ink-secondary">{item.label}</span>
            <span className="tabular font-medium">{item.count}</span>
            <span className="w-10 text-right tabular text-ink-muted">{total ? Math.round((item.count / total) * 100) : 0}%</span>
          </li>
        ))}
        {items.length === 0 ? <li className="text-ink-muted">No new leads in this period.</li> : null}
      </ul>
    </div>
  );
}
