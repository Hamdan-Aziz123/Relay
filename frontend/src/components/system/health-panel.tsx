"use client";

import { AlertTriangle, CheckCircle2, CircleX, RefreshCw } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { useHealthReport } from "@/hooks/use-health-report";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import type { DependencyStatus, HealthReport, OverallState } from "@/types/health";

const OVERALL: Record<OverallState, { title: string; text: string; tone: "green" | "amber" | "red" }> = {
  ok: {
    title: "Everything is running",
    text: "Frontend, API, database and background services can all reach each other.",
    tone: "green",
  },
  degraded: {
    title: "Relay works, but some services are offline",
    text: "Features that need the offline services will wait and retry. Nothing is lost.",
    tone: "amber",
  },
  down: {
    title: "A required service is down",
    text: "Relay can't save data until PostgreSQL and Redis are reachable.",
    tone: "red",
  },
};

export function HealthPanel() {
  const { data, error, isPending, isFetching, refetch, dataUpdatedAt } = useHealthReport();

  if (isPending) return <HealthSkeleton />;

  if (error) {
    const reference = error instanceof ApiError ? error.requestId : null;
    return (
      <Card role="alert" className="border-danger-border bg-danger-bg/40">
        <div className="flex items-start gap-3">
          <CircleX className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden="true" />
          <div className="min-w-0 flex-1">
            <h2 className="text-card-title font-semibold">Can&apos;t reach the Relay API</h2>
            <p className="mt-1 text-body text-ink-secondary">{error.message}</p>
            {reference ? <p className="mt-1 text-label text-ink-muted">Error ref {reference}</p> : null}
            <Button className="mt-4" variant="secondary" onClick={() => void refetch()} loading={isFetching}>
              <RefreshCw aria-hidden="true" />
              Try again
            </Button>
          </div>
        </div>
      </Card>
    );
  }

  if (!data) return <HealthSkeleton />;

  return (
    <HealthReportView
      report={data}
      refreshing={isFetching}
      onRefresh={() => void refetch()}
      updatedAt={dataUpdatedAt}
    />
  );
}

export function HealthReportView({
  report,
  refreshing = false,
  onRefresh,
  updatedAt,
}: {
  report: HealthReport;
  refreshing?: boolean;
  onRefresh?: () => void;
  updatedAt?: number;
}) {
  const overall = OVERALL[report.status];
  return (
    <div className="flex flex-col gap-4">
      <Card
        className={cn(
          "flex flex-wrap items-start justify-between gap-4",
          overall.tone === "red" && "border-danger-border",
          overall.tone === "amber" && "border-warning-border",
        )}
      >
        <div className="flex min-w-0 items-start gap-3">
          <OverallIcon state={report.status} />
          <div className="min-w-0">
            <h2 className="text-card-title font-semibold">{overall.title}</h2>
            <p className="mt-0.5 text-body text-ink-secondary">{overall.text}</p>
            <p className="mt-1 text-label text-ink-muted">
              API version {report.version}
              {updatedAt ? ` · checked ${new Date(updatedAt).toLocaleTimeString()}` : ""} · refreshes every 15 s
            </p>
          </div>
        </div>
        {onRefresh ? (
          <Button variant="secondary" size="sm" onClick={onRefresh} loading={refreshing}>
            {refreshing ? null : <RefreshCw aria-hidden="true" />}
            Check again
          </Button>
        ) : null}
      </Card>

      <Card className="p-0">
        <ul aria-label="Services" className="divide-y divide-border">
          {report.dependencies.map((dependency) => (
            <DependencyRow key={dependency.name} dependency={dependency} />
          ))}
        </ul>
      </Card>
    </div>
  );
}

function DependencyRow({ dependency }: { dependency: DependencyStatus }) {
  const ok = dependency.status === "ok";
  return (
    <li className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-4">
      <div className="min-w-[180px] flex-1">
        <div className="flex items-center gap-2">
          <span className="text-body font-medium">{dependency.label}</span>
          {dependency.required ? (
            <span className="text-label text-ink-muted">Required</span>
          ) : (
            <span className="text-label text-ink-muted">Optional</span>
          )}
        </div>
        <p className="mt-0.5 text-table text-ink-secondary">{dependency.detail}</p>
      </div>
      <span className="tabular w-16 text-right text-table text-ink-muted">
        {formatDuration(dependency.latency_ms)}
      </span>
      <Badge
        tone={ok ? "green" : dependency.required ? "red" : "amber"}
        icon={ok ? <CheckCircle2 aria-hidden="true" /> : <CircleX aria-hidden="true" />}
        className="w-[92px] justify-center"
      >
        {ok ? "Running" : "Offline"}
      </Badge>
    </li>
  );
}

function OverallIcon({ state }: { state: OverallState }) {
  if (state === "ok") return <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success" aria-hidden="true" />;
  if (state === "degraded")
    return <AlertTriangle className="mt-0.5 size-5 shrink-0 text-warning" aria-hidden="true" />;
  return <CircleX className="mt-0.5 size-5 shrink-0 text-danger" aria-hidden="true" />;
}

function HealthSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy="true" aria-label="Checking services">
      <Card>
        <Skeleton className="h-4 w-48" />
        <Skeleton className="mt-3 h-3 w-80 max-w-full" />
      </Card>
      <Card className="flex flex-col gap-5">
        {Array.from({ length: 5 }, (_, index) => (
          <div key={index} className="flex items-center gap-4">
            <div className="flex-1">
              <Skeleton className="h-3 w-32" />
              <Skeleton className="mt-2 h-3 w-64 max-w-full" />
            </div>
            <Skeleton className="h-5 w-[92px] rounded-full" />
          </div>
        ))}
      </Card>
    </div>
  );
}
