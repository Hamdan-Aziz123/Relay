"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Download, FileUp, ShieldAlert, Upload, XCircle } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge, type BadgeTone } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Label, NativeSelect } from "@/components/ui/form-controls";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { Switch } from "@/components/ui/toggles";
import { useCurrentUser } from "@/hooks/use-current-user";
import { useDirectory, usePipelines } from "@/hooks/use-workspace-data";
import { formatRelative } from "@/lib/dates";
import {
  cancelImport,
  csvProblem,
  errorsCsvUrl,
  getImport,
  listImports,
  OUTCOME_LABELS,
  previewImport,
  startImport,
  TEMPLATE_CSV,
  uploadImport,
  type ImportField,
  type ImportOptions,
  type ImportPreview,
  type ImportStatus,
  type LeadImport,
  type RowOutcome,
} from "@/services/imports";

const STEPS = ["Upload", "Match columns", "Check", "Import"] as const;
const OUTCOME_TONES: Record<RowOutcome, BadgeTone> = {
  create: "green",
  attach: "blue",
  merge_in_file: "cyan",
  skip: "amber",
};
const STATUS_TONES: Record<ImportStatus, BadgeTone> = {
  uploaded: "slate",
  ready: "slate",
  importing: "blue",
  completed: "green",
  failed: "red",
  cancelled: "slate",
};
const STATUS_LABELS: Record<ImportStatus, string> = {
  uploaded: "Not started",
  ready: "Not started",
  importing: "Importing",
  completed: "Finished",
  failed: "Failed",
  cancelled: "Stopped",
};
const NO_OPTIONS: ImportOptions = {
  owner_membership_id: null,
  stage_id: null,
  qualify_with_ai: false,
  run_automations: false,
};

/** Leads → Import (Phase 10): upload a CSV, match columns, check, import, report. */
export function ImportPage() {
  const { can, scope, isLoading } = useCurrentUser();
  const params = useSearchParams();
  const router = useRouter();
  const queryClient = useQueryClient();
  const openId = params.get("id");

  const [current, setCurrent] = useState<LeadImport | null>(null);
  const [mapping, setMapping] = useState<Record<string, ImportField>>({});
  const [options, setOptions] = useState<ImportOptions>(NO_OPTIONS);
  const [preview, setPreview] = useState<ImportPreview | null>(null);

  const history = useQuery({ queryKey: ["lead-imports"], queryFn: listImports, enabled: can("leads.import") });
  const fields = history.data?.fields ?? [];

  // Follow the import that is running (and open one from a notification link).
  const watched = useQuery({
    queryKey: ["lead-imports", current?.id ?? openId],
    queryFn: () => getImport((current?.id ?? openId) as string),
    enabled: Boolean(current?.id ?? openId),
    refetchInterval: (query) => (query.state.data?.status === "importing" ? 1500 : false),
  });
  useEffect(() => {
    const data = watched.data;
    if (!data) return;
    setCurrent(data);
    if (data.status === "uploaded" || data.status === "ready") {
      setMapping((m) => (Object.keys(m).length ? m : data.mapping));
      setOptions((o) => (o === NO_OPTIONS ? { ...NO_OPTIONS, ...data.options } : o));
    }
    if (data.status !== "importing") void queryClient.invalidateQueries({ queryKey: ["lead-imports"], exact: true });
  }, [watched.data, queryClient]);

  const reset = () => {
    setCurrent(null);
    setMapping({});
    setOptions(NO_OPTIONS);
    setPreview(null);
    if (openId) router.replace("/leads/import");
  };

  const step = !current
    ? 0
    : current.status === "uploaded" || (current.status === "ready" && !preview)
      ? 1
      : current.status === "ready"
        ? 2
        : 3;

  if (isLoading) return <Skeleton className="h-64 w-full" />;
  if (!can("leads.import")) {
    return (
      <EmptyState
        icon={ShieldAlert}
        title="You can't import leads"
        description="Owners, Admins and Sales Managers can import. Ask one of them to import the file for you."
      />
    );
  }

  return (
    <>
      <PageHeader
        title="Import leads"
        description="Bring leads in from a CSV file (Excel → Save As → CSV). People who are already leads are not duplicated."
        actions={
          <Button variant="secondary" asChild>
            <Link href="/leads">Back to leads</Link>
          </Button>
        }
      />
      <ol className="mb-6 flex flex-wrap gap-2" aria-label="Import steps">
        {STEPS.map((label, index) => (
          <li
            key={label}
            aria-current={index === step ? "step" : undefined}
            className={
              index === step
                ? "rounded-full bg-primary-fill px-3 py-1 text-label font-semibold text-white"
                : index < step
                  ? "rounded-full bg-success-bg px-3 py-1 text-label font-medium text-success-ink"
                  : "rounded-full bg-subtle px-3 py-1 text-label text-ink-muted"
            }
          >
            {index + 1}. {label}
          </li>
        ))}
      </ol>

      {step === 0 ? (
        <UploadStep
          onUploaded={(item) => {
            setCurrent(item);
            setMapping(item.mapping);
            setOptions(NO_OPTIONS);
          }}
        />
      ) : null}
      {step === 1 && current ? (
        <MappingStep
          item={current}
          fields={fields}
          mapping={mapping}
          setMapping={setMapping}
          options={options}
          setOptions={setOptions}
          canAssignOthers={scope("leads.assign") === "all"}
          onPreview={setPreview}
          onCancel={reset}
        />
      ) : null}
      {step === 2 && current && preview ? (
        <PreviewStep
          preview={preview}
          onBack={() => setPreview(null)}
          onStarted={(item) => {
            setCurrent(item);
            queryClient.setQueryData(["lead-imports", item.id], item); // starts the progress polling
            void queryClient.invalidateQueries({ queryKey: ["leads"] });
          }}
        />
      ) : null}
      {step === 3 && current ? <ResultStep item={current} onAnother={reset} /> : null}

      <History items={history.data?.items ?? []} loading={history.isLoading} />
    </>
  );
}

/* ---------------------------------------------------------------- 1. upload */

function UploadStep({ onUploaded }: { onUploaded: (item: LeadImport) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const upload = useMutation({ mutationFn: uploadImport, onSuccess: onUploaded });

  const pick = (file: File | undefined) => {
    if (!file) return;
    const issue = csvProblem(file);
    setProblem(issue);
    if (!issue) upload.mutate(file);
  };
  const templateHref = useMemo(
    () => `data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE_CSV)}`,
    [],
  );

  return (
    <Card>
      <FormAlert error={problem ? new Error(problem) : upload.error} className="mb-4" />
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          pick(e.dataTransfer.files[0]);
        }}
        className={`flex flex-col items-center justify-center rounded-card border-2 border-dashed px-6 py-12 text-center ${
          dragging ? "border-primary bg-hover" : "border-border-strong"
        }`}
      >
        <span className="mb-3 flex size-12 items-center justify-center rounded-full bg-hover text-primary">
          <FileUp className="size-6" aria-hidden="true" />
        </span>
        <p className="text-body font-semibold">Drop a CSV file here</p>
        <p className="mt-1 text-table text-ink-secondary">Up to 2 MB and 5,000 rows. The first row must hold the column names.</p>
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          aria-label="CSV file"
          onChange={(e) => {
            pick(e.target.files?.[0]);
            e.target.value = "";
          }}
        />
        <Button className="mt-4" loading={upload.isPending} onClick={() => input.current?.click()}>
          <Upload aria-hidden="true" /> Choose file
        </Button>
        <a href={templateHref} download="relay-leads-template.csv" className="mt-3 text-table text-primary hover:underline">
          Download an example file
        </a>
      </div>
    </Card>
  );
}

/* ---------------------------------------------------------------- 2. match columns */

function MappingStep({
  item,
  fields,
  mapping,
  setMapping,
  options,
  setOptions,
  canAssignOthers,
  onPreview,
  onCancel,
}: {
  item: LeadImport;
  fields: { key: ImportField; label: string }[];
  mapping: Record<string, ImportField>;
  setMapping: (m: Record<string, ImportField>) => void;
  options: ImportOptions;
  setOptions: (o: ImportOptions) => void;
  canAssignOthers: boolean;
  onPreview: (p: ImportPreview) => void;
  onCancel: () => void;
}) {
  const { me } = useCurrentUser();
  const directory = useDirectory();
  const pipelines = usePipelines();
  const check = useMutation({ mutationFn: () => previewImport(item.id, mapping, options), onSuccess: onPreview });
  const discard = useMutation({ mutationFn: () => cancelImport(item.id), onSuccess: onCancel });
  const openStages = (pipelines.data ?? []).flatMap((p) =>
    p.stages.filter((s) => s.kind === "open").map((s) => ({ id: s.id, label: `${p.name} · ${s.name}` })),
  );
  const owners = canAssignOthers
    ? (directory.data ?? []).map((m) => ({ id: m.membership_id, name: m.full_name }))
    : me?.membership_id
      ? [{ id: me.membership_id, name: "Me" }]
      : [];

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
      <Card>
        <CardHeader
          title={`Match the columns of ${item.filename}`}
          description={`${item.total_rows} rows. Relay guessed the matches; change any that are wrong.`}
        />
        <FormAlert error={check.error} className="mb-4" />
        <div className="overflow-x-auto">
          <table className="w-full text-table">
            <thead>
              <tr className="border-b border-border text-left text-label uppercase tracking-[0.04em] text-ink-muted">
                <th className="py-2 pr-4 font-medium">Column in your file</th>
                <th className="py-2 pr-4 font-medium">Example values</th>
                <th className="py-2 font-medium">Import as</th>
              </tr>
            </thead>
            <tbody>
              {item.headers.map((header, index) => (
                <tr key={header} className="border-b border-border last:border-0">
                  <td className="py-2 pr-4 font-medium">{header}</td>
                  <td className="max-w-[260px] truncate py-2 pr-4 text-ink-secondary">
                    {item.sample
                      .map((row) => row[index])
                      .filter(Boolean)
                      .slice(0, 3)
                      .join(" · ") || "—"}
                  </td>
                  <td className="w-56 py-2">
                    <NativeSelect
                      aria-label={`Import ${header} as`}
                      value={mapping[header] ?? "ignore"}
                      onChange={(e) => setMapping({ ...mapping, [header]: e.target.value as ImportField })}
                    >
                      {fields.map((f) => (
                        <option key={f.key} value={f.key}>
                          {f.label}
                        </option>
                      ))}
                    </NativeSelect>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <CardHeader title="Options" description="For the new leads in this file." />
        <div className="space-y-4">
          <div>
            <Label htmlFor="import-owner">Assign new leads to</Label>
            <NativeSelect
              id="import-owner"
              value={options.owner_membership_id ?? ""}
              onChange={(e) => setOptions({ ...options, owner_membership_id: e.target.value || null })}
            >
              <option value="">Nobody (unassigned)</option>
              {owners.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.name}
                </option>
              ))}
            </NativeSelect>
          </div>
          <div>
            <Label htmlFor="import-stage">Stage</Label>
            <NativeSelect
              id="import-stage"
              value={options.stage_id ?? ""}
              onChange={(e) => setOptions({ ...options, stage_id: e.target.value || null })}
            >
              <option value="">First stage of the main pipeline</option>
              {openStages.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.label}
                </option>
              ))}
            </NativeSelect>
          </div>
          <ToggleRow
            id="import-ai"
            label="Qualify with AI"
            help="Off by default. The local AI takes about 15 seconds per lead."
            checked={options.qualify_with_ai}
            onChange={(v) => setOptions({ ...options, qualify_with_ai: v })}
          />
          <ToggleRow
            id="import-automations"
            label="Run automations"
            help='Off by default, so old contacts don’t get "new lead" emails.'
            checked={options.run_automations}
            onChange={(v) => setOptions({ ...options, run_automations: v })}
          />
          <div className="flex flex-wrap gap-2 pt-2">
            <Button loading={check.isPending} onClick={() => check.mutate()}>
              Check rows
            </Button>
            <Button variant="ghost" loading={discard.isPending} onClick={() => discard.mutate()}>
              Discard file
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
}

function ToggleRow({
  id,
  label,
  help,
  checked,
  onChange,
}: {
  id: string;
  label: string;
  help: string;
  checked: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <div className="flex items-start justify-between gap-3">
      <div>
        <label htmlFor={id} className="text-table font-medium text-ink-label">
          {label}
        </label>
        <p className="text-label text-ink-muted">{help}</p>
      </div>
      <Switch id={id} checked={checked} onCheckedChange={onChange} />
    </div>
  );
}

/* ---------------------------------------------------------------- 3. check */

function PreviewStep({
  preview,
  onBack,
  onStarted,
}: {
  preview: ImportPreview;
  onBack: () => void;
  onStarted: (item: LeadImport) => void;
}) {
  const start = useMutation({
    mutationFn: () => startImport(preview.lead_import.id),
    onSuccess: (item) => {
      toast.success("Import started");
      onStarted(item);
    },
  });
  const importable = preview.create + preview.attach + preview.merge_in_file;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        <Stat label="New leads" value={preview.create} tone="text-success-ink" />
        <Stat label="Added to existing leads" value={preview.attach} tone="text-info-ink" />
        <Stat label="Repeated in the file" value={preview.merge_in_file} tone="text-ink" />
        <Stat label="Will be skipped" value={preview.skip} tone="text-warning-ink" />
      </div>
      <Card>
        <CardHeader
          title="Check before importing"
          description={`The first ${preview.rows.length} of ${preview.total_rows} rows. Nothing has been saved yet.`}
          action={
            <div className="flex gap-2">
              <Button variant="secondary" onClick={onBack}>
                Change columns
              </Button>
              <Button loading={start.isPending} disabled={importable === 0} onClick={() => start.mutate()}>
                Import {importable} {importable === 1 ? "row" : "rows"}
              </Button>
            </div>
          }
        />
        <FormAlert error={start.error} className="mb-4" />
        <RowsTable rows={preview.rows} />
      </Card>
      {preview.errors.length ? (
        <Card>
          <CardHeader title="Rows that will be skipped" description="Fix them in the file and import it again if you need them." />
          <ErrorList errors={preview.errors} />
        </Card>
      ) : null}
    </div>
  );
}

function RowsTable({ rows }: { rows: ImportPreview["rows"] }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-table">
        <thead>
          <tr className="border-b border-border text-left text-label uppercase tracking-[0.04em] text-ink-muted">
            <th className="py-2 pr-4 font-medium">Row</th>
            <th className="py-2 pr-4 font-medium">Name</th>
            <th className="py-2 pr-4 font-medium">Email / phone</th>
            <th className="py-2 pr-4 font-medium">What happens</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.row} className="border-b border-border last:border-0">
              <td className="py-2 pr-4 text-ink-muted">{r.row}</td>
              <td className="py-2 pr-4 font-medium">{r.name ?? "—"}</td>
              <td className="py-2 pr-4 text-ink-secondary">{r.email ?? r.phone ?? "—"}</td>
              <td className="py-2 pr-4">
                <Badge tone={OUTCOME_TONES[r.outcome]}>{OUTCOME_LABELS[r.outcome]}</Badge>
                <span className="ml-2 text-label text-ink-muted">{r.detail}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ErrorList({ errors }: { errors: { row: number; message: string }[] }) {
  return (
    <ul className="max-h-64 space-y-1 overflow-y-auto text-table">
      {errors.map((e) => (
        <li key={`${e.row}-${e.message}`} className="flex gap-3">
          <span className="w-16 shrink-0 text-ink-muted">{e.row ? `Row ${e.row}` : "File"}</span>
          <span>{e.message}</span>
        </li>
      ))}
    </ul>
  );
}

function Stat({ label, value, tone }: { label: string; value: number; tone: string }) {
  return (
    <Card className="p-4">
      <p className="text-label uppercase tracking-[0.04em] text-ink-muted">{label}</p>
      <p className={`mt-1 text-[26px] font-semibold ${tone}`}>{value}</p>
    </Card>
  );
}

/* ---------------------------------------------------------------- 4. import + report */

function ResultStep({ item, onAnother }: { item: LeadImport; onAnother: () => void }) {
  const stop = useMutation({ mutationFn: () => cancelImport(item.id) });
  const running = item.status === "importing";
  const percent = item.total_rows ? Math.round((item.processed_rows / item.total_rows) * 100) : 0;
  return (
    <Card>
      <CardHeader
        title={
          running
            ? `Importing ${item.filename}…`
            : item.status === "completed"
              ? "Import finished"
              : item.status === "cancelled"
                ? "Import stopped"
                : "Import failed"
        }
        description={
          running
            ? "You can leave this page; you'll get a notification when it's done."
            : `${item.processed_rows} of ${item.total_rows} rows processed.`
        }
        action={
          running ? (
            <Button variant="secondary" loading={stop.isPending} onClick={() => stop.mutate()}>
              Stop
            </Button>
          ) : (
            <Button variant="secondary" onClick={onAnother}>
              Import another file
            </Button>
          )
        }
      />
      <div
        className="mb-4 h-2 w-full overflow-hidden rounded-full bg-subtle"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Import progress"
      >
        <div className="h-full rounded-full bg-primary transition-all" style={{ width: `${percent}%` }} />
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="New leads" value={item.created_count} tone="text-success-ink" />
        <Stat label="Added to existing leads" value={item.attached_count} tone="text-info-ink" />
        <Stat label="Skipped" value={item.skipped_count} tone="text-warning-ink" />
      </div>
      {!running ? (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          {item.status === "completed" ? (
            <CheckCircle2 className="size-5 text-success" aria-hidden="true" />
          ) : (
            <XCircle className="size-5 text-danger" aria-hidden="true" />
          )}
          <Button asChild>
            <Link href="/leads?source=import">View imported leads</Link>
          </Button>
          {item.errors.length ? (
            <Button variant="secondary" asChild>
              <a href={errorsCsvUrl(item.id)}>
                <Download aria-hidden="true" /> Download skipped rows
              </a>
            </Button>
          ) : null}
        </div>
      ) : null}
      {!running && item.errors.length ? (
        <div className="mt-4">
          <ErrorList errors={item.errors} />
        </div>
      ) : null}
    </Card>
  );
}

function History({ items, loading }: { items: LeadImport[]; loading: boolean }) {
  if (loading) return <Skeleton className="mt-6 h-24 w-full" />;
  if (!items.length) return null;
  return (
    <Card className="mt-6">
      <CardHeader title="Recent imports" />
      <ul className="divide-y divide-border">
        {items.map((i) => (
          <li key={i.id} className="flex flex-wrap items-center gap-3 py-2 text-table">
            <Link href={`/leads/import?id=${i.id}`} className="font-medium hover:underline">
              {i.filename}
            </Link>
            <Badge tone={STATUS_TONES[i.status]}>{STATUS_LABELS[i.status]}</Badge>
            <span className="text-ink-secondary">
              {i.created_count} new · {i.attached_count} added · {i.skipped_count} skipped
            </span>
            <span className="ml-auto text-ink-muted">
              {i.created_by ?? "Someone"} · {formatRelative(i.created_at)}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}
