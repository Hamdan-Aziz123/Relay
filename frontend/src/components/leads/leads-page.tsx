"use client";

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Columns3,
  Download,
  ExternalLink,
  MoreHorizontal,
  Plus,
  Search,
  SearchX,
  Upload,
  Users,
  X,
} from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { LeadScore, NextActionBadge, PriorityBadge, StageBadge } from "@/components/leads/lead-badges";
import { LeadFormDrawer } from "@/components/leads/lead-form-drawer";
import { LostReasonDialog } from "@/components/pipeline/lost-reason-dialog";
import { PageHeader } from "@/components/layout/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect } from "@/components/ui/form-controls";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/overlays";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { Checkbox } from "@/components/ui/toggles";
import { useCurrentUser } from "@/hooks/use-current-user";
import { useDirectory, usePipelines } from "@/hooks/use-workspace-data";
import { formatDate, formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import { isAnalyzing } from "@/services/ai";
import {
  bulkLeads,
  exportUrl,
  getLeadCounts,
  listLeads,
  PRIORITY_LABELS,
  SOURCE_LABELS,
  type LeadFilters,
  type LeadListItem,
  type LeadQuery,
  type LeadSource,
  type LeadView,
  type Priority,
  type SortField,
  type Stage,
} from "@/services/leads";

const VIEWS: { key: LeadView; label: string }[] = [
  { key: "all", label: "All leads" },
  { key: "mine", label: "My leads" },
  { key: "unassigned", label: "Unassigned" },
  { key: "needs_review", label: "Needs review" },
  { key: "archived", label: "Archived" },
];

const COLUMNS = [
  { key: "company", label: "Company" },
  { key: "phone", label: "Phone" },
  { key: "source", label: "Source" },
  { key: "stage", label: "Stage" },
  { key: "score", label: "AI Score" },
  { key: "priority", label: "Priority" },
  { key: "owner", label: "Assigned To" },
  { key: "activity", label: "Last Activity" },
  { key: "next", label: "Next Step" },
  { key: "created", label: "Created" },
] as const;
type ColumnKey = (typeof COLUMNS)[number]["key"];
const COLUMNS_STORAGE = "relay.leads.columns";

const CREATED_PRESETS = [
  { key: "7", label: "Last 7 days", days: 7 },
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

/** Leads board: views, search, filters, chips, columns, selection, bulk actions, pagination. */
export function LeadsPage() {
  const { can, me } = useCurrentUser();
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const pipelines = usePipelines();
  const directory = useDirectory();
  const stages = pipelines.data?.[0]?.stages ?? [];

  const [view, setView] = useState<LeadView>("all");
  const [search, setSearch] = useState("");
  const [stageFilter, setStageFilter] = useState<string[]>([]);
  const [priorityFilter, setPriorityFilter] = useState<Priority[]>([]);
  const [sourceFilter, setSourceFilter] = useState<LeadSource[]>([]);
  const [ownerFilter, setOwnerFilter] = useState<string[]>([]);
  const [createdPreset, setCreatedPreset] = useState<string>("");
  const [sort, setSort] = useState<SortField>("created_at");
  const [order, setOrder] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState<LeadQuery["page_size"]>(10);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [hidden, setHidden] = useState<Set<ColumnKey>>(new Set());
  const [adding, setAdding] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [lostDialogStage, setLostDialogStage] = useState<Stage | null>(null);
  const deferredSearch = useDeferredValue(search.trim());

  // "New → New Lead" in the header opens the drawer through ?new=1.
  useEffect(() => {
    const source = params.get("source");
    if (source && source in SOURCE_LABELS) {
      setSourceFilter([source as LeadSource]); // e.g. "View imported leads" after an import
      router.replace("/leads");
    }
    if (params.get("new") === "1") {
      setAdding(true);
      router.replace("/leads");
    }
  }, [params, router]);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem(COLUMNS_STORAGE);
      if (saved) setHidden(new Set(JSON.parse(saved) as ColumnKey[]));
    } catch {
      /* ignore broken or unavailable storage */
    }
  }, []);

  const preset = CREATED_PRESETS.find((p) => p.key === createdPreset);
  const filters: LeadFilters = useMemo(
    () => ({
      view,
      q: deferredSearch || undefined,
      stage: stageFilter,
      priority: priorityFilter,
      source: sourceFilter,
      owner: ownerFilter,
      created_from: preset ? isoDaysAgo(preset.days) : undefined,
    }),
    [view, deferredSearch, stageFilter, priorityFilter, sourceFilter, ownerFilter, preset],
  );

  // Any change of filters goes back to page 1 and clears the selection.
  useEffect(() => {
    setPage(1);
    setSelected(new Set());
  }, [filters, pageSize]);

  const leads = useQuery({
    queryKey: ["leads", "list", filters, sort, order, page, pageSize],
    queryFn: () => listLeads({ ...filters, sort, order, page, page_size: pageSize }),
    placeholderData: keepPreviousData,
    // While the AI is analyzing a lead on this page, check back for its score.
    refetchInterval: (q) => (q.state.data?.items.some((lead) => isAnalyzing(lead.qualification_status)) ? 5000 : false),
  });
  const counts = useQuery({ queryKey: ["leads", "counts"], queryFn: getLeadCounts });

  const bulk = useMutation({
    mutationFn: bulkLeads,
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
      setSelected(new Set());
      setConfirmArchive(false);
      setLostDialogStage(null);
      toast.success(
        `${result.updated} lead${result.updated === 1 ? "" : "s"} updated` +
          (result.skipped ? ` · ${result.skipped} skipped (no change or not allowed)` : ""),
      );
    },
    onError: (error) => toast.error(error.message),
  });

  const items = leads.data?.items ?? [];
  const total = leads.data?.total ?? 0;
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const activeFilterCount =
    stageFilter.length + priorityFilter.length + sourceFilter.length + ownerFilter.length + (preset ? 1 : 0);
  const anyFilter = activeFilterCount > 0 || Boolean(deferredSearch);
  const allOnPageSelected = items.length > 0 && items.every((lead) => selected.has(lead.id));
  const show = (key: ColumnKey) => !hidden.has(key);

  function clearFilters() {
    setStageFilter([]);
    setPriorityFilter([]);
    setSourceFilter([]);
    setOwnerFilter([]);
    setCreatedPreset("");
    setSearch("");
  }

  function setColumn(key: ColumnKey, visible: boolean) {
    const next = new Set(hidden);
    if (visible) next.delete(key);
    else next.add(key);
    setHidden(next);
    try {
      window.localStorage.setItem(COLUMNS_STORAGE, JSON.stringify([...next]));
    } catch {
      /* ignore */
    }
  }

  function sortBy(field: SortField) {
    if (sort === field) setOrder(order === "asc" ? "desc" : "asc");
    else {
      setSort(field);
      setOrder(field === "full_name" ? "asc" : "desc");
    }
  }

  const ownerName = (id: string) =>
    id === "unassigned" ? "Unassigned" : directory.data?.find((m) => m.membership_id === id)?.full_name ?? "Member";
  const stageName = (id: string) => stages.find((s) => s.id === id)?.name ?? "Stage";
  const chips: { label: string; clear: () => void }[] = [];
  if (stageFilter.length) chips.push({ label: `Stage: ${stageFilter.map(stageName).join(", ")}`, clear: () => setStageFilter([]) });
  if (priorityFilter.length)
    chips.push({ label: `Priority: ${priorityFilter.map((p) => PRIORITY_LABELS[p]).join(", ")}`, clear: () => setPriorityFilter([]) });
  if (sourceFilter.length)
    chips.push({ label: `Source: ${sourceFilter.map((s) => SOURCE_LABELS[s]).join(", ")}`, clear: () => setSourceFilter([]) });
  if (ownerFilter.length) chips.push({ label: `Assigned: ${ownerFilter.map(ownerName).join(", ")}`, clear: () => setOwnerFilter([]) });
  if (preset) chips.push({ label: `Created: ${preset.label}`, clear: () => setCreatedPreset("") });

  const selectedIds = [...selected];
  const formUrl = me?.organization ? `/f/${me.organization.slug}` : null;

  return (
    <>
      <PageHeader
        title="Leads"
        description="Manage and organize all customer opportunities."
        actions={
          <>
            <Button variant="secondary" asChild>
              <a href={exportUrl(filters)} download>
                <Download aria-hidden="true" /> Export
              </a>
            </Button>
            {can("leads.import") ? (
              <Button variant="secondary" asChild>
                <Link href="/leads/import">
                  <Upload aria-hidden="true" /> Import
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

      <nav aria-label="Lead views" className="mb-4 flex gap-6 overflow-x-auto border-b border-border">
        {VIEWS.map((item) => {
          const active = view === item.key;
          const count = counts.data?.[item.key];
          return (
            <button
              key={item.key}
              type="button"
              aria-current={active ? "page" : undefined}
              onClick={() => setView(item.key)}
              className={cn(
                "-mb-px cursor-pointer whitespace-nowrap border-b-2 px-0.5 py-2.5 text-body font-medium",
                active ? "border-primary font-semibold text-ink" : "border-transparent text-ink-muted hover:text-ink",
              )}
            >
              {item.label}
              {count !== undefined && item.key !== "archived" ? (
                <span className="ml-1 tabular text-ink-muted">· {count.toLocaleString("en-US")}</span>
              ) : null}
            </button>
          );
        })}
      </nav>

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="relative w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-3 size-4 text-ink-muted" aria-hidden="true" />
          <Input
            type="search"
            aria-label="Search by name, email, phone…"
            placeholder="Search by name, email, phone…"
            className="pl-9"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <FilterMenu label="Stage" count={stageFilter.length}>
          {stages.map((stage) => (
            <DropdownMenuCheckboxItem
              key={stage.id}
              checked={stageFilter.includes(stage.id)}
              onCheckedChange={() => setStageFilter(toggle(stageFilter, stage.id))}
              onSelect={(e) => e.preventDefault()}
            >
              {stage.name}
            </DropdownMenuCheckboxItem>
          ))}
        </FilterMenu>
        <FilterMenu label="Priority" count={priorityFilter.length}>
          {(Object.keys(PRIORITY_LABELS) as Priority[]).map((priority) => (
            <DropdownMenuCheckboxItem
              key={priority}
              checked={priorityFilter.includes(priority)}
              onCheckedChange={() => setPriorityFilter(toggle(priorityFilter, priority))}
              onSelect={(e) => e.preventDefault()}
            >
              {PRIORITY_LABELS[priority]}
            </DropdownMenuCheckboxItem>
          ))}
        </FilterMenu>
        <FilterMenu label="Source" count={sourceFilter.length}>
          {(Object.keys(SOURCE_LABELS) as LeadSource[]).map((source) => (
            <DropdownMenuCheckboxItem
              key={source}
              checked={sourceFilter.includes(source)}
              onCheckedChange={() => setSourceFilter(toggle(sourceFilter, source))}
              onSelect={(e) => e.preventDefault()}
            >
              {SOURCE_LABELS[source]}
            </DropdownMenuCheckboxItem>
          ))}
        </FilterMenu>
        {can("leads.assign") ? (
          <FilterMenu label="Assigned to" count={ownerFilter.length}>
            <DropdownMenuCheckboxItem
              checked={ownerFilter.includes("unassigned")}
              onCheckedChange={() => setOwnerFilter(toggle(ownerFilter, "unassigned"))}
              onSelect={(e) => e.preventDefault()}
            >
              Unassigned
            </DropdownMenuCheckboxItem>
            {directory.data?.map((member) => (
              <DropdownMenuCheckboxItem
                key={member.membership_id}
                checked={ownerFilter.includes(member.membership_id)}
                onCheckedChange={() => setOwnerFilter(toggle(ownerFilter, member.membership_id))}
                onSelect={(e) => e.preventDefault()}
              >
                {member.full_name}
              </DropdownMenuCheckboxItem>
            ))}
          </FilterMenu>
        ) : null}
        <FilterMenu label="Created" count={preset ? 1 : 0}>
          {CREATED_PRESETS.map((option) => (
            <DropdownMenuCheckboxItem
              key={option.key}
              checked={createdPreset === option.key}
              onCheckedChange={() => setCreatedPreset(createdPreset === option.key ? "" : option.key)}
            >
              {option.label}
            </DropdownMenuCheckboxItem>
          ))}
        </FilterMenu>
        <div className="ml-auto">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="secondary" size="sm">
                <Columns3 aria-hidden="true" /> Columns
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end">
              <DropdownMenuLabel>Show columns</DropdownMenuLabel>
              {COLUMNS.map((column) => (
                <DropdownMenuCheckboxItem
                  key={column.key}
                  checked={show(column.key)}
                  onCheckedChange={(checked) => setColumn(column.key, checked === true)}
                  onSelect={(e) => e.preventDefault()}
                >
                  {column.label}
                </DropdownMenuCheckboxItem>
              ))}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>

      {chips.length > 0 ? (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {chips.map((chip) => (
            <span key={chip.label} className="inline-flex items-center gap-1 rounded-full border border-border bg-surface py-1 pl-3 pr-1 text-table">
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
          <button type="button" onClick={clearFilters} className="cursor-pointer text-table font-medium text-primary hover:text-primary-hover">
            Clear filters
          </button>
        </div>
      ) : null}

      {selected.size > 0 ? (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-control border border-primary/30 bg-hover px-3 py-2" role="region" aria-label="Bulk actions">
          <span className="text-table font-semibold">{selected.size} selected</span>
          {can("leads.assign") ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="secondary" size="sm" disabled={bulk.isPending}>
                  Assign <ChevronDown aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent>
                {directory.data?.map((member) => (
                  <DropdownMenuItem
                    key={member.membership_id}
                    onSelect={() => bulk.mutate({ lead_ids: selectedIds, action: "assign", owner_membership_id: member.membership_id })}
                  >
                    {member.full_name}
                  </DropdownMenuItem>
                ))}
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={() => bulk.mutate({ lead_ids: selectedIds, action: "assign", unassign: true })}>
                  Unassign
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
          {can("pipeline.move_stage") ? (
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="secondary" size="sm" disabled={bulk.isPending}>
                  Change stage <ChevronDown aria-hidden="true" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent>
                {stages.map((stage) => (
                  <DropdownMenuItem
                    key={stage.id}
                    onSelect={() =>
                      stage.kind === "lost"
                        ? setLostDialogStage(stage)
                        : bulk.mutate({ lead_ids: selectedIds, action: "change_stage", stage_id: stage.id })
                    }
                  >
                    {stage.name}
                  </DropdownMenuItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          ) : null}
          {can("leads.archive") ? (
            view === "archived" ? (
              <Button variant="secondary" size="sm" loading={bulk.isPending} onClick={() => bulk.mutate({ lead_ids: selectedIds, action: "restore" })}>
                Restore
              </Button>
            ) : (
              <Button variant="destructive-outline" size="sm" onClick={() => setConfirmArchive(true)}>
                Archive
              </Button>
            )
          ) : null}
          <Button variant="ghost" size="sm" onClick={() => setSelected(new Set())}>
            Clear selection
          </Button>
        </div>
      ) : null}

      {leads.isError ? (
        <Card className="text-center">
          <h2 className="text-card-title font-semibold">Couldn’t load leads</h2>
          <FormAlert error={leads.error} className="mx-auto my-3 max-w-md text-left" />
          <Button variant="secondary" onClick={() => void leads.refetch()}>
            Try again
          </Button>
        </Card>
      ) : !leads.isPending && total === 0 ? (
        anyFilter || view !== "all" ? (
          <EmptyState
            icon={SearchX}
            title={deferredSearch ? `No results for “${deferredSearch}”` : "No leads here"}
            description={
              anyFilter
                ? `Try fewer words or clear some filters.${activeFilterCount ? ` ${activeFilterCount} filter${activeFilterCount === 1 ? " is" : "s are"} active.` : ""}`
                : "Nothing in this view yet."
            }
            action={anyFilter ? <Button variant="secondary" onClick={clearFilters}>Clear filters</Button> : undefined}
          />
        ) : (
          <EmptyState
            icon={Users}
            title="No leads yet"
            description="Add your first lead, or share your inquiry form to start capturing leads."
            action={
              <>
                {can("leads.create") ? <Button onClick={() => setAdding(true)}>Add Lead</Button> : null}
                {formUrl ? (
                  <Button variant="secondary" asChild>
                    <a href={formUrl} target="_blank" rel="noreferrer">
                      <ExternalLink aria-hidden="true" /> Open inquiry form
                    </a>
                  </Button>
                ) : null}
              </>
            }
          />
        )
      ) : (
        <Card className="overflow-x-auto p-0">
          {/* Phones: one card per lead (Mobile board). From 768 px: the table. */}
          <ul className="divide-y divide-border md:hidden" aria-label="Leads">
            {leads.isPending
              ? Array.from({ length: 4 }, (_, index) => (
                  <li key={index} className="p-4">
                    <Skeleton className="h-14 w-full" />
                  </li>
                ))
              : items.map((lead) => <LeadCard key={lead.id} lead={lead} />)}
          </ul>
          <table className="hidden w-full min-w-[1100px] border-separate border-spacing-0 text-table md:table">
            <thead>
              <tr className="text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
                <th scope="col" className="w-10 border-b border-border bg-canvas px-4 py-2.5">
                  <Checkbox
                    aria-label="Select all leads on this page"
                    checked={allOnPageSelected}
                    onCheckedChange={(checked) => {
                      const next = new Set(selected);
                      for (const lead of items) {
                        if (checked === true) next.add(lead.id);
                        else next.delete(lead.id);
                      }
                      setSelected(next);
                    }}
                  />
                </th>
                <SortHeader label="Customer" field="full_name" sort={sort} order={order} onSort={sortBy} />
                {show("company") ? <Th>Company</Th> : null}
                {show("phone") ? <Th>Phone</Th> : null}
                {show("source") ? <Th>Source</Th> : null}
                {show("stage") ? <Th>Stage</Th> : null}
                {show("score") ? <SortHeader label="AI Score" field="score" sort={sort} order={order} onSort={sortBy} /> : null}
                {show("priority") ? <Th>Priority</Th> : null}
                {show("owner") ? <Th>Assigned To</Th> : null}
                {show("activity") ? (
                  <SortHeader label="Last Activity" field="last_activity_at" sort={sort} order={order} onSort={sortBy} />
                ) : null}
                {show("next") ? <Th>Next Step</Th> : null}
                {show("created") ? <SortHeader label="Created" field="created_at" sort={sort} order={order} onSort={sortBy} /> : null}
                <Th>
                  <span className="sr-only">Actions</span>
                </Th>
              </tr>
            </thead>
            <tbody>
              {leads.isPending
                ? Array.from({ length: pageSize > 10 ? 10 : pageSize }, (_, index) => (
                    <tr key={index}>
                      <td colSpan={12} className="border-b border-border px-4 py-3">
                        <Skeleton className="h-8 w-full" />
                      </td>
                    </tr>
                  ))
                : items.map((lead) => (
                    <LeadRow
                      key={lead.id}
                      lead={lead}
                      show={show}
                      selected={selected.has(lead.id)}
                      onSelect={(checked) => {
                        const next = new Set(selected);
                        if (checked) next.add(lead.id);
                        else next.delete(lead.id);
                        setSelected(next);
                      }}
                      canArchive={can("leads.archive")}
                      onArchive={(archive) => bulk.mutate({ lead_ids: [lead.id], action: archive ? "archive" : "restore" })}
                    />
                  ))}
            </tbody>
          </table>
          <div className="flex flex-wrap items-center gap-3 border-t border-border px-4 py-3 text-table text-ink-secondary">
            <span>
              {total === 0
                ? "No leads"
                : `Showing ${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)} of ${total.toLocaleString("en-US")} leads`}
            </span>
            <label className="ml-auto flex items-center gap-2">
              Rows per page
              <span className="w-20">
                <NativeSelect
                  aria-label="Rows per page"
                  className="h-8"
                  value={pageSize}
                  onChange={(e) => setPageSize(Number(e.target.value) as LeadQuery["page_size"])}
                >
                  {[10, 25, 50, 100].map((size) => (
                    <option key={size} value={size}>
                      {size}
                    </option>
                  ))}
                </NativeSelect>
              </span>
            </label>
            <Pagination page={page} pageCount={pageCount} onPage={setPage} />
          </div>
        </Card>
      )}

      <LeadFormDrawer open={adding} onOpenChange={setAdding} />
      <ConfirmDialog
        open={confirmArchive}
        onOpenChange={setConfirmArchive}
        title={`Archive ${selected.size} lead${selected.size === 1 ? "" : "s"}?`}
        description="Archived leads leave every list but keep their history. You can restore them from the Archived view."
        confirmLabel="Archive"
        loading={bulk.isPending}
        onConfirm={() => bulk.mutate({ lead_ids: selectedIds, action: "archive" })}
      />
      <LostReasonDialog
        stage={lostDialogStage}
        loading={bulk.isPending}
        onCancel={() => setLostDialogStage(null)}
        onConfirm={(reason, details) =>
          lostDialogStage &&
          bulk.mutate({
            lead_ids: selectedIds,
            action: "change_stage",
            stage_id: lostDialogStage.id,
            lost_reason: reason,
            lost_details: details,
          })
        }
      />
    </>
  );
}

function Th({ children }: { children: React.ReactNode }) {
  return (
    <th scope="col" className="whitespace-nowrap border-b border-border bg-canvas px-4 py-2.5 font-medium">
      {children}
    </th>
  );
}

function SortHeader({
  label,
  field,
  sort,
  order,
  onSort,
}: {
  label: string;
  field: SortField;
  sort: SortField;
  order: "asc" | "desc";
  onSort: (field: SortField) => void;
}) {
  const active = sort === field;
  return (
    <th
      scope="col"
      aria-sort={active ? (order === "asc" ? "ascending" : "descending") : "none"}
      className="whitespace-nowrap border-b border-border bg-canvas px-4 py-2.5 font-medium"
    >
      <button type="button" onClick={() => onSort(field)} className="inline-flex cursor-pointer items-center gap-1 uppercase hover:text-ink">
        {label}
        {active ? (
          order === "asc" ? (
            <ArrowUp className="size-3" aria-hidden="true" />
          ) : (
            <ArrowDown className="size-3" aria-hidden="true" />
          )
        ) : null}
      </button>
    </th>
  );
}

function FilterMenu({ label, count, children }: { label: string; count: number; children: React.ReactNode }) {
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="secondary" size="sm" className={cn(count > 0 && "border-primary text-primary")}>
          {label}
          {count > 0 ? <span className="rounded-full bg-primary-fill px-1.5 text-[11px] text-white">{count}</span> : null}
          <ChevronDown aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent>{children}</DropdownMenuContent>
    </DropdownMenu>
  );
}

function LeadCard({ lead }: { lead: LeadListItem }) {
  return (
    <li>
      <Link href={`/leads/${lead.id}`} className="flex flex-col gap-1.5 p-4 hover:bg-canvas">
        <span className="flex items-center justify-between gap-2">
          <span className="truncate text-body font-semibold">{lead.full_name}</span>
          <LeadScore score={lead.score} status={lead.qualification_status} />
        </span>
        <span className="truncate text-table text-ink-secondary">{lead.email ?? lead.phone ?? "—"}</span>
        <span className="flex flex-wrap items-center gap-2">
          <StageBadge stage={lead.stage} />
          {lead.priority ? <PriorityBadge priority={lead.priority} /> : null}
          <span className="text-label text-ink-muted">{lead.owner?.full_name ?? "Unassigned"}</span>
        </span>
        {lead.next_action ? <NextActionBadge action={lead.next_action} /> : null}
      </Link>
    </li>
  );
}

function LeadRow({
  lead,
  show,
  selected,
  onSelect,
  canArchive,
  onArchive,
}: {
  lead: LeadListItem;
  show: (key: ColumnKey) => boolean;
  selected: boolean;
  onSelect: (checked: boolean) => void;
  canArchive: boolean;
  onArchive: (archive: boolean) => void;
}) {
  const cell = "border-b border-border px-4 py-3 align-middle";
  return (
    <tr className={cn("hover:bg-canvas", selected && "bg-hover")}>
      <td className={cell}>
        <Checkbox aria-label={`Select ${lead.full_name}`} checked={selected} onCheckedChange={(checked) => onSelect(checked === true)} />
      </td>
      <td className={cell}>
        <Link href={`/leads/${lead.id}`} className="flex items-center gap-2.5 hover:underline">
          <Avatar name={lead.full_name} size="sm" />
          <span className="min-w-0">
            <span className="block truncate font-medium text-ink">{lead.full_name}</span>
            <span className="block truncate text-ink-muted">{lead.email ?? "—"}</span>
          </span>
        </Link>
      </td>
      {show("company") ? <td className={`${cell} text-ink-secondary`}>{lead.company_name ?? "—"}</td> : null}
      {show("phone") ? <td className={`${cell} whitespace-nowrap tabular text-ink-secondary`}>{lead.phone ?? "—"}</td> : null}
      {show("source") ? <td className={`${cell} text-ink-secondary`}>{SOURCE_LABELS[lead.source]}</td> : null}
      {show("stage") ? (
        <td className={cell}>
          <StageBadge stage={lead.stage} />
        </td>
      ) : null}
      {show("score") ? (
        <td className={cell}>
          <LeadScore score={lead.score} status={lead.qualification_status} />
        </td>
      ) : null}
      {show("priority") ? (
        <td className={cell}>
          <PriorityBadge priority={lead.priority} />
        </td>
      ) : null}
      {show("owner") ? (
        <td className={cell}>
          {lead.owner ? (
            <span className="flex items-center gap-2 whitespace-nowrap">
              <Avatar name={lead.owner.full_name} size="xs" />
              {lead.owner.full_name}
            </span>
          ) : (
            <span className="text-ink-muted">Unassigned</span>
          )}
        </td>
      ) : null}
      {show("activity") ? (
        <td className={`${cell} text-ink-secondary`}>
          <span className="block max-w-[220px] truncate">
            {lead.last_activity_summary ?? "—"} · {formatRelative(lead.last_activity_at).toLowerCase()}
          </span>
        </td>
      ) : null}
      {show("next") ? (
        <td className={`${cell} max-w-[220px]`}>
          <NextActionBadge action={lead.next_action} />
        </td>
      ) : null}
      {show("created") ? <td className={`${cell} whitespace-nowrap text-ink-secondary`}>{formatDate(lead.created_at)}</td> : null}
      <td className={`${cell} text-right`}>
        <DropdownMenu>
          <DropdownMenuTrigger
            aria-label={`Actions for ${lead.full_name}`}
            className="inline-flex size-8 cursor-pointer items-center justify-center rounded-badge text-ink-muted hover:bg-subtle"
          >
            <MoreHorizontal className="size-4" aria-hidden="true" />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem asChild>
              <Link href={`/leads/${lead.id}`}>Open lead</Link>
            </DropdownMenuItem>
            {canArchive ? (
              lead.archived_at ? (
                <DropdownMenuItem onSelect={() => onArchive(false)}>Restore</DropdownMenuItem>
              ) : (
                <DropdownMenuItem destructive onSelect={() => onArchive(true)}>
                  Archive
                </DropdownMenuItem>
              )
            ) : null}
          </DropdownMenuContent>
        </DropdownMenu>
      </td>
    </tr>
  );
}

/** Page numbers like the board: 1 2 3 … 129, with previous/next. */
export function pageList(page: number, pageCount: number): (number | "…")[] {
  if (pageCount <= 7) return Array.from({ length: pageCount }, (_, i) => i + 1);
  const pages = new Set([1, 2, page - 1, page, page + 1, pageCount]);
  const sorted = [...pages].filter((p) => p >= 1 && p <= pageCount).sort((a, b) => a - b);
  const result: (number | "…")[] = [];
  for (const [index, value] of sorted.entries()) {
    if (index > 0 && value - (sorted[index - 1] ?? value) > 1) result.push("…");
    result.push(value);
  }
  return result;
}

function Pagination({ page, pageCount, onPage }: { page: number; pageCount: number; onPage: (page: number) => void }) {
  return (
    <nav aria-label="Pagination" className="flex items-center gap-1">
      <Button variant="ghost" size="icon-sm" aria-label="Previous page" disabled={page <= 1} onClick={() => onPage(page - 1)}>
        <ChevronLeft aria-hidden="true" />
      </Button>
      {pageList(page, pageCount).map((item, index) =>
        item === "…" ? (
          <span key={`gap-${index}`} className="px-1 text-ink-muted">
            …
          </span>
        ) : (
          <button
            key={item}
            type="button"
            aria-current={item === page ? "page" : undefined}
            onClick={() => onPage(item)}
            className={cn(
              "h-8 min-w-8 cursor-pointer rounded-badge px-2 tabular",
              item === page ? "bg-primary-fill font-semibold text-white" : "hover:bg-subtle",
            )}
          >
            {item}
          </button>
        ),
      )}
      <Button variant="ghost" size="icon-sm" aria-label="Next page" disabled={page >= pageCount} onClick={() => onPage(page + 1)}>
        <ChevronRight aria-hidden="true" />
      </Button>
    </nav>
  );
}


