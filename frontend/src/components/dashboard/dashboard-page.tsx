"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Download,
  LayoutDashboard,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { NextActionBadge } from "@/components/leads/lead-badges";
import { Popover, PopoverContent, PopoverTrigger, Segmented } from "@/components/ui/overlays";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { Checkbox } from "@/components/ui/toggles";
import { useCurrentUser } from "@/hooks/use-current-user";
import { formatRelative } from "@/lib/dates";
import { formatDuration, formatPkrShort } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  dashboardCsvUrl,
  getDashboard,
  type DashboardOverview,
  type DashboardRange,
  type Kpi,
} from "@/services/dashboard";
import { getUiPrefs, setUiPrefs, type UiPrefs } from "@/services/workspace";
import { SOURCE_LABELS, type LeadSource } from "@/services/leads";

import { Donut, PipelineBars, WeeklyChart } from "./charts";

const RANGES = ["7 days", "30 days", "90 days", "12 months"] as const;
const RANGE_KEYS: Record<(typeof RANGES)[number], DashboardRange> = {
  "7 days": "7d",
  "30 days": "30d",
  "90 days": "90d",
  "12 months": "365d",
};

/** Sections people can hide with "Customize" (saved per person, Phase 10). */
const SECTIONS = [
  { key: "kpis", label: "Key numbers" },
  { key: "next_actions", label: "Next steps" },
  { key: "performance", label: "Lead performance" },
  { key: "sources", label: "Lead sources" },
  { key: "pipeline", label: "Pipeline overview" },
  { key: "activity", label: "Recent activity" },
  { key: "ai", label: "AI activity" },
  { key: "workflows", label: "Automations" },
] as const;
type SectionKey = (typeof SECTIONS)[number]["key"];

/** A row of cards: two side by side, or one at full width when the other is hidden. */
function Row({ wide, children }: { wide?: boolean; children: React.ReactNode[] }) {
  const items = children.filter(Boolean);
  if (!items.length) return null;
  return (
    <div
      className={cn(
        "grid gap-5",
        items.length > 1 && (wide ? "xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]" : "xl:grid-cols-2"),
      )}
    >
      {items}
    </div>
  );
}

const HELP: Record<string, string> = {
  total_leads: "All leads that aren't archived, right now.",
  new_leads: "Leads created in this period.",
  qualified: "New leads in this period with a score of 60 or more.",
  awaiting_contact: "Open leads nobody has contacted yet, right now.",
  won: "Leads moved to a Won stage in this period.",
  lost: "Leads moved to a Lost stage in this period.",
  conversion_rate: "Won ÷ (won + lost) in this period.",
  won_value: "Deal value (or budget) of the leads won in this period.",
  upcoming_meetings: "Meetings in the next 7 days that aren't cancelled.",
};

function formatValue(kpi: Kpi) {
  if (kpi.unit === "pkr") return formatPkrShort(kpi.value);
  if (kpi.unit === "percent") return `${kpi.value}%`;
  return new Intl.NumberFormat("en-US").format(kpi.value);
}

/** Dashboard board: KPIs with "vs previous period", weekly performance, pipeline, sources, AI and automations. */
export function DashboardPage() {
  const { can, me } = useCurrentUser();
  const [range, setRange] = useState<(typeof RANGES)[number]>("30 days");
  const key = RANGE_KEYS[range];
  const allowed = can("dashboard.view");
  const queryClient = useQueryClient();
  const prefs = useQuery({ queryKey: ["ui-prefs"], queryFn: getUiPrefs, enabled: allowed, staleTime: 300_000 });
  const savePrefs = useMutation({
    mutationFn: setUiPrefs,
    onMutate: (next: UiPrefs) => queryClient.setQueryData(["ui-prefs"], next),
    onSuccess: (saved) => queryClient.setQueryData(["ui-prefs"], saved),
  });
  const hidden = new Set(prefs.data?.dashboard_hidden ?? []);
  const on = (section: SectionKey) => !hidden.has(section);
  const toggleSection = (section: SectionKey) => {
    const next = new Set(hidden);
    if (next.has(section)) next.delete(section);
    else next.add(section);
    savePrefs.mutate({ dashboard_hidden: [...next] });
  };
  const data = useQuery({
    queryKey: ["dashboard", key],
    queryFn: () => getDashboard(key),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
    enabled: allowed,
  });

  if (!allowed) {
    return (
      <>
        <PageHeader title="Overview" />
        <EmptyState icon={LayoutDashboard} title="No access" description="Your role doesn't include the dashboard." />
      </>
    );
  }

  const d = data.data;
  return (
    <>
      <PageHeader
        title={`Welcome back${me?.user.full_name ? `, ${me.user.full_name.split(" ")[0]}` : ""}`}
        description={
          d?.scope === "assigned"
            ? "Your leads and meetings. Numbers cover only leads assigned to you."
            : "Sales activity, lead performance and customer engagement for your organization."
        }
        actions={
          <>
            <Segmented options={RANGES} value={range} onChange={setRange} label="Period" />
            <Popover>
              <PopoverTrigger asChild>
                <Button variant="secondary">
                  <SlidersHorizontal aria-hidden="true" /> Customize
                </Button>
              </PopoverTrigger>
              <PopoverContent className="w-64 p-3">
                <p className="mb-2 text-table font-semibold">Show on this page</p>
                <ul className="flex flex-col gap-2">
                  {SECTIONS.map((section) => (
                    <li key={section.key} className="flex items-center gap-2">
                      <Checkbox
                        id={`section-${section.key}`}
                        checked={on(section.key)}
                        onCheckedChange={() => toggleSection(section.key)}
                      />
                      <label htmlFor={`section-${section.key}`} className="cursor-pointer text-table">
                        {section.label}
                      </label>
                    </li>
                  ))}
                </ul>
                <p className="mt-3 text-label text-ink-muted">Saved for you only.</p>
              </PopoverContent>
            </Popover>
            <Button variant="secondary" asChild>
              <a href={dashboardCsvUrl(key)} download>
                <Download aria-hidden="true" /> Export
              </a>
            </Button>
          </>
        }
      />
      {data.isError ? <FormAlert error={data.error} className="mb-4" /> : null}
      {!d ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-28" />
          ))}
        </div>
      ) : (
        <div className={cn("flex flex-col gap-5", data.isFetching && "opacity-80")}>
          {d.workflows && d.workflows.failed_open > 0 ? (
            <Link
              href="/automations/runs?status=failed"
              className="flex items-center gap-2 rounded-card border border-danger-border bg-danger-bg px-4 py-3 text-table text-danger-ink hover:underline"
            >
              <AlertTriangle className="size-4" aria-hidden="true" />
              {d.workflows.failed_open} automation run{d.workflows.failed_open > 1 ? "s" : ""} failed and need attention.
            </Link>
          ) : null}

          {on("kpis") ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-5">
              {d.kpis.map((kpi) => (
                <KpiCard key={kpi.key} kpi={kpi} rangeLabel={range} />
              ))}
            </div>
          ) : null}

          {on("next_actions") ? <NextSteps items={d.next_actions} /> : null}

          <Row wide>
            {on("performance") ? (
            <Card key="performance">
              <CardHeader title="Lead performance" description="New, qualified and won leads per week (last 12 weeks)." />
              <WeeklyChart weeks={d.weekly} />
            </Card>
            ) : null}
            {on("sources") ? (
            <Card key="sources">
              <CardHeader title="Lead sources" description={`New leads in the last ${range}.`} />
              <Donut items={d.sources.map((s) => ({ label: SOURCE_LABELS[s.source as LeadSource] ?? s.source, count: s.count }))} />
            </Card>
            ) : null}
          </Row>

          <Row>
            {on("pipeline") ? (
            <Card key="pipeline">
              <CardHeader
                title="Pipeline overview"
                description={d.pipeline_name ? `${d.pipeline_name} · leads and value (${d.currency}) per stage, right now.` : "No pipeline yet."}
                action={
                  <Link href="/pipeline" className="text-table text-primary hover:underline">
                    Open board
                  </Link>
                }
              />
              <PipelineBars stages={d.pipeline} />
            </Card>
            ) : null}
            {on("activity") ? (
            <Card key="activity">
              <CardHeader
                title="Recent activity"
                action={
                  <Link href="/leads" className="text-table text-primary hover:underline">
                    All leads
                  </Link>
                }
              />
              {d.recent_activity.length === 0 ? (
                <p className="text-table text-ink-muted">Nothing yet. Activity appears as leads come in.</p>
              ) : (
                <ul className="flex flex-col divide-y divide-border">
                  {d.recent_activity.map((a, i) => (
                    <li key={`${a.lead_id}-${a.created_at}-${i}`} className="py-2 text-table">
                      <Link href={`/leads/${a.lead_id}`} className="font-medium hover:text-primary">
                        {a.lead_name}
                      </Link>
                      <span className="text-ink-secondary"> · {a.summary}</span>
                      <span className="block text-label text-ink-muted">
                        {a.actor ? `${a.actor} · ` : ""}
                        {formatRelative(a.created_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
            ) : null}
          </Row>

          <Row>
            {on("ai") ? (
            <Card key="ai">
              <CardHeader
                title="AI activity"
                description={`Local AI (Ollama) in the last ${range}.`}
                action={<Sparkles className="size-5 text-ai" aria-hidden="true" />}
              />
              <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
                <Stat label="Leads qualified" value={d.ai.qualified_leads} />
                <Stat label="AI tasks" value={d.ai.tasks} />
                <Stat label="Average time" value={formatDuration(d.ai.avg_duration_ms)} />
                <Stat label="Succeeded" value={d.ai.succeeded} />
                <Stat label="Needs review" value={d.ai.needs_review} />
                <Stat label="Failed" value={d.ai.failed} tone={d.ai.failed ? "danger" : undefined} />
              </dl>
            </Card>
            ) : null}
            {d.workflows && on("workflows") ? (
              <Card key="workflows">
                <CardHeader
                  title="Automations"
                  description={`Workflow runs in the last ${range}.`}
                  action={
                    <Link href="/automations/runs" className="text-table text-primary hover:underline">
                      All runs
                    </Link>
                  }
                />
                <dl className="mb-3 grid grid-cols-2 gap-4 sm:grid-cols-4">
                  <Stat label="Runs" value={d.workflows.runs} />
                  <Stat label="Completed" value={d.workflows.completed} />
                  <Stat label="Waiting approval" value={d.workflows.waiting_for_approval} />
                  <Stat label="Failed (open)" value={d.workflows.failed_open} tone={d.workflows.failed_open ? "danger" : undefined} />
                </dl>
                {d.workflows.recent_failures.length ? (
                  <ul className="flex flex-col gap-1.5">
                    {d.workflows.recent_failures.map((f) => (
                      <li key={f.run_id}>
                        <Link href={`/automations/runs/${f.run_id}`} className="block rounded-control px-2 py-1.5 text-table hover:bg-subtle">
                          <span className="font-medium">{f.workflow_name}</span>
                          {f.lead_name ? <span className="text-ink-secondary"> · {f.lead_name}</span> : null}
                          <span className="block truncate text-label text-danger-ink">{f.error_summary}</span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-table text-ink-muted">No failures. 🎉</p>
                )}
              </Card>
            ) : null}
          </Row>
          <p className="text-label text-ink-muted">
            Updated {formatRelative(d.generated_at)} · times in {d.timezone}
          </p>
        </div>
      )}
    </>
  );
}

function NextSteps({ items }: { items: DashboardOverview["next_actions"] }) {
  return (
    <Card>
      <CardHeader
        title="Next steps"
        description="Leads that need someone now. Suggestions only, from simple rules."
        action={
          <Link href="/leads" className="text-table text-primary hover:underline">
            All leads
          </Link>
        }
      />
      {items.length === 0 ? (
        <p className="text-table text-ink-muted">Nothing waiting. Every open lead has an owner and recent contact.</p>
      ) : (
        <ul className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">
          {items.map((item) => (
            <li key={item.lead_id}>
              <Link
                href={`/leads/${item.lead_id}`}
                className="flex flex-col gap-1.5 rounded-control border border-border px-3 py-2.5 hover:bg-canvas"
              >
                <span className="flex items-center justify-between gap-2 text-table">
                  <span className="truncate font-medium">{item.lead_name}</span>
                  <span className="shrink-0 text-label text-ink-muted">{item.owner_name ?? "Unassigned"}</span>
                </span>
                <NextActionBadge action={item.action} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function KpiCard({ kpi, rangeLabel }: { kpi: Kpi; rangeLabel: string }) {
  const up = (kpi.delta_pct ?? 0) >= 0;
  const goodWhenUp = kpi.key !== "lost";
  return (
    <Card className="flex flex-col gap-1">
      <p className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted" title={HELP[kpi.key]}>
        {kpi.label}
      </p>
      <p className="text-[26px] font-semibold leading-8 tabular">{formatValue(kpi)}</p>
      {kpi.previous === null ? (
        <p className="text-label text-ink-muted">{HELP[kpi.key]}</p>
      ) : kpi.delta_pct === null ? (
        <p className="text-label text-ink-muted">No data in the previous {rangeLabel}</p>
      ) : (
        <p className={cn("flex items-center gap-1 text-label", up === goodWhenUp ? "text-success-ink" : "text-danger-ink")}>
          {up ? <ArrowUpRight className="size-3.5" aria-hidden="true" /> : <ArrowDownRight className="size-3.5" aria-hidden="true" />}
          {Math.abs(kpi.delta_pct)}% <span className="text-ink-muted">vs previous {rangeLabel}</span>
        </p>
      )}
    </Card>
  );
}

function Stat({ label, value, tone }: { label: string; value: string | number; tone?: "danger" }) {
  return (
    <div>
      <dt className="text-label text-ink-muted">{label}</dt>
      <dd className={cn("text-[20px] font-semibold tabular", tone === "danger" && "text-danger-ink")}>{value}</dd>
    </div>
  );
}
