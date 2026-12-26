"use client";

import { Plus, Trash2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input, Label, NativeSelect, Textarea } from "@/components/ui/form-controls";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Checkbox, Switch } from "@/components/ui/toggles";
import { KIND_STYLES } from "@/lib/workflow-graph";
import { cn } from "@/lib/utils";
import type { ConditionExtra, FieldSpec, Issue, NodeType, StepRun, WorkflowNode } from "@/services/workflows";

import { NodeIcon } from "../node-icon";

export interface Choices {
  members: { value: string; label: string }[];
  groups: { value: string; label: string }[];
  stages: { value: string; label: string; group: string }[];
}

interface Props {
  node: WorkflowNode;
  type: NodeType | undefined;
  issues: Issue[];
  readOnly: boolean;
  choices: Choices;
  result?: StepRun;
  onChange: (node: WorkflowNode) => void;
  onDelete: () => void;
  onManageGroups: () => void;
}

type Rule = { field: string; operator: string; value: unknown };

/** Right-hand panel for the selected step: settings drawn from the server's field list. */
export function NodeSettings({ node, type, issues, readOnly, choices, result, onChange, onDelete, onManageGroups }: Props) {
  const config = node.config as Record<string, unknown>;
  const set = (key: string, value: unknown) => onChange({ ...node, config: { ...config, [key]: value } });
  const kind = type?.kind ?? "action";

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-start gap-3 border-b border-border px-5 py-4">
        <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-control", KIND_STYLES[kind].chip)}>
          <NodeIcon type={node.type} className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-label font-medium uppercase tracking-[0.04em] text-ink-muted">{KIND_STYLES[kind].label}</p>
          <p className="text-card-title font-semibold">{type?.label ?? node.type}</p>
          <p className="text-label text-ink-secondary">{type?.description}</p>
        </div>
        {!readOnly ? (
          <Button variant="ghost" size="icon-sm" aria-label="Delete this step" onClick={onDelete}>
            <Trash2 aria-hidden="true" />
          </Button>
        ) : null}
      </div>

      <Tabs defaultValue="settings" className="flex min-h-0 flex-1 flex-col">
        <TabsList className="px-5">
          <TabsTrigger value="settings">Settings</TabsTrigger>
          <TabsTrigger value="io">Input / output</TabsTrigger>
        </TabsList>
        <TabsContent value="settings" className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {issues.length ? (
            <ul className="mb-4 flex flex-col gap-1.5">
              {issues.map((issue) => (
                <li
                  key={issue.message}
                  className={cn(
                    "rounded-control px-3 py-2 text-table",
                    issue.severity === "error" ? "bg-danger-bg text-danger-ink" : "bg-warning-bg text-warning-ink",
                  )}
                >
                  {issue.message}
                </li>
              ))}
            </ul>
          ) : null}
          <fieldset disabled={readOnly} className="flex flex-col gap-4">
            <label className="block text-table font-medium">
              Step name
              <Input
                className="mt-1.5"
                maxLength={120}
                placeholder={type?.label}
                value={node.label ?? ""}
                onChange={(e) => onChange({ ...node, label: e.target.value || null })}
              />
            </label>
            {type?.fields.map((field) =>
              field.show_if && String(config[field.show_if.key] ?? "") !== field.show_if.value ? null : (
                <FieldInput
                  key={field.key}
                  field={field}
                  value={config[field.key]}
                  choices={choices}
                  extra={type.extra as ConditionExtra}
                  onChange={(value) => set(field.key, value)}
                  onManageGroups={onManageGroups}
                />
              ),
            )}
            {type?.fields.length === 0 ? <p className="text-table text-ink-muted">This step has no settings.</p> : null}
          </fieldset>
        </TabsContent>
        <TabsContent value="io" className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {result ? (
            <div className="flex flex-col gap-3 text-table">
              <p className="text-ink-secondary">From the last test run ({result.status}).</p>
              <JsonBlock title="Input" value={result.input} />
              <JsonBlock title="Output" value={result.output} />
            </div>
          ) : (
            <p className="text-table text-ink-muted">Run a test (top right) to see what this step receives and produces.</p>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}

export function JsonBlock({ title, value }: { title: string; value: unknown }) {
  return (
    <div>
      <p className="mb-1 text-label font-medium uppercase tracking-[0.04em] text-ink-muted">{title}</p>
      <pre className="max-h-72 overflow-auto rounded-control bg-canvas p-3 font-mono text-[12px] leading-5 text-ink">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  );
}

function FieldInput({
  field,
  value,
  choices,
  extra,
  onChange,
  onManageGroups,
}: {
  field: FieldSpec;
  value: unknown;
  choices: Choices;
  extra: ConditionExtra;
  onChange: (value: unknown) => void;
  onManageGroups: () => void;
}) {
  const id = `field-${field.key}`;
  const label = (
    <Label htmlFor={id} required={field.required}>
      {field.label}
    </Label>
  );
  const help = field.help ? <p className="mt-1 text-label text-ink-muted">{field.help}</p> : null;

  if (field.type === "boolean") {
    return (
      <label className="flex items-center justify-between gap-3 text-table font-medium">
        {field.label}
        <Switch checked={Boolean(value)} onCheckedChange={onChange} />
      </label>
    );
  }
  if (field.type === "rules") {
    return (
      <div>
        {label}
        <RulesEditor rules={(value as Rule[] | undefined) ?? []} extra={extra} stages={choices.stages} onChange={onChange} />
      </div>
    );
  }
  let control: React.ReactNode;
  switch (field.type) {
    case "textarea":
      control = (
        <Textarea id={id} rows={3} maxLength={2000} value={String(value ?? "")} onChange={(e) => onChange(e.target.value || null)} />
      );
      break;
    case "number":
      control = (
        <Input
          id={id}
          type="number"
          className="tabular"
          min={field.min ?? undefined}
          max={field.max ?? undefined}
          value={value === undefined || value === null ? "" : String(value)}
          onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}
        />
      );
      break;
    case "time":
      control = <Input id={id} type="time" step={900} value={String(value ?? "09:00")} onChange={(e) => onChange(e.target.value)} />;
      break;
    case "select":
      control = (
        <NativeSelect id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}>
          {field.options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </NativeSelect>
      );
      break;
    case "member":
    case "group":
    case "stage": {
      const options = field.type === "member" ? choices.members : field.type === "group" ? choices.groups : choices.stages;
      control = (
        <div className="flex items-center gap-2">
          <NativeSelect id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value || null)}>
            <option value="">{field.required ? "Choose…" : "Any"}</option>
            {options.map((o) => (
              <option key={o.value} value={o.value}>
                {"group" in o && o.group ? `${o.group} · ${o.label}` : o.label}
              </option>
            ))}
          </NativeSelect>
          {field.type === "group" ? (
            <Button variant="secondary" size="sm" type="button" onClick={onManageGroups}>
              Groups
            </Button>
          ) : null}
        </div>
      );
      break;
    }
    default:
      control = <Input id={id} maxLength={160} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />;
  }
  return (
    <div>
      {label}
      {control}
      {help}
    </div>
  );
}

function RulesEditor({
  rules,
  extra,
  stages,
  onChange,
}: {
  rules: Rule[];
  extra: ConditionExtra;
  stages: Choices["stages"];
  onChange: (rules: Rule[]) => void;
}) {
  const fields = Object.entries(extra.fields ?? {});
  const update = (index: number, patch: Partial<Rule>) =>
    onChange(rules.map((r, i) => (i === index ? { ...r, ...patch } : r)));

  return (
    <div className="mt-1.5 flex flex-col gap-2">
      {rules.map((rule, index) => {
        const field = extra.fields?.[rule.field];
        const kind = field?.kind ?? "text";
        const operators = extra.operators?.[kind] ?? [];
        const options: [string, string][] =
          rule.field === "stage" ? stages.map((s) => [s.value, `${s.group} · ${s.label}`]) : field?.options ?? [];
        const multi = rule.operator === "in" || rule.operator === "not_in";
        return (
          <div key={index} className="rounded-control border border-border p-2.5">
            <div className="flex items-center gap-2">
              <NativeSelect
                aria-label="Field"
                value={rule.field}
                onChange={(e) => {
                  const next = extra.fields?.[e.target.value];
                  const op = extra.operators?.[next?.kind ?? "text"]?.[0] ?? "eq";
                  update(index, { field: e.target.value, operator: op, value: next?.kind === "boolean" ? null : "" });
                }}
              >
                {fields.map(([key, f]) => (
                  <option key={key} value={key}>
                    {f.label}
                  </option>
                ))}
              </NativeSelect>
              <Button
                variant="ghost"
                size="icon-sm"
                type="button"
                aria-label="Remove rule"
                onClick={() => onChange(rules.filter((_, i) => i !== index))}
              >
                <X aria-hidden="true" />
              </Button>
            </div>
            <div className="mt-2 flex items-center gap-2">
              <NativeSelect
                aria-label="Operator"
                className="w-36"
                value={rule.operator}
                onChange={(e) => {
                  const op = e.target.value;
                  const nowMulti = op === "in" || op === "not_in";
                  update(index, { operator: op, value: nowMulti ? (Array.isArray(rule.value) ? rule.value : []) : Array.isArray(rule.value) ? "" : rule.value });
                }}
              >
                {operators.map((op) => (
                  <option key={op} value={op}>
                    {extra.operator_labels?.[op] ?? op}
                  </option>
                ))}
              </NativeSelect>
              {kind === "boolean" ? null : multi ? null : options.length ? (
                <NativeSelect aria-label="Value" value={String(rule.value ?? "")} onChange={(e) => update(index, { value: e.target.value })}>
                  <option value="">Choose…</option>
                  {options.map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </NativeSelect>
              ) : (
                <Input
                  aria-label="Value"
                  type={kind === "number" ? "number" : "text"}
                  value={String(rule.value ?? "")}
                  onChange={(e) => update(index, { value: kind === "number" && e.target.value !== "" ? Number(e.target.value) : e.target.value })}
                />
              )}
            </div>
            {multi ? (
              <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1.5">
                {options.map(([v, l]) => {
                  const list = Array.isArray(rule.value) ? (rule.value as string[]) : [];
                  return (
                    <label key={v} className="flex cursor-pointer items-center gap-1.5 text-table">
                      <Checkbox
                        checked={list.includes(v)}
                        onCheckedChange={(checked) =>
                          update(index, { value: checked === true ? [...list, v] : list.filter((x) => x !== v) })
                        }
                      />
                      {l}
                    </label>
                  );
                })}
              </div>
            ) : null}
          </div>
        );
      })}
      {rules.length < 5 ? (
        <Button
          variant="secondary"
          size="sm"
          type="button"
          className="self-start"
          onClick={() => onChange([...rules, { field: "score", operator: "gte", value: 60 }])}
        >
          <Plus aria-hidden="true" /> Add rule
        </Button>
      ) : null}
      <p className="text-label text-ink-muted">
        If the lead has no value for a field (e.g. no budget yet), the run follows the <b>Missing</b> branch, or <b>No</b> if
        nothing is connected there.
      </p>
    </div>
  );
}
