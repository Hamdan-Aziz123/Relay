"use client";

import {
  Archive,
  ArrowRight,
  Bell,
  CalendarDays,
  CheckCircle2,
  Clock,
  Columns3,
  Copy,
  Eye,
  Filter,
  GitBranch,
  HelpCircle,
  LayoutDashboard,
  Loader2,
  Mail,
  MoreHorizontal,
  RotateCcw,
  Search,
  Send,
  Settings,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
  Workflow,
  XCircle,
  Zap,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Avatar, AvatarStack } from "@/components/ui/avatar";
import { Badge, PRIORITY_TONES, STAGE_TONES, ScoreBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogTrigger,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Segmented,
  SheetContent,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Tooltip,
} from "@/components/ui/overlays";
import { Card, Eyebrow, Skeleton } from "@/components/ui/surfaces";
import { Checkbox, Switch } from "@/components/ui/toggles";
import { formatPkrShort } from "@/lib/format";

/**
 * A living copy of the "Design system" board (design/boards/Main.dc.html).
 * Open /dev/design-system next to the board to compare them. Every control here
 * is the real component used by the app, so if it looks right here it looks
 * right everywhere.
 */

function Section({ title, note, children }: { title: string; note: string; children: React.ReactNode }) {
  return (
    <section className="grid gap-8 border-t border-border py-8 md:grid-cols-[220px_minmax(0,1fr)]">
      <div>
        <h2 className="text-[16px] font-semibold">{title}</h2>
        <p className="mt-1.5 text-table leading-normal text-ink-muted">{note}</p>
      </div>
      <div className="flex min-w-0 flex-col gap-5">{children}</div>
    </section>
  );
}

function Swatch({ name, hex, bordered = false }: { name: string; hex: string; bordered?: boolean }) {
  return (
    <div className="min-w-0">
      <div className={`h-16 rounded-[10px] ${bordered ? "border border-border" : ""}`} style={{ background: hex }} />
      <div className="mt-2 text-table font-medium">{name}</div>
      <div className="tabular text-label text-ink-muted">{hex}</div>
    </div>
  );
}

const SWATCHES: { group: string; items: [string, string, boolean?][] }[] = [
  {
    group: "Brand",
    items: [
      ["Deep Navy", "#172554"],
      ["Primary Blue", "#2563EB"],
      ["Soft Blue", "#3B82F6"],
      ["AI Violet", "#7C3AED"],
      ["AI Tint", "#F3E8FF"],
      ["Teal", "#0D9488"],
    ],
  },
  {
    group: "Surfaces & text",
    items: [
      ["Canvas", "#F8FAFC", true],
      ["Surface", "#FFFFFF", true],
      ["Subtle", "#F1F5F9"],
      ["Hover", "#EFF6FF"],
      ["Border", "#E2E8F0"],
      ["Border strong", "#CBD5E1"],
      ["Text", "#0F172A"],
      ["Secondary", "#475569"],
      ["Muted", "#64748B"],
      ["Disabled", "#94A3B8"],
      ["Success", "#16A34A"],
      ["Warning", "#D97706"],
      ["Error", "#DC2626"],
      ["Info", "#2563EB"],
      ["Success bg", "#DCFCE7"],
      ["Warning bg", "#FEF3C7"],
      ["Error bg", "#FEE2E2"],
      ["Info bg", "#DBEAFE"],
    ],
  },
];

const TYPE_SCALE: [string, string, string, string][] = [
  ["Page title", "26px / 600", "text-page-title font-semibold", "Sales Pipeline"],
  ["Section heading", "18px / 600", "text-section font-semibold", "Lead Performance"],
  ["Card heading", "15px / 600", "text-card-title font-semibold", "Upcoming meetings"],
  ["Body", "14px / 400", "text-body", "Customer is looking for a two-bedroom apartment in Lahore."],
  ["Table", "13px / 400", "text-table", "ahmed@example.com · Website · 2 hours ago"],
  ["Label", "12px / 500", "text-label font-medium uppercase tracking-[0.05em] text-ink-muted", "Assigned to"],
  ["Metadata", "12px / 400", "text-label", "Updated 4 min ago by Sarah Javed"],
];

const ICONS = [
  ["Overview", LayoutDashboard],
  ["Pipeline", Columns3],
  ["Leads", Users],
  ["Inbox", Mail],
  ["Calendar", CalendarDays],
  ["Workflow", Workflow],
  ["AI", Sparkles],
  ["Settings", Settings],
  ["Search", Search],
  ["Alerts", Bell],
  ["Help", HelpCircle],
  ["Trigger", Zap],
  ["Condition", GitBranch],
  ["Approval", ShieldCheck],
  ["Send", Send],
  ["Retry", RotateCcw],
] as const;

export function DesignSystemShowcase() {
  const [view, setView] = useState<"Month" | "Week" | "Day" | "Agenda">("Week");
  const [tagsChecked, setTagsChecked] = useState(true);
  const [switchOn, setSwitchOn] = useState(true);
  const [phone, setPhone] = useState("+92 300 12");

  return (
    <div className="mx-auto max-w-[1312px] rounded-card border border-border bg-surface px-6 pb-8 pt-10 md:px-16">
      <div className="flex flex-wrap items-center justify-between gap-6 pb-8">
        <div>
          <h1 className="text-[32px] font-bold tracking-[-0.02em]">Relay design system</h1>
          <p className="mt-1 text-[15px] text-ink-secondary">
            Turn every inquiry into an opportunity. Foundations and components used on every screen.
          </p>
        </div>
        <div className="flex gap-2">
          <Badge tone="blue">v1.0</Badge>
          <Badge tone="slate">Light theme</Badge>
          <Badge tone="slate">shadcn/ui + Tailwind</Badge>
        </div>
      </div>

      <Section
        title="Color"
        note="Navy anchors navigation and brand. Blue is for primary actions and selection only. Violet marks anything AI. Status colors always pair with a text label."
      >
        {SWATCHES.map((group) => (
          <div key={group.group} className="flex flex-col gap-4">
            <Eyebrow>{group.group}</Eyebrow>
            <div className="grid grid-cols-3 gap-4 sm:grid-cols-6">
              {group.items.map(([name, hex, bordered]) => (
                <Swatch key={name} name={name} hex={hex} bordered={bordered} />
              ))}
            </div>
          </div>
        ))}
      </Section>

      <Section
        title="Typography"
        note="Inter throughout. Tabular numbers for metrics and tables. Line height 1.5 for body copy, 1.25 for headings."
      >
        {TYPE_SCALE.map(([name, spec, classes, sample]) => (
          <div
            key={name}
            className="grid grid-cols-[120px_90px_minmax(0,1fr)] items-baseline gap-4 border-b border-subtle py-1.5 md:grid-cols-[160px_110px_minmax(0,1fr)]"
          >
            <span className="text-table text-ink-secondary">{name}</span>
            <span className="tabular text-label text-ink-muted">{spec}</span>
            <span className={classes}>{sample}</span>
          </div>
        ))}
      </Section>

      <Section title="Spacing, radius & elevation" note="8px base grid. Borders do most of the separating; shadows are kept for things that float.">
        <div className="flex flex-wrap items-center gap-6">
          {[4, 8, 12, 16, 24, 32, 48, 64].map((size) => (
            <div key={size} className="flex flex-col items-center gap-1.5">
              <div className="rounded-[2px] bg-[#bfdbfe]" style={{ width: size, height: size }} />
              <span className="text-label text-ink-muted">{size}</span>
            </div>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {[
            ["6px", "Badges, chips", "rounded-badge"],
            ["8px", "Buttons, inputs", "rounded-control"],
            ["12px", "Cards, panels", "rounded-card"],
            ["16px", "Modals, drawers", "rounded-modal"],
          ].map(([value, use, radius]) => (
            <div key={value} className={`border border-border-strong bg-surface p-4 text-table ${radius}`}>
              <b className="font-semibold">{value}</b>
              <div className="mt-0.5 text-label text-ink-muted">{use}</div>
            </div>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
          {[
            ["Flat", "Cards, tables", ""],
            ["Raised", "Pipeline cards", "shadow-raised"],
            ["Overlay", "Menus, popovers", "shadow-overlay"],
            ["Modal", "Dialogs, drawers", "shadow-modal"],
          ].map(([name, use, shadow]) => (
            <div key={name} className={`rounded-card border border-border bg-surface px-4 py-5 text-table ${shadow}`}>
              <b className="font-semibold">{name}</b>
              <div className="mt-0.5 text-label text-ink-muted">{use}</div>
            </div>
          ))}
        </div>
      </Section>

      <Section title="Buttons" note="One primary action per view. The violet AI button only starts AI work. Destructive actions always confirm.">
        <Eyebrow>Variants</Eyebrow>
        <div className="flex flex-wrap items-center gap-4">
          <Button onClick={() => toast.success("Saved", { description: "Primary button works." })}>Save changes</Button>
          <Button variant="secondary">Cancel</Button>
          <Button variant="ghost">View all</Button>
          <Button variant="ai">
            <Sparkles aria-hidden="true" />
            Generate reply
          </Button>
          <Button variant="ai-soft">
            <Sparkles aria-hidden="true" />
            Re-analyze
          </Button>
          <Dialog>
            <DialogTrigger asChild>
              <Button variant="destructive">
                <Trash2 aria-hidden="true" />
                Delete lead
              </Button>
            </DialogTrigger>
            <DialogContent title="Delete this lead?" description="This is a demo of the confirmation pattern. Nothing will be deleted.">
              <div className="flex justify-end gap-2">
                <DialogClose asChild>
                  <Button variant="secondary">Cancel</Button>
                </DialogClose>
                <DialogClose asChild>
                  <Button variant="destructive" onClick={() => toast("Demo only — nothing was deleted.")}>
                    Delete lead
                  </Button>
                </DialogClose>
              </div>
            </DialogContent>
          </Dialog>
          <Button variant="destructive-outline">
            <Archive aria-hidden="true" />
            Archive
          </Button>
        </div>
        <Eyebrow>Sizes</Eyebrow>
        <div className="flex flex-wrap items-center gap-4">
          <Button size="sm">Small</Button>
          <Button size="md">Medium</Button>
          <Button size="lg">Large</Button>
          <Button variant="secondary" size="icon" aria-label="More actions">
            <MoreHorizontal aria-hidden="true" />
          </Button>
          <Button variant="secondary" size="icon-sm" aria-label="Filter">
            <Filter aria-hidden="true" />
          </Button>
        </div>
        <Eyebrow>States</Eyebrow>
        <div className="flex flex-wrap items-center gap-4">
          <Button>Default</Button>
          <Button className="border-primary-hover bg-primary-hover">Hover</Button>
          <Button className="outline-2 outline-offset-2 outline-primary">Focus</Button>
          <Button disabled>Disabled</Button>
          <Button loading>Saving…</Button>
        </div>
      </Section>

      <Section title="Form controls" note="Labels sit above fields. Required fields carry a red asterisk; errors explain how to fix the problem.">
        <div className="grid gap-4 md:grid-cols-3">
          <Field id="ds-name" label="Full name" required>
            {(props) => <Input {...props} defaultValue="Ahmed Khan" />}
          </Field>
          <Field id="ds-email" label="Work email">
            {(props) => <Input {...props} type="email" placeholder="name@company.com" />}
          </Field>
          <Field id="ds-city" label="Location">
            {(props) => <Input {...props} defaultValue="Lahore" />}
          </Field>
          <Field
            id="ds-phone"
            label="Phone"
            error={phone.replace(/\D/g, "").length < 12 ? "Enter a full phone number, e.g. +92 300 1234567" : undefined}
          >
            {(props) => <Input {...props} value={phone} onChange={(event) => setPhone(event.target.value)} />}
          </Field>
          <Field id="ds-disabled" label="Organization">
            {(props) => <Input {...props} disabled defaultValue="Skyline Realty" />}
          </Field>
          <Field id="ds-source" label="Lead source">
            {(props) => (
              <NativeSelect {...props} defaultValue="Website">
                {["Website", "Referral", "Social Media", "Email", "Campaign", "Manual Entry"].map((source) => (
                  <option key={source}>{source}</option>
                ))}
              </NativeSelect>
            )}
          </Field>
          <Field id="ds-budget" label="Budget (PKR)" hint={`Numbers only. Shown as ${formatPkrShort(20_000_000)}.`}>
            {(props) => <Input {...props} inputMode="numeric" defaultValue="20,000,000" />}
          </Field>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <Field id="ds-req" label="Requirements">
            {(props) => (
              <Textarea {...props} defaultValue="Two-bedroom apartment, near a school, ready to move by March." />
            )}
          </Field>
          <div className="flex flex-wrap items-center gap-5 pt-7">
            <label className="inline-flex items-center gap-2 text-body">
              <Checkbox checked={tagsChecked} onCheckedChange={(state) => setTagsChecked(state === true)} />
              Checked
            </label>
            <label className="inline-flex items-center gap-2 text-body">
              <Checkbox />
              Unchecked
            </label>
            <label className="inline-flex items-center gap-2 text-body">
              <Switch checked={switchOn} onCheckedChange={setSwitchOn} />
              {switchOn ? "On" : "Off"}
            </label>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-4">
          <div className="relative min-w-[240px] flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 size-4 text-ink-muted" aria-hidden="true" />
            <Input type="search" aria-label="Search leads…" placeholder="Search leads…" className="h-9 border-border pl-[34px] text-table" />
          </div>
          <Segmented label="Calendar view" options={["Month", "Week", "Day", "Agenda"] as const} value={view} onChange={setView} />
        </div>
      </Section>

      <Section title="Badges & avatars" note="Badges are quiet: tinted background, dark text, a dot or icon so status never relies on colour alone.">
        <Eyebrow>Pipeline stage</Eyebrow>
        <div className="flex flex-wrap gap-2">
          {Object.entries(STAGE_TONES).map(([stage, tone]) => (
            <Badge key={stage} tone={tone}>
              {stage}
            </Badge>
          ))}
        </div>
        <Eyebrow>Priority & status</Eyebrow>
        <div className="flex flex-wrap gap-2">
          {Object.entries(PRIORITY_TONES).map(([priority, tone]) => (
            <Badge key={priority} tone={tone}>
              {priority}
            </Badge>
          ))}
          <Badge tone="green">Active</Badge>
          <Badge tone="slate">Inactive</Badge>
          <Badge tone="amber" icon={<Clock aria-hidden="true" />}>
            Pending
          </Badge>
          <Badge tone="blue" icon={<Loader2 aria-hidden="true" />}>
            Running
          </Badge>
          <Badge tone="green" icon={<CheckCircle2 aria-hidden="true" />}>
            Completed
          </Badge>
          <Badge tone="red" icon={<XCircle aria-hidden="true" />}>
            Failed
          </Badge>
          <Badge tone="amber" icon={<ShieldCheck aria-hidden="true" />}>
            Waiting for approval
          </Badge>
        </div>
        <Eyebrow>AI</Eyebrow>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="ai" icon={<Sparkles aria-hidden="true" />}>
            AI generated
          </Badge>
          <Badge tone="amber" icon={<Eye aria-hidden="true" />}>
            Needs review
          </Badge>
          <Badge tone="ai" icon={<Loader2 aria-hidden="true" />}>
            AI processing
          </Badge>
          <Tooltip content="Score from your rules, using AI-extracted data">
            <span tabIndex={0}>
              <ScoreBadge score={88} />
            </span>
          </Tooltip>
          <ScoreBadge score={64} />
          <ScoreBadge score={41} />
          <Badge tone="green">Positive</Badge>
          <Badge tone="slate">Neutral</Badge>
          <Badge tone="red">Negative</Badge>
        </div>
        <Eyebrow>Avatars</Eyebrow>
        <div className="flex flex-wrap items-center gap-3">
          <Avatar name="Ahmed Khan" size="lg" />
          <Avatar name="Sarah Malik" size="lg" />
          <Avatar name="Daniel Brooks" size="lg" />
          <Avatar name="Ali Raza" size="md" />
          <Avatar name="Usman Ali" size="md" />
          <Avatar name="Emily Carter" size="xs" />
          <AvatarStack names={["Sarah Javed", "Bilal Qureshi", "Zara Hussain", "Omar Farooq", "Imran Butt", "Maria Siddiqui", "Tariq Mehmood"]} />
        </div>
      </Section>

      <Section title="Menus, tabs, feedback" note="Toasts appear bottom-right for 5 seconds; errors stay until dismissed. Tooltips explain icon-only controls and AI values.">
        <div className="flex flex-wrap items-start gap-8">
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="secondary">
                <MoreHorizontal aria-hidden="true" />
                Lead actions
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent>
              <DropdownMenuItem>
                <ArrowRight aria-hidden="true" />
                Open lead
              </DropdownMenuItem>
              <DropdownMenuItem>
                <UserPlus aria-hidden="true" />
                Assign to…
              </DropdownMenuItem>
              <DropdownMenuItem>
                <Columns3 aria-hidden="true" />
                Move stage
              </DropdownMenuItem>
              <DropdownMenuItem>
                <Copy aria-hidden="true" />
                Duplicate
              </DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem destructive>
                <Archive aria-hidden="true" />
                Archive lead
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <Dialog>
            <DialogTrigger asChild>
              <Button variant="secondary">Open drawer</Button>
            </DialogTrigger>
            <SheetContent title="Add lead" description="Drawer pattern used for Add lead and Meeting details.">
              <p className="text-body text-ink-secondary">Drawer content goes here. Escape or the × button closes it.</p>
            </SheetContent>
          </Dialog>
        </div>

        <Tabs defaultValue="overview">
          <TabsList aria-label="Lead sections">
            {["Overview", "Activity", "Conversations", "Inquiries", "Meetings", "Notes"].map((tab) => (
              <TabsTrigger key={tab} value={tab.toLowerCase()}>
                {tab}
              </TabsTrigger>
            ))}
          </TabsList>
          {["Overview", "Activity", "Conversations", "Inquiries", "Meetings", "Notes"].map((tab) => (
            <TabsContent key={tab} value={tab.toLowerCase()} className="pt-3 text-table text-ink-secondary">
              {tab} tab content.
            </TabsContent>
          ))}
        </Tabs>

        <Eyebrow>Toasts</Eyebrow>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={() => toast.success("Lead created", { description: "Ahmed Khan was added to New." })}>
            Success toast
          </Button>
          <Button variant="secondary" size="sm" onClick={() => toast("Email draft generated", { description: "Review the draft before it is sent.", icon: <Sparkles className="size-4 text-ai" aria-hidden="true" /> })}>
            AI toast
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => toast.error("Workflow failed", { description: "Send Approved Email failed at step 6.", duration: Infinity })}
          >
            Error toast (stays)
          </Button>
        </div>

        <Eyebrow>Loading skeleton</Eyebrow>
        <div className="grid gap-4 md:grid-cols-3">
          <Card>
            <Skeleton className="h-2.5 w-2/5" />
            <Skeleton className="mt-2.5 h-6 w-3/5" />
            <Skeleton className="mt-2.5 h-2.5 w-1/3" />
          </Card>
          <Card className="flex items-center gap-3">
            <Skeleton className="size-8 rounded-full" />
            <div className="flex flex-1 flex-col gap-2">
              <Skeleton className="h-2.5 w-[70%]" />
              <Skeleton className="h-2.5 w-[45%]" />
            </div>
          </Card>
          <Card className="flex flex-col gap-2.5">
            <Skeleton className="h-2.5 w-full" />
            <Skeleton className="h-2.5 w-full" />
            <Skeleton className="h-2.5 w-4/5" />
          </Card>
        </div>
      </Section>

      <Section title="Icons" note="One outline set (Lucide), 2px stroke, 16px in controls and 18–20px in navigation. Never filled, never emoji.">
        <div className="flex flex-wrap gap-2">
          {ICONS.map(([name, Icon]) => (
            <div key={name} className="flex w-16 flex-col items-center gap-1.5 text-ink-label">
              <Icon className="size-5" aria-hidden="true" />
              <span className="text-[11px] text-ink-muted">{name}</span>
            </div>
          ))}
        </div>
      </Section>
    </div>
  );
}
