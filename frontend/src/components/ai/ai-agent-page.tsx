"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CircleCheck, CircleX, Loader2, Play, ShieldAlert, Sparkles, WifiOff } from "lucide-react";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/layout/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { FormAlert } from "@/components/shared/form-alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/overlays";
import { Card, CardHeader, Skeleton } from "@/components/ui/surfaces";
import { Checkbox, Switch } from "@/components/ui/toggles";
import { useCurrentUser } from "@/hooks/use-current-user";
import { formatRelative } from "@/lib/dates";
import { cn } from "@/lib/utils";
import {
  DEFAULT_WEIGHTS,
  FACTOR_KEYS,
  FACTOR_LABELS,
  formatBudget,
  formatTimeline,
  getAIAgentConfig,
  getAIStatus,
  getAITasks,
  previewQualification,
  REQUIRED_FIELD_LABELS,
  testAIConnection,
  updateAIAgentConfig,
  weightsTotal,
  type AIAgentConfig,
  type AITask,
  type PreviewResult,
  type RequiredField,
} from "@/services/ai";

type Draft = AIAgentConfig;
const SAMPLE =
  "I want to buy a 2-bedroom apartment in Lahore. My budget is 2 crore. I want to move within 3 months.";

/** AI Agent board: General, Lead Qualification, Lead Scoring, Model Settings, AI Activity. */
export function AIAgentPage() {
  const { can } = useCurrentUser();
  const allowed = can("ai_agent.configure");
  const queryClient = useQueryClient();
  const config = useQuery({ queryKey: ["ai-agent", "config"], queryFn: getAIAgentConfig, enabled: allowed });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [tab, setTab] = useState("general");

  useEffect(() => {
    if (config.data && (!draft || draft.version !== config.data.version)) setDraft(config.data);
    // Only reset the form when a new version arrives from the server.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config.data]);

  const dirty = useMemo(
    () => Boolean(draft && config.data && JSON.stringify(draft) !== JSON.stringify(config.data)),
    [draft, config.data],
  );
  const total = draft ? weightsTotal(draft.scoring_weights) : 100;

  const save = useMutation({
    mutationFn: (d: Draft) =>
      updateAIAgentConfig({
        version: d.version,
        agent_name: d.agent_name,
        business_name: d.business_name,
        business_description: d.business_description,
        industry: d.industry,
        default_language: d.default_language,
        business_services: d.business_services,
        qualification_instructions: d.qualification_instructions,
        required_fields: d.required_fields,
        scoring_weights: d.scoring_weights,
        priority_rules: d.priority_rules,
        confidence_threshold: d.confidence_threshold,
        provider: d.provider,
        model: d.model,
        temperature: d.temperature,
        timeout_s: d.timeout_s,
        auto_qualify_new_leads: d.auto_qualify_new_leads,
        tone: d.tone,
        email_instructions: d.email_instructions,
        email_signature: d.email_signature,
        response_length: d.response_length,
        require_email_approval: d.require_email_approval,
        agents_can_self_approve: d.agents_can_self_approve,
        analyze_sentiment: d.analyze_sentiment,
        auto_summary_after: d.auto_summary_after,
      }),
    onSuccess: (next) => {
      queryClient.setQueryData(["ai-agent", "config"], next);
      setDraft(next);
      void queryClient.invalidateQueries({ queryKey: ["ai-agent", "status"] });
      toast.success("AI Agent settings saved. They apply to new AI tasks.");
    },
    onError: (error) => toast.error(error.message),
  });

  if (!allowed) {
    return (
      <>
        <PageHeader title="AI Agent" description="Configure how Relay understands, qualifies, and communicates with your customers." />
        <EmptyState
          icon={ShieldAlert}
          title="Only Owners and Admins configure the AI Agent"
          description="AI results still appear on each lead. Ask an Admin if a rule needs to change."
        />
      </>
    );
  }
  if (config.isError) return <FormAlert error={config.error} />;
  if (config.isPending || !draft) return <Skeleton className="h-96" />;

  const set = <K extends keyof Draft>(key: K, value: Draft[K]) => setDraft({ ...draft, [key]: value });

  return (
    <>
      <PageHeader
        title="AI Agent"
        description="Configure how Relay understands, qualifies, and communicates with your customers."
        actions={
          <>
            <Badge tone="ai" dot={false} icon={<Sparkles className="size-3" aria-hidden="true" />}>
              {draft.provider === "ollama" ? `Ollama · ${draft.model}` : "Keyword rules (no AI)"}
            </Badge>
            <Button
              disabled={!dirty || total !== 100}
              loading={save.isPending}
              title={total !== 100 ? "Scoring weights must total 100%" : undefined}
              onClick={() => save.mutate(draft)}
            >
              Save Changes
            </Button>
          </>
        }
      />
      {dirty ? (
        <div role="status" className="mb-4 flex items-center gap-3 rounded-control border border-warning-border bg-warning-bg px-3 py-2 text-table text-warning-ink">
          You have unsaved changes.
          <button type="button" className="ml-auto cursor-pointer font-medium underline" onClick={() => setDraft(config.data ?? null)}>
            Discard
          </button>
        </div>
      ) : null}
      <p className="mb-3 text-table text-ink-muted">Changes apply to new AI tasks. Running tasks keep the old settings.</p>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="mb-5">
          <TabsTrigger value="general">General</TabsTrigger>
          <TabsTrigger value="qualification">Lead Qualification</TabsTrigger>
          <TabsTrigger value="scoring">Lead Scoring</TabsTrigger>
          <TabsTrigger value="style">Communication Style</TabsTrigger>
          <TabsTrigger value="model">Model Settings</TabsTrigger>
          <TabsTrigger value="approval">Approval Settings</TabsTrigger>
          <TabsTrigger value="activity">AI Activity</TabsTrigger>
        </TabsList>

        <TabsContent value="general">
          <Card className="max-w-3xl">
            <CardHeader title="General" description="Who Relay is speaking for. Used in every AI prompt." />
            <div className="grid gap-4 sm:grid-cols-2">
              <LabeledInput label="AI agent name" value={draft.agent_name} max={60} onChange={(v) => set("agent_name", v)} />
              <LabeledInput label="Business name" value={draft.business_name} max={120} onChange={(v) => set("business_name", v)} />
            </div>
            <label className="mt-4 block text-table font-medium">
              Business description
              <Textarea
                className="mt-1.5"
                rows={3}
                maxLength={1000}
                value={draft.business_description}
                onChange={(e) => set("business_description", e.target.value)}
              />
            </label>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <LabeledInput label="Industry" value={draft.industry} max={60} onChange={(v) => set("industry", v)} />
              <label className="block text-table font-medium">
                Default language
                <NativeSelect className="mt-1.5" value={draft.default_language} onChange={(e) => set("default_language", e.target.value)}>
                  <option value="en">English (replies may mirror Urdu)</option>
                  <option value="ur">Urdu</option>
                </NativeSelect>
              </label>
            </div>
            <label className="mt-4 block text-table font-medium">
              Business services <span className="font-normal text-ink-muted">(comma separated)</span>
              <Input
                className="mt-1.5"
                value={draft.business_services.join(", ")}
                onChange={(e) =>
                  set(
                    "business_services",
                    e.target.value.split(",").map((s) => s.trimStart()).filter((s, i, all) => s || i === all.length - 1),
                  )
                }
                onBlur={() => set("business_services", draft.business_services.map((s) => s.trim()).filter(Boolean))}
              />
            </label>
          </Card>
        </TabsContent>

        <TabsContent value="qualification">
          <QualificationTab draft={draft} set={set} />
        </TabsContent>

        <TabsContent value="scoring">
          <ScoringTab draft={draft} set={set} total={total} />
        </TabsContent>

        <TabsContent value="style">
          <StyleTab draft={draft} set={set} />
        </TabsContent>

        <TabsContent value="model">
          <ModelTab draft={draft} set={set} />
        </TabsContent>

        <TabsContent value="approval">
          <ApprovalTab draft={draft} set={set} />
        </TabsContent>

        <TabsContent value="activity">
          <ActivityTab />
        </TabsContent>
      </Tabs>
    </>
  );
}

type Setter = <K extends keyof Draft>(key: K, value: Draft[K]) => void;

function LabeledInput({ label, value, max, onChange }: { label: string; value: string; max: number; onChange: (v: string) => void }) {
  return (
    <label className="block text-table font-medium">
      {label}
      <Input className="mt-1.5" value={value} maxLength={max} onChange={(e) => onChange(e.target.value)} />
    </label>
  );
}

function QualificationTab({ draft, set }: { draft: Draft; set: Setter }) {
  const [sample, setSample] = useState(SAMPLE);
  const preview = useMutation({
    mutationFn: () =>
      previewQualification({
        sample,
        qualification_instructions: draft.qualification_instructions,
        required_fields: draft.required_fields,
        scoring_weights: weightsTotal(draft.scoring_weights) === 100 ? draft.scoring_weights : undefined,
        confidence_threshold: draft.confidence_threshold,
      }),
    onError: (error) => toast.error(error.message),
  });
  const toggleField = (field: RequiredField, on: boolean) =>
    set("required_fields", on ? [...draft.required_fields, field] : draft.required_fields.filter((f) => f !== field));

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_420px]">
      <Card>
        <CardHeader title="Lead Qualification" description="What the AI should look for in each inquiry. Your rules decide the outcome." />
        <label className="block text-table font-medium">
          Qualification instructions
          <Textarea
            className="mt-1.5"
            rows={4}
            maxLength={1500}
            value={draft.qualification_instructions}
            onChange={(e) => set("qualification_instructions", e.target.value)}
          />
          <span className="mt-1 block text-label font-normal text-ink-muted">
            Plain language. Instructions cannot run code, change scores or change permissions.
          </span>
        </label>
        <fieldset className="mt-5">
          <legend className="text-table font-medium">Required fields</legend>
          <p className="text-label text-ink-muted">If the AI can’t find one of these, the lead goes to manual review.</p>
          <div className="mt-2 grid gap-2 sm:grid-cols-3">
            {(Object.keys(REQUIRED_FIELD_LABELS) as RequiredField[]).map((field) => (
              <label key={field} className="flex cursor-pointer items-center gap-2 text-table">
                <Checkbox checked={draft.required_fields.includes(field)} onCheckedChange={(v) => toggleField(field, v === true)} />
                {REQUIRED_FIELD_LABELS[field]}
              </label>
            ))}
          </div>
        </fieldset>
        <label className="mt-5 block text-table font-medium">
          Confidence threshold · <span className="tabular">{draft.confidence_threshold.toFixed(2)}</span>
          <input
            type="range"
            min={0.3}
            max={0.95}
            step={0.05}
            value={draft.confidence_threshold}
            onChange={(e) => set("confidence_threshold", Number(e.target.value))}
            className="mt-2 block w-full accent-[var(--color-primary)]"
          />
          <span className="block text-label font-normal text-ink-muted">Below this, results go to manual review.</span>
        </label>
        <label className="mt-5 flex items-center justify-between gap-4 text-table font-medium">
          <span>
            Qualify new leads automatically
            <span className="block text-label font-normal text-ink-muted">When off, use Re-analyze on a lead to run the AI.</span>
          </span>
          <Switch checked={draft.auto_qualify_new_leads} onCheckedChange={(v) => set("auto_qualify_new_leads", v)} />
        </label>
      </Card>

      <Card>
        <CardHeader title="Try it" description="Runs your current (unsaved) settings on a sample. Nothing is saved." />
        <label className="block text-table font-medium">
          Sample inquiry
          <Textarea className="mt-1.5" rows={4} maxLength={2000} value={sample} onChange={(e) => setSample(e.target.value)} />
        </label>
        <Button className="mt-3" variant="secondary" loading={preview.isPending} disabled={sample.trim().length < 5} onClick={() => preview.mutate()}>
          <Play aria-hidden="true" /> Run preview
        </Button>
        {preview.isPending ? (
          <p className="mt-3 flex items-center gap-2 text-table text-ai-ink">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" /> Asking the local model… (10–30 s)
          </p>
        ) : null}
        {preview.data ? <PreviewView result={preview.data} /> : null}
      </Card>
    </div>
  );
}

function PreviewView({ result }: { result: PreviewResult }) {
  const x = result.extracted;
  const rows: [string, string][] = [
    ["Intent", x.intent],
    ["Budget", formatBudget(x.budget_amount, x.currency)],
    ["Location", [x.location, x.preferred_area].filter(Boolean).join(" · ") || "—"],
    ["Requirements", x.requirements ?? "—"],
    ["Timeline", formatTimeline(x.timeline_text, x.timeline_months)],
    ["Urgency", x.urgency],
    ["Missing", result.missing_info.join(", ") || "—"],
  ];
  return (
    <div className="mt-4 border-t border-border pt-4">
      <div className="flex items-baseline justify-between">
        <p className="text-[32px] font-semibold leading-none tabular">{result.score}</p>
        <p className="text-label text-ink-muted">
          {(result.duration_ms / 1000).toFixed(1)} s · confidence {result.confidence.toFixed(2)} · {result.model}
        </p>
      </div>
      {result.status === "needs_review" ? (
        <p className="mt-2 text-table text-warning-ink">Would go to manual review: {result.review_reasons.join("; ")}</p>
      ) : (
        <p className="mt-2 text-table text-success-ink">Would be qualified · {result.priority} priority</p>
      )}
      <dl className="mt-3 grid grid-cols-[110px_1fr] gap-y-1.5 text-table">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-ink-muted">{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function ScoringTab({ draft, set, total }: { draft: Draft; set: Setter; total: number }) {
  const rules = draft.priority_rules;
  const setRule = (key: keyof Draft["priority_rules"], value: number) => set("priority_rules", { ...rules, [key]: value });
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_360px]">
      <Card>
        <CardHeader
          title="Lead Scoring"
          description="The final score is calculated by your rules below, using information the AI extracted. The AI never sets the score on its own."
        />
        <ul className="flex flex-col divide-y divide-border">
          {FACTOR_KEYS.map((key) => (
            <li key={key} className="flex items-center gap-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="text-body font-medium">{FACTOR_LABELS[key].label}</p>
                <p className="text-label text-ink-muted">{FACTOR_LABELS[key].hint}</p>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                aria-label={`${FACTOR_LABELS[key].label} weight`}
                value={draft.scoring_weights[key]}
                onChange={(e) => set("scoring_weights", { ...draft.scoring_weights, [key]: Number(e.target.value) })}
                className="w-40 accent-[var(--color-primary)]"
              />
              <span className="w-12 text-right font-semibold tabular">{draft.scoring_weights[key]}%</span>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex items-center justify-between">
          <p className={cn("text-table font-semibold", total === 100 ? "text-success-ink" : "text-danger-ink")} role="status">
            Weights total {total}%{total !== 100 ? " · must be exactly 100% to save" : ""}
          </p>
          <Button variant="ghost" size="sm" onClick={() => set("scoring_weights", { ...DEFAULT_WEIGHTS })}>
            Reset to defaults
          </Button>
        </div>
      </Card>
      <Card>
        <CardHeader title="Priority & budget range" />
        <div className="grid grid-cols-2 gap-3">
          <NumberField label="High from score" value={rules.high_min} min={1} max={100} onChange={(v) => setRule("high_min", v)} />
          <NumberField label="Medium from score" value={rules.medium_min} min={0} max={99} onChange={(v) => setRule("medium_min", v)} />
          <NumberField label="Lowest budget (PKR)" value={rules.budget_min} min={0} onChange={(v) => setRule("budget_min", v)} />
          <NumberField label="Highest budget (PKR)" value={rules.budget_max} min={0} onChange={(v) => setRule("budget_max", v)} />
        </div>
        <p className="mt-3 text-label text-ink-muted">
          A budget inside this range counts fully; outside it counts 40%. Scores of {rules.high_min}+ are High,{" "}
          {rules.medium_min}–{rules.high_min - 1} Medium, below {rules.medium_min} Low.
        </p>
        <pre className="mt-3 whitespace-pre-wrap rounded-control bg-subtle p-3 text-label text-ink-secondary">
          score = Σ(weight × factor 0–1){"\n"}Facts the AI was less than 50% sure about count as missing.
        </pre>
      </Card>
    </div>
  );
}

function NumberField({ label, value, min, max, onChange }: { label: string; value: number; min: number; max?: number; onChange: (v: number) => void }) {
  return (
    <label className="block text-table font-medium">
      {label}
      <Input
        className="mt-1.5 tabular"
        type="number"
        min={min}
        max={max}
        value={Number.isFinite(value) ? value : ""}
        onChange={(e) => onChange(Number(e.target.value))}
      />
    </label>
  );
}

const TONES: { key: Draft["tone"]; label: string; hint: string }[] = [
  { key: "professional", label: "Professional", hint: "Clear, courteous, efficient" },
  { key: "friendly", label: "Friendly", hint: "Warm and approachable" },
  { key: "formal", label: "Formal", hint: "Traditional business tone" },
  { key: "conversational", label: "Conversational", hint: "Relaxed, short sentences" },
];

function StyleTab({ draft, set }: { draft: Draft; set: Setter }) {
  return (
    <Card className="max-w-3xl">
      <CardHeader title="Communication Style" description="How AI-drafted emails should sound. A person always reviews them." />
      <fieldset>
        <legend className="text-table font-medium">Tone</legend>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          {TONES.map((tone) => (
            <label
              key={tone.key}
              className={cn(
                "flex cursor-pointer flex-col rounded-control border p-3 text-table",
                draft.tone === tone.key ? "border-primary bg-hover" : "border-border hover:bg-subtle",
              )}
            >
              <span className="flex items-center gap-2 font-medium">
                <input
                  type="radio"
                  name="tone"
                  className="accent-[var(--color-primary)]"
                  checked={draft.tone === tone.key}
                  onChange={() => set("tone", tone.key)}
                />
                {tone.label}
              </span>
              <span className="ml-5 text-label text-ink-muted">{tone.hint}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <label className="mt-5 block text-table font-medium">
        Response length
        <NativeSelect className="mt-1.5 max-w-xs" value={draft.response_length} onChange={(e) => set("response_length", e.target.value as Draft["response_length"])}>
          <option value="short">Short</option>
          <option value="medium">Medium</option>
          <option value="detailed">Detailed</option>
        </NativeSelect>
      </label>
      <label className="mt-5 block text-table font-medium">
        Email instructions
        <Textarea
          className="mt-1.5"
          rows={3}
          maxLength={1500}
          placeholder="e.g. Always thank the customer, confirm one concrete next step, and never quote a final price."
          value={draft.email_instructions}
          onChange={(e) => set("email_instructions", e.target.value)}
        />
      </label>
      <label className="mt-5 block text-table font-medium">
        Signature <span className="font-normal text-ink-muted">(empty = salesperson’s name and business name)</span>
        <Textarea className="mt-1.5" rows={3} maxLength={500} value={draft.email_signature} onChange={(e) => set("email_signature", e.target.value)} />
      </label>
    </Card>
  );
}

function ToggleRow({ title, hint, checked, onChange }: { title: string; hint: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="flex items-center justify-between gap-4 py-3 text-table font-medium">
      <span>
        {title}
        <span className="block text-label font-normal text-ink-muted">{hint}</span>
      </span>
      <Switch checked={checked} onCheckedChange={onChange} />
    </label>
  );
}

function ApprovalTab({ draft, set }: { draft: Draft; set: Setter }) {
  return (
    <Card className="max-w-3xl">
      <CardHeader title="Approval Settings" description="Where a person must check AI work before anything leaves Relay." />
      <div className="divide-y divide-border">
        <ToggleRow
          title="Require approval before sending emails"
          hint="Recommended. Sales Managers, Admins and Owners can approve."
          checked={draft.require_email_approval}
          onChange={(v) => set("require_email_approval", v)}
        />
        <ToggleRow
          title="Allow Sales Agents to approve their own drafts"
          hint="Off: agents submit drafts for a manager to approve."
          checked={draft.agents_can_self_approve}
          onChange={(v) => set("agents_can_self_approve", v)}
        />
        <ToggleRow
          title="Read the mood of customer messages"
          hint="The AI labels each incoming message Positive, Neutral or Negative."
          checked={draft.analyze_sentiment}
          onChange={(v) => set("analyze_sentiment", v)}
        />
        <div className="flex flex-wrap items-center justify-between gap-3 py-3">
          <div>
            <label htmlFor="auto-summary" className="text-table font-medium">
              Summarize long conversations automatically
            </label>
            <p className="text-label text-ink-muted">The AI writes a short summary after this many new messages. Off by default.</p>
          </div>
          <NativeSelect
            id="auto-summary"
            className="w-44"
            value={String(draft.auto_summary_after)}
            onChange={(e) => set("auto_summary_after", Number(e.target.value))}
          >
            <option value="0">Off</option>
            {[3, 5, 8, 10, 15, 20].map((n) => (
              <option key={n} value={n}>
                Every {n} messages
              </option>
            ))}
          </NativeSelect>
        </div>
      </div>
      {!draft.require_email_approval ? (
        <p className="mt-3 rounded-control border border-warning-border bg-warning-bg px-3 py-2 text-table text-warning-ink">
          With approval off, anyone who can reply to a lead can send emails directly. AI never sends on its own either way.
        </p>
      ) : null}
      <p className="mt-3 text-label text-ink-muted">Low-confidence qualifications always go to manual review (Lead Qualification tab).</p>
    </Card>
  );
}

function ModelTab({ draft, set }: { draft: Draft; set: Setter }) {
  const status = useQuery({ queryKey: ["ai-agent", "status"], queryFn: getAIStatus });
  const test = useMutation({ mutationFn: testAIConnection, onError: (error) => toast.error(error.message) });
  const s = status.data;
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_380px]">
      <Card>
        <CardHeader title="AI Model Settings" description="Relay runs a local model through Ollama. No paid AI service is required." />
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-table font-medium">
            AI provider
            <NativeSelect className="mt-1.5" value={draft.provider} onChange={(e) => set("provider", e.target.value as Draft["provider"])}>
              <option value="ollama">Ollama (local AI)</option>
              <option value="rules">Keyword rules (no AI, demo fallback)</option>
            </NativeSelect>
          </label>
          <label className="block text-table font-medium">
            Model
            {s && s.models.length && draft.provider === "ollama" ? (
              <NativeSelect className="mt-1.5" value={draft.model} onChange={(e) => set("model", e.target.value)}>
                {!s.models.some((m) => m.name === draft.model) ? <option value={draft.model}>{draft.model} (not installed)</option> : null}
                {s.models.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name}
                    {m.quantization ? ` (${m.quantization})` : ""}
                  </option>
                ))}
              </NativeSelect>
            ) : (
              <Input className="mt-1.5" value={draft.model} maxLength={100} onChange={(e) => set("model", e.target.value)} />
            )}
          </label>
          <label className="block text-table font-medium">
            Temperature · <span className="tabular">{draft.temperature.toFixed(2)}</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={draft.temperature}
              onChange={(e) => set("temperature", Number(e.target.value))}
              className="mt-2 block w-full accent-[var(--color-primary)]"
            />
            <span className="block text-label font-normal text-ink-muted">Lower = more consistent extraction.</span>
          </label>
          <NumberField label="Timeout (seconds)" value={draft.timeout_s} min={10} max={300} onChange={(v) => set("timeout_s", v)} />
        </div>
        <p className="mt-3 text-label text-ink-muted">Failed calls retry up to 3 times. Save to use a new model or provider.</p>
      </Card>
      <Card>
        <CardHeader title="Connection" />
        {status.isPending ? (
          <Skeleton className="h-16" />
        ) : status.isError ? (
          <FormAlert error={status.error} />
        ) : s && s.available && s.model_installed ? (
          <p className="flex items-start gap-2 text-table text-success-ink">
            <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {s.provider === "rules" ? "Keyword rules are active (no AI model needed)." : `Connected to Ollama · ${s.configured_model} is installed.`}
          </p>
        ) : (
          <p className="flex items-start gap-2 text-table text-warning-ink">
            <WifiOff className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
            {s?.message ?? "AI service unavailable."}
          </p>
        )}
        <div className="mt-3 flex gap-2">
          <Button variant="secondary" size="sm" loading={test.isPending} onClick={() => test.mutate()}>
            Test connection
          </Button>
          <Button variant="ghost" size="sm" onClick={() => void status.refetch()}>
            Refresh
          </Button>
        </div>
        {test.data ? (
          <p className={cn("mt-3 flex items-start gap-2 text-table", test.data.ok ? "text-success-ink" : "text-danger-ink")}>
            {test.data.ok ? <CircleCheck className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> : <CircleX className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
            {test.data.ok
              ? `Answered a sample inquiry in ${((test.data.duration_ms ?? 0) / 1000).toFixed(1)} s with ${test.data.model}.`
              : test.data.message}
          </p>
        ) : null}
        <p className="mt-4 text-label text-ink-muted">The test uses the saved settings. Connection details stay on the server.</p>
      </Card>
    </div>
  );
}

const TASK_TYPE_LABELS: Record<string, string> = { qualification: "Qualify lead", draft: "Draft reply", summary: "Summarize", sentiment: "Sentiment" };
const TASK_STATUS: Record<AITask["status"], { label: string; tone: "ai" | "green" | "amber" | "red" }> = {
  queued: { label: "Queued", tone: "ai" },
  running: { label: "Processing", tone: "ai" },
  succeeded: { label: "Completed", tone: "green" },
  needs_review: { label: "Needs review", tone: "amber" },
  failed: { label: "Failed", tone: "red" },
};

function ActivityTab() {
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const tasks = useQuery({
    queryKey: ["ai-agent", "tasks", type, status],
    queryFn: () => getAITasks(50, { type, status }),
    refetchInterval: (q) => (q.state.data?.some((t) => t.status === "queued" || t.status === "running") ? 5000 : false),
  });
  return (
    <Card className="overflow-x-auto p-0">
      <div className="p-5 pb-0">
        <CardHeader title="AI Activity" description="Recent AI operations for your organization." />
        <div className="mb-3 flex flex-wrap gap-2">
          <NativeSelect aria-label="Operation" className="w-48" value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All operations</option>
            <option value="qualification">Qualification</option>
            <option value="draft">Reply draft</option>
            <option value="summary">Summary</option>
            <option value="sentiment">Sentiment</option>
          </NativeSelect>
          <NativeSelect aria-label="Status" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            <option value="succeeded">Succeeded</option>
            <option value="needs_review">Needs review</option>
            <option value="failed">Failed</option>
            <option value="queued">Queued</option>
            <option value="running">Running</option>
          </NativeSelect>
        </div>
      </div>
      {tasks.isError ? <FormAlert error={tasks.error} className="m-5" /> : null}
      <table className="w-full min-w-[720px] border-separate border-spacing-0 text-table">
        <thead>
          <tr className="text-left text-label font-medium uppercase tracking-[0.04em] text-ink-muted">
            {["Operation", "Related lead", "Status", "When", "Duration"].map((h) => (
              <th key={h} scope="col" className="border-y border-border bg-canvas px-4 py-2.5 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tasks.isPending ? (
            <tr>
              <td colSpan={5} className="px-4 py-3">
                <Skeleton className="h-8 w-full" />
              </td>
            </tr>
          ) : (
            tasks.data?.map((t) => (
              <tr key={t.id} className="hover:bg-canvas">
                <td className="border-b border-border px-4 py-3 font-medium">{TASK_TYPE_LABELS[t.type] ?? t.type}</td>
                <td className="border-b border-border px-4 py-3">
                  {t.entity_type === "lead" ? (
                    <Link href={`/leads/${t.entity_id}`} className="text-primary hover:underline">
                      {t.entity_name ?? "Deleted lead"}
                    </Link>
                  ) : (
                    "—"
                  )}
                </td>
                <td className="border-b border-border px-4 py-3">
                  <Badge tone={TASK_STATUS[t.status].tone}>{TASK_STATUS[t.status].label}</Badge>
                  {t.error_message ? <span className="mt-0.5 block text-label text-ink-muted">{t.error_message}</span> : null}
                </td>
                <td className="border-b border-border px-4 py-3 text-ink-secondary">{formatRelative(t.queued_at)}</td>
                <td className="border-b border-border px-4 py-3 tabular text-ink-secondary">
                  {t.duration_ms !== null ? `${(t.duration_ms / 1000).toFixed(1)} s` : "—"}
                </td>
              </tr>
            ))
          )}
        </tbody>
      </table>
      {tasks.data && tasks.data.length === 0 ? (
        <p className="p-6 text-center text-table text-ink-muted">No AI operations yet. New website inquiries are analyzed automatically.</p>
      ) : null}
    </Card>
  );
}
