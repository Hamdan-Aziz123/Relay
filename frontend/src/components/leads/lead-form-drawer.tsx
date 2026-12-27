"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useDeferredValue, useEffect, useState } from "react";
import { toast } from "sonner";

import { FormAlert, fieldError } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import { Dialog, DialogClose, SheetContent } from "@/components/ui/overlays";
import { useCurrentUser } from "@/hooks/use-current-user";
import { useDirectory, usePipelines } from "@/hooks/use-workspace-data";
import {
  checkDuplicate,
  createLead,
  SOURCE_LABELS,
  updateLead,
  type LeadDetail,
  type LeadSource,
} from "@/services/leads";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const MANUAL_SOURCES: LeadSource[] = ["manual", "phone_call", "referral", "email", "social_media", "campaign", "other"];

interface FormState {
  first_name: string;
  last_name: string;
  email: string;
  phone: string;
  company_name: string;
  source: LeadSource;
  budget: string;
  location: string;
  requirements: string;
  owner_membership_id: string;
  stage_id: string;
}

function initialState(lead?: LeadDetail): FormState {
  return {
    first_name: lead?.first_name ?? "",
    last_name: lead?.last_name ?? "",
    email: lead?.email ?? "",
    phone: lead?.phone ?? "",
    company_name: lead?.company_name ?? "",
    source: lead?.source ?? "manual",
    budget: lead?.budget_text ?? (lead?.budget_amount ? String(lead.budget_amount) : ""),
    location: lead?.location ?? "",
    requirements: lead?.requirements ?? "",
    owner_membership_id: lead?.owner?.membership_id ?? "",
    stage_id: lead?.stage.id ?? "",
  };
}

/**
 * Add lead / Edit lead side drawer (Overlays board), with the live duplicate
 * warning: "A lead with this email already exists … Saving will add this as a
 * new inquiry on that lead."
 */
export function LeadFormDrawer({
  open,
  onOpenChange,
  lead,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  lead?: LeadDetail;
}) {
  const editing = Boolean(lead);
  const router = useRouter();
  const queryClient = useQueryClient();
  const { can, me } = useCurrentUser();
  const pipelines = usePipelines();
  const directory = useDirectory();
  const [form, setForm] = useState<FormState>(() => initialState(lead));
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (open) {
      setForm(initialState(lead));
      setTouched(false);
    }
  }, [open, lead]);

  const email = useDeferredValue(form.email.trim());
  const phone = useDeferredValue(form.phone.trim());
  const checkable = !editing && (EMAIL_PATTERN.test(email) || phone.replace(/\D/g, "").length >= 7);
  const duplicate = useQuery({
    queryKey: ["leads", "duplicate-check", email, phone],
    queryFn: () => checkDuplicate(EMAIL_PATTERN.test(email) ? email : "", phone),
    enabled: open && checkable,
    staleTime: 30_000,
  });
  const match = checkable ? duplicate.data?.match : null;

  const save = useMutation({
    mutationFn: async () => {
      const payload = {
        first_name: form.first_name.trim(),
        last_name: form.last_name.trim() || null,
        email: form.email.trim() || null,
        phone: form.phone.trim() || null,
        company_name: form.company_name.trim() || null,
        source: form.source,
        budget: form.budget.trim() || null,
        location: form.location.trim() || null,
        requirements: form.requirements.trim() || null,
      };
      if (lead) {
        return { lead: await updateLead(lead.id, payload), created: false, message: "Lead updated" };
      }
      return createLead({
        ...payload,
        owner_membership_id: form.owner_membership_id || null,
        stage_id: form.stage_id || null,
      });
    },
    onSuccess: (result) => {
      void queryClient.invalidateQueries({ queryKey: ["leads"] });
      toast.success(result.message);
      onOpenChange(false);
      if (!editing) router.push(`/leads/${result.lead.id}`);
    },
  });

  const errors = {
    first_name: !form.first_name.trim() ? "Enter a first name." : fieldError(save.error, "first_name"),
    email:
      form.email.trim() && !EMAIL_PATTERN.test(form.email.trim())
        ? "Enter a valid email, like name@example.com"
        : !form.email.trim() && !form.phone.trim()
          ? "Add an email or a phone number."
          : fieldError(save.error, "email"),
  };
  const valid = !errors.first_name && !errors.email;
  const stages = pipelines.data?.[0]?.stages ?? [];
  const canAssign = can("leads.assign");

  const set =
    (key: keyof FormState) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setForm((previous) => ({ ...previous, [key]: event.target.value }));

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <SheetContent title={editing ? "Edit lead" : "Add lead"} description={editing ? lead?.full_name : undefined}>
        <form
          id="lead-form"
          className="flex flex-col gap-4"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            setTouched(true);
            if (valid && !save.isPending) save.mutate();
          }}
        >
          <FormAlert error={save.error && !fieldError(save.error, "email") ? save.error : null} />
          <div className="grid grid-cols-2 gap-3">
            <Field id="lead-first" label="First name" required error={touched ? errors.first_name : undefined}>
              {(props) => <Input {...props} value={form.first_name} onChange={set("first_name")} autoFocus />}
            </Field>
            <Field id="lead-last" label="Last name">
              {(props) => <Input {...props} value={form.last_name} onChange={set("last_name")} />}
            </Field>
          </div>
          <Field id="lead-email" label="Email" hint="Email or phone is required." error={touched ? errors.email : undefined}>
            {(props) => <Input {...props} type="email" value={form.email} onChange={set("email")} />}
          </Field>
          <Field id="lead-phone" label="Phone">
            {(props) => <Input {...props} type="tel" placeholder="+92 300 1234567" value={form.phone} onChange={set("phone")} />}
          </Field>
          {match ? (
            <div role="status" className="flex gap-2 rounded-control border border-warning-border bg-warning-bg p-3 text-table text-warning-ink">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <p>
                A lead with this {match.matched_by} already exists
                {match.lead_id && match.full_name ? (
                  <>
                    :{" "}
                    <Link href={`/leads/${match.lead_id}`} className="font-semibold underline">
                      {match.full_name}
                    </Link>
                    {match.stage_name ? ` (${match.stage_name})` : ""}
                  </>
                ) : match.owner_name ? (
                  ` (assigned to ${match.owner_name})`
                ) : (
                  ""
                )}
                . Saving will add this as a new inquiry on that lead.
              </p>
            </div>
          ) : null}
          <Field id="lead-company" label="Company">
            {(props) => <Input {...props} placeholder="Optional" value={form.company_name} onChange={set("company_name")} />}
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field id="lead-source" label="Lead source">
              {(props) => (
                <NativeSelect {...props} value={form.source} onChange={set("source")}>
                  {(editing && !MANUAL_SOURCES.includes(form.source) ? [form.source, ...MANUAL_SOURCES] : MANUAL_SOURCES).map(
                    (source) => (
                      <option key={source} value={source}>
                        {SOURCE_LABELS[source]}
                      </option>
                    ),
                  )}
                </NativeSelect>
              )}
            </Field>
            <Field id="lead-budget" label={`Budget (${me?.organization?.currency ?? "PKR"})`} hint="e.g. 45,000,000 or 2 crore">
              {(props) => <Input {...props} value={form.budget} onChange={set("budget")} />}
            </Field>
          </div>
          <Field id="lead-location" label="Location">
            {(props) => <Input {...props} value={form.location} onChange={set("location")} />}
          </Field>
          <Field id="lead-requirements" label="Requirements">
            {(props) => <Textarea {...props} value={form.requirements} onChange={set("requirements")} />}
          </Field>
          {!editing ? (
            <div className="grid grid-cols-2 gap-3">
              {canAssign ? (
                <Field id="lead-owner" label="Assigned salesperson">
                  {(props) => (
                    <NativeSelect {...props} value={form.owner_membership_id} onChange={set("owner_membership_id")}>
                      <option value="">Unassigned</option>
                      {directory.data?.map((member) => (
                        <option key={member.membership_id} value={member.membership_id}>
                          {member.full_name}
                        </option>
                      ))}
                    </NativeSelect>
                  )}
                </Field>
              ) : null}
              <Field id="lead-stage" label="Pipeline stage">
                {(props) => (
                  <NativeSelect {...props} value={form.stage_id} onChange={set("stage_id")}>
                    {stages
                      .filter((stage) => stage.kind === "open")
                      .map((stage) => (
                        <option key={stage.id} value={stage.id}>
                          {stage.name}
                        </option>
                      ))}
                  </NativeSelect>
                )}
              </Field>
            </div>
          ) : null}
        </form>
        <div className="sticky bottom-0 -mx-6 -mb-5 mt-6 flex justify-end gap-2 border-t border-border bg-surface px-6 py-4">
          <DialogClose asChild>
            <Button variant="secondary">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="lead-form" loading={save.isPending}>
            {save.isPending ? "Saving…" : editing ? "Save changes" : "Save lead"}
          </Button>
        </div>
      </SheetContent>
    </Dialog>
  );
}
