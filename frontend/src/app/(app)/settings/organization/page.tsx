"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { DangerZone, LogoCard } from "@/components/settings/org-extras";
import { SettingsPage } from "@/components/settings/settings-page";
import { FormAlert, fieldError } from "@/components/shared/form-alert";
import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import { Card, CardHeader } from "@/components/ui/surfaces";
import { ME_QUERY_KEY, useCurrentUser } from "@/hooks/use-current-user";
import {
  CURRENCIES,
  DATE_FORMATS,
  INDUSTRIES,
  allTimezones,
  timezoneLabel,
} from "@/lib/organization-options";
import type { Organization } from "@/services/auth";
import { updateOrganization } from "@/services/team";

/** Where customers send inquiries (InquiryForm board). Form editing comes in Phase 9. */
function InquiryFormCard({ slug }: { slug: string }) {
  const path = `/f/${slug}`;
  const [origin, setOrigin] = useState("");
  useEffect(() => setOrigin(window.location.origin), []);
  const url = `${origin}${path}`;
  return (
    <Card>
      <CardHeader
        title="Website inquiry form"
        description="Share this link or put it on your website. Every submission becomes a lead (duplicates are merged)."
      />
      <div className="flex flex-wrap items-center gap-2">
        <Input readOnly aria-label="Inquiry form link" value={url} className="max-w-md bg-canvas" />
        <Button
          variant="secondary"
          onClick={() =>
            void navigator.clipboard
              .writeText(url)
              .then(() => toast.success("Link copied"))
              .catch(() => toast.error("Couldn’t copy. Select the link and copy it."))
          }
        >
          Copy link
        </Button>
        <Button variant="ghost" asChild>
          <a href={path} target="_blank" rel="noreferrer">
            Open form
          </a>
        </Button>
      </div>
    </Card>
  );
}

type FormState = Pick<
  Organization,
  "name" | "industry" | "website" | "phone" | "description" | "timezone" | "currency" | "date_format"
>;

function toForm(org: Organization): FormState {
  return {
    name: org.name,
    industry: org.industry,
    website: org.website ?? "",
    phone: org.phone ?? "",
    description: org.description ?? "",
    timezone: org.timezone,
    currency: org.currency,
    date_format: org.date_format,
  };
}

/**
 * Organization board (Phase 2 fields). Logo upload and "Delete organization"
 * come in Phase 9 and are not shown until they work.
 */
export default function OrganizationSettingsPage() {
  const { me, can } = useCurrentUser();
  const queryClient = useQueryClient();
  const organization = me?.organization;
  const editable = can("org.settings");
  const [form, setForm] = useState<FormState | null>(null);
  const timezones = useMemo(() => allTimezones(), []);

  useEffect(() => {
    if (organization) setForm(toForm(organization));
  }, [organization]);

  const mutation = useMutation({
    mutationFn: updateOrganization,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ME_QUERY_KEY });
      toast.success("Organization settings saved");
    },
  });

  if (!organization || !form) return null;
  const dirty = JSON.stringify(form) !== JSON.stringify(toForm(organization));
  const set =
    (key: keyof FormState) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setForm((previous) => (previous ? { ...previous, [key]: event.target.value } : previous));

  return (
    <SettingsPage title="Organization settings" description="Business identity and regional preferences.">
      <form
        className="flex max-w-3xl flex-col gap-5"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          if (!editable || !dirty || !form.name.trim()) return;
          mutation.mutate({
            ...form,
            name: form.name.trim(),
            website: form.website?.trim() || null,
            phone: form.phone?.trim() || null,
            description: form.description?.trim() || null,
          });
        }}
      >
        {!editable ? (
          <FormAlert error={new Error("Only Owners and Admins can change these settings.")} />
        ) : null}
        <FormAlert error={mutation.error} />
        <fieldset disabled={!editable} className="contents">
          <Card>
            <CardHeader title="Business details" description="Shown on emails, the inquiry form and to your team." />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                id="org-name"
                label="Organization name"
                required
                error={!form.name.trim() ? "Enter a name." : fieldError(mutation.error, "name")}
              >
                {(props) => <Input {...props} value={form.name} onChange={set("name")} />}
              </Field>
              <Field id="org-industry" label="Industry">
                {(props) => (
                  <NativeSelect {...props} value={form.industry} onChange={set("industry")}>
                    {[...new Set([...INDUSTRIES, form.industry])].map((option) => (
                      <option key={option}>{option}</option>
                    ))}
                  </NativeSelect>
                )}
              </Field>
              <Field id="org-website" label="Website" error={fieldError(mutation.error, "website")}>
                {(props) => (
                  <Input {...props} type="url" placeholder="https://" value={form.website ?? ""} onChange={set("website")} />
                )}
              </Field>
              <Field id="org-phone" label="Business phone" error={fieldError(mutation.error, "phone")}>
                {(props) => <Input {...props} type="tel" value={form.phone ?? ""} onChange={set("phone")} />}
              </Field>
              <div className="sm:col-span-2">
                <Field id="org-description" label="Business description" error={fieldError(mutation.error, "description")}>
                  {(props) => <Textarea {...props} value={form.description ?? ""} onChange={set("description")} />}
                </Field>
              </div>
            </div>
          </Card>
          <Card>
            <CardHeader title="Regional preferences" description="Used for dates, meeting times and money across Relay." />
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="org-timezone" label="Time zone">
                {(props) => (
                  <NativeSelect {...props} value={form.timezone} onChange={set("timezone")}>
                    {timezones.map((zone) => (
                      <option key={zone} value={zone}>
                        {timezoneLabel(zone)}
                      </option>
                    ))}
                  </NativeSelect>
                )}
              </Field>
              <Field id="org-date-format" label="Date format">
                {(props) => (
                  <NativeSelect {...props} value={form.date_format} onChange={set("date_format")}>
                    {DATE_FORMATS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.value} · {option.example}
                      </option>
                    ))}
                  </NativeSelect>
                )}
              </Field>
              <Field id="org-currency" label="Currency" hint={form.currency === "PKR" ? "Large amounts show as lakh / crore" : undefined}>
                {(props) => (
                  <NativeSelect {...props} value={form.currency} onChange={set("currency")}>
                    {CURRENCIES.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </NativeSelect>
                )}
              </Field>
              <Field id="org-language" label="Default language" hint="More languages may come later.">
                {(props) => (
                  <NativeSelect {...props} value="en" disabled>
                    <option value="en">English</option>
                  </NativeSelect>
                )}
              </Field>
            </div>
          </Card>
        </fieldset>
        {editable ? (
          <div className="flex justify-end gap-2">
            <Button variant="secondary" disabled={!dirty || mutation.isPending} onClick={() => setForm(toForm(organization))}>
              Cancel
            </Button>
            <Button type="submit" disabled={!dirty || !form.name.trim()} loading={mutation.isPending}>
              {mutation.isPending ? "Saving…" : "Save changes"}
            </Button>
          </div>
        ) : null}
      </form>
      <div className="mt-5 flex max-w-3xl flex-col gap-5">
        <LogoCard organization={organization} editable={editable} />
        <InquiryFormCard slug={organization.slug} />
        {can("org.delete") ? <DangerZone organization={organization} /> : null}
      </div>
    </SettingsPage>
  );
}
