"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronDown, Columns3, Plus, Search, Settings2, X } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useMemo, useState } from "react";

import { LeadFormDrawer } from "@/components/leads/lead-form-drawer";
import { PageHeader } from "@/components/layout/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/form-controls";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
  Segmented,
} from "@/components/ui/overlays";
import { Skeleton } from "@/components/ui/surfaces";
import { useCurrentUser } from "@/hooks/use-current-user";
import { useDirectory } from "@/hooks/use-workspace-data";
import { formatPkrShort } from "@/lib/format";
import { cn } from "@/lib/utils";
import { PRIORITY_LABELS, type Priority } from "@/services/leads";
import { BOARD_SORT_LABELS, getBoard, type BoardQuery, type BoardSort } from "@/services/pipeline";

import { PipelineBoard } from "./pipeline-board";
import { PipelineList } from "./pipeline-list";

const CREATED_PRESETS = [
  { key: "30", label: "Last 30 days", days: 30 },
  { key: "90", label: "Last 90 days", days: 90 },
  { key: "365", label: "Last 12 months", days: 365 },
] as const;

function isoDaysAgo(days: number): string {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return date.toISOString().slice(0, 10);
}

function toggle<T>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value];
}

/** Pipeline board page: selector, search, filters, sort, Board/List (Pipeline board). */
export function PipelinePage() {
  const { can, me } = useCurrentUser();
  const directory = useDirectory();
  const [pipelineId, setPipelineId] = useState<string | undefined>();
  const [search, setSearch] = useState("");
  const [owners, setOwners] = useState<string[]>([]);
  const [priorities, setPriorities] = useState<Priority[]>([]);
  const [created, setCreated] = useState("");
  const [sort, setSort] = useState<BoardSort>("last_activity");
  const [view, setView] = useState<"Board" | "List">("Board");
  const [adding, setAdding] = useState(false);
  const deferredSearch = useDeferredValue(search.trim());

  const preset = CREATED_PRESETS.find((p) => p.key === created);
  const query: BoardQuery = useMemo(
    () => ({
      pipeline_id: pipelineId,
      q: deferredSearch || undefined,
      owner: owners,
      priority: priorities,
      created_from: preset ? isoDaysAgo(preset.days) : undefined,
      sort,
    }),
    [pipelineId, deferredSearch, owners, priorities, preset, sort],
  );
  const queryKey = useMemo(() => ["pipeline", "board", query] as const, [query]);
  const board = useQuery({ queryKey, queryFn: () => getBoard(query), placeholderData: keepPreviousData });

  const chips: { label: string; clear: () => void }[] = [];
  if (owners.length) {
    const names = owners.map((id) =>
      id === "unassigned" ? "Unassigned" : directory.data?.find((m) => m.membership_id === id)?.full_name ?? "Member",
    );
    chips.push({ label: `Owner: ${names.join(", ")}`, clear: () => setOwners([]) });
  }
  if (priorities.length)
    chips.push({ label: `Priority: ${priorities.map((p) => PRIORITY_LABELS[p]).join(" or ")}`, clear: () => setPriorities([]) });
  if (preset) chips.push({ label: preset.label, clear: () => setCreated("") });

  const data = board.data;

  return (
    <>
      <PageHeader
        title="Sales Pipeline"
        description="Track opportunities from first inquiry to successful conversion."
        actions={
          <>
            {can("org.settings") ? (
              <Button variant="secondary" asChild>
                <Link href="/settings/pipelines">
                  <Settings2 aria-hidden="true" /> Edit stages
                </Link>
              </Button>
            ) : null}
            {can("leads.create") ? (
              <Button onClick={() => setAdding(true)}>
                <Plus aria-hidden="true" /> Add Lead
              </Button>
            ) : null}
          </>
        }
      />

      <div className="mb-3 flex flex-wrap items-center gap-2">
        {data && data.pipelines.length > 1 ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="secondary" size="sm">
                {data.pipeline.name} <ChevronDown aria-hidden="true" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuLabel>Pipelines</DropdownMenuLabel>
              {data.pipelines.map((p) => (
                <DropdownMenuItem key={p.id} onSelect={() => setPipelineId(p.id)}>
                  {p.name}
                  {p.is_default ? <span className="ml-auto text-label text-ink-muted">Default</span> : null}
                </DropdownMenuItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : data ? (
          <span className="px-1 text-table font-semibold">{data.pipeline.name}</span>
        ) : null}
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-3 size-4 text-ink-muted" aria-hidden="true" />
          <Input
            type="search"
            aria-label="Search leads in pipeline"
            placeholder="Search leads in pipeline…"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {can("leads.assign") ? (
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="secondary" size="sm" className={cn(owners.length > 0 && "border-primary text-primary")}>
                {owners.length ? `Owners · ${owners.length}` : "All owners"} <ChevronDown aria-hidden="true" />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuCheckboxItem
                checked={owners.includes("unassigned")}
                onCheckedChange={() => setOwners(toggle(owners, "unassigned"))}
                onSelect={(e) => e.preventDefault()}
              >
                Unassigned
              </DropdownMenuCheckboxItem>
              {directory.data?.map((member) => (
                <DropdownMenuCheckboxItem
                  key={member.membership_id}
                  checked={owners.includes(member.membership_id)}
                  onCheckedChange={() => setOwners(toggle(owners, member.membership_id))}
                  onSelect={(e) => e.preventDefault()}
                >
                  {member.full_name}
                  {member.membership_id === me?.membership_id ? " (you)" : ""}
                </DropdownMenuCheckboxItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        ) : null}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="secondary" size="sm" className={cn(preset && "border-primary text-primary")}>
              {preset?.label ?? "Any time"} <ChevronDown aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            <DropdownMenuItem onSelect={() => setCreated("")}>Any time</DropdownMenuItem>
            {CREATED_PRESETS.map((option) => (
              <DropdownMenuItem key={option.key} onSelect={() => setCreated(option.key)}>
                {option.label}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="secondary" size="sm" className={cn(priorities.length > 0 && "border-primary text-primary")}>
              Priority {priorities.length ? `· ${priorities.length}` : ""} <ChevronDown aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            {(Object.keys(PRIORITY_LABELS) as Priority[]).map((priority) => (
              <DropdownMenuCheckboxItem
                key={priority}
                checked={priorities.includes(priority)}
                onCheckedChange={() => setPriorities(toggle(priorities, priority))}
                onSelect={(e) => e.preventDefault()}
              >
                {PRIORITY_LABELS[priority]}
              </DropdownMenuCheckboxItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="secondary" size="sm">
              Sort: {BOARD_SORT_LABELS[sort]} <ChevronDown aria-hidden="true" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent>
            {(Object.keys(BOARD_SORT_LABELS) as BoardSort[]).map((key) => (
              <DropdownMenuItem key={key} onSelect={() => setSort(key)}>
                {BOARD_SORT_LABELS[key]}
                {key === "manual" ? <span className="ml-auto text-label text-ink-muted">drag to reorder</span> : null}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
        <div className="ml-auto">
          <Segmented options={["Board", "List"] as const} value={view} onChange={setView} label="View" />
        </div>
      </div>

      {data ? (
        <div className="mb-4 flex flex-wrap items-center gap-2 text-table text-ink-secondary">
          <span className="font-medium text-ink">
            {data.total_count.toLocaleString("en-US")} lead{data.total_count === 1 ? "" : "s"} ·{" "}
            {data.currency === "PKR" ? formatPkrShort(data.total_value) : data.total_value.toLocaleString("en-US")} in
            pipeline
          </span>
          {chips.map((chip) => (
            <span key={chip.label} className="inline-flex items-center gap-1 rounded-full border border-border bg-surface py-0.5 pl-3 pr-1">
              {chip.label}
              <button
                type="button"
                aria-label={`Remove filter ${chip.label}`}
                onClick={chip.clear}
                className="flex size-5 cursor-pointer items-center justify-center rounded-full text-ink-muted hover:bg-subtle"
              >
                <X className="size-3" aria-hidden="true" />
              </button>
            </span>
          ))}
          {chips.length ? (
            <button
              type="button"
              className="cursor-pointer font-medium text-primary hover:text-primary-hover"
              onClick={() => {
                setOwners([]);
                setPriorities([]);
                setCreated("");
              }}
            >
              Clear
            </button>
          ) : null}
        </div>
      ) : null}

      {board.isError ? (
        <FormAlert error={board.error} />
      ) : board.isPending || !data ? (
        <div className="flex gap-4">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-96 w-72 shrink-0" />
          ))}
        </div>
      ) : data.total_count === 0 && !deferredSearch && chips.length === 0 ? (
        <EmptyState
          icon={Columns3}
          title="No leads in this pipeline yet"
          description="New inquiries from your website form land in the first stage automatically."
          action={can("leads.create") ? <Button onClick={() => setAdding(true)}>Add Lead</Button> : undefined}
        />
      ) : view === "Board" ? (
        <PipelineBoard key={data.pipeline.id} board={data} queryKey={queryKey} query={query} />
      ) : (
        <PipelineList board={data} query={query} />
      )}

      <LeadFormDrawer open={adding} onOpenChange={setAdding} />
    </>
  );
}
