"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Phone } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input, NativeSelect, Textarea } from "@/components/ui/form-controls";
import { Card, Skeleton } from "@/components/ui/surfaces";
import { Checkbox } from "@/components/ui/toggles";
import { initials } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { getPublicForm, submitInquiry } from "@/services/public-form";

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const EMPTY = {
  full_name: "",
  email: "",
  phone: "",
  company_name: "",
  interest: "",
  budget: "",
  location: "",
  timeline: "",
  message: "",
  website: "",
};

function newSubmissionId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now().toString(16)}-0000-4000-8000-${Math.random().toString(16).slice(2, 14).padEnd(12, "0")}`;
}

/**
 * The public inquiry form with its three states from the board:
 * sending → "Inquiry received" with a reference, or an error that keeps every
 * answer so the visitor can simply try again (the same submission id makes the
 * retry safe: it can never create a second inquiry).
 */
export function PublicInquiryForm({ slug }: { slug: string }) {
  const form = useQuery({ queryKey: ["public-form", slug], queryFn: () => getPublicForm(slug), retry: false });
  const [values, setValues] = useState(EMPTY);
  const [consent, setConsent] = useState(false);
  const [touched, setTouched] = useState(false);
  const [submissionId, setSubmissionId] = useState(newSubmissionId);

  const submit = useMutation({
    mutationFn: () =>
      submitInquiry(slug, {
        submission_id: submissionId,
        full_name: values.full_name.trim(),
        email: values.email.trim(),
        phone: values.phone.trim(),
        company_name: values.company_name.trim() || undefined,
        interest: values.interest || undefined,
        budget: values.budget.trim() || undefined,
        location: values.location.trim() || undefined,
        timeline: values.timeline || undefined,
        message: values.message.trim(),
        consent,
        website: values.website || undefined,
      }),
  });

  if (form.isPending) {
    return (
      <PublicLayout>
        <Skeleton className="h-[560px] w-full max-w-2xl" />
      </PublicLayout>
    );
  }
  if (form.isError || !form.data) {
    return (
      <PublicLayout>
        <Card className="max-w-lg text-center">
          <h1 className="text-section font-semibold">Form not available</h1>
          <p className="mt-2 text-body text-ink-secondary">
            {form.error instanceof ApiError && form.error.status === 404
              ? "This inquiry form doesn’t exist or is no longer accepting messages."
              : "We couldn’t load this form. Please try again in a moment."}
          </p>
        </Card>
      </PublicLayout>
    );
  }

  const data = form.data;
  const set =
    (key: keyof typeof EMPTY) => (event: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
      setValues((previous) => ({ ...previous, [key]: event.target.value }));

  const errors = {
    full_name: !values.full_name.trim() ? "Enter your name." : undefined,
    email: !EMAIL_PATTERN.test(values.email.trim()) ? "Enter a valid email, like name@example.com" : undefined,
    phone: values.phone.replace(/\D/g, "").length < 7 ? "Enter a phone number we can call, like +92 300 1234567" : undefined,
    message: !values.message.trim() ? "Tell us a little about what you’re looking for." : undefined,
    consent: !consent ? "Please allow us to contact you about this inquiry." : undefined,
  };
  const serverFields = submit.error instanceof ApiError ? submit.error.fields : {};
  const show = (key: keyof typeof errors) => (touched ? errors[key] ?? serverFields[key] : serverFields[key]);
  const valid = Object.values(errors).every((error) => !error);

  if (submit.isSuccess) {
    return (
      <PublicLayout org={data}>
        <Card className="w-full max-w-2xl p-8 text-center">
          <span className="mx-auto mb-4 flex size-12 items-center justify-center rounded-full bg-success-bg text-success-ink">
            <CheckCircle2 className="size-6" aria-hidden="true" />
          </span>
          <h2 className="text-section font-semibold" role="status">
            Inquiry received
          </h2>
          <p className="mx-auto mt-2 max-w-md text-body text-ink-secondary">{submit.data.message}</p>
          <p className="mt-4 text-table text-ink-muted">
            Reference <span className="font-semibold text-ink tabular">{submit.data.reference}</span>
          </p>
          <Button
            variant="secondary"
            className="mt-6"
            onClick={() => {
              setValues(EMPTY);
              setConsent(false);
              setTouched(false);
              setSubmissionId(newSubmissionId());
              submit.reset();
            }}
          >
            Send another inquiry
          </Button>
        </Card>
      </PublicLayout>
    );
  }

  const serverError =
    submit.isError && Object.keys(serverFields).length === 0 ? (submit.error as Error).message : null;

  return (
    <PublicLayout org={data}>
      <div className="w-full max-w-2xl">
        <h1 className="mb-6 text-[30px] font-semibold leading-tight tracking-[-0.01em]">{data.headline}</h1>
        <Card className="p-6 sm:p-8">
          <h2 className="text-section font-semibold">{data.title}</h2>
          <p className="mt-1 text-body text-ink-secondary">{data.intro}</p>

          {serverError ? (
            <div role="alert" className="mt-5 flex gap-2 rounded-control border border-danger-border bg-danger-bg p-3 text-table text-danger-ink">
              <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold">We couldn’t send your inquiry</p>
                <p>
                  {submit.error instanceof ApiError && submit.error.status === 429
                    ? serverError
                    : "Something went wrong on our side. Your answers are still here — please try again"}
                  {data.organization_phone ? `, or call us on ${data.organization_phone}.` : "."}
                </p>
              </div>
            </div>
          ) : null}

          <form
            className="mt-6 grid gap-4 sm:grid-cols-2"
            noValidate
            onSubmit={(event) => {
              event.preventDefault();
              setTouched(true);
              if (valid && !submit.isPending) submit.mutate();
            }}
          >
            <Field id="full_name" label="Full name" required error={show("full_name")}>
              {(props) => <Input {...props} autoComplete="name" value={values.full_name} onChange={set("full_name")} />}
            </Field>
            <Field id="email" label="Email" required error={show("email")}>
              {(props) => <Input {...props} type="email" autoComplete="email" value={values.email} onChange={set("email")} />}
            </Field>
            <Field id="phone" label="Phone" required error={show("phone")}>
              {(props) => <Input {...props} type="tel" autoComplete="tel" value={values.phone} onChange={set("phone")} />}
            </Field>
            <Field id="company_name" label="Company (optional)">
              {(props) => (
                <Input {...props} autoComplete="organization" placeholder="Company name" value={values.company_name} onChange={set("company_name")} />
              )}
            </Field>
            <Field id="interest" label="Interested in">
              {(props) => (
                <NativeSelect {...props} value={values.interest} onChange={set("interest")}>
                  <option value="">Choose one…</option>
                  {data.interest_options.map((option) => (
                    <option key={option}>{option}</option>
                  ))}
                </NativeSelect>
              )}
            </Field>
            <Field id="budget" label="Budget (PKR)" hint="For example: 2 crore, 45 lakh">
              {(props) => <Input {...props} value={values.budget} onChange={set("budget")} />}
            </Field>
            <Field id="location" label="Location">
              {(props) => <Input {...props} value={values.location} onChange={set("location")} />}
            </Field>
            <Field id="timeline" label="Expected timeline">
              {(props) => (
                <NativeSelect {...props} value={values.timeline} onChange={set("timeline")}>
                  <option value="">Choose one…</option>
                  {data.timeline_options.map((option) => (
                    <option key={option}>{option}</option>
                  ))}
                </NativeSelect>
              )}
            </Field>
            <div className="sm:col-span-2">
              <Field id="message" label="Message / requirements" required error={show("message")}>
                {(props) => <Textarea {...props} rows={4} maxLength={5000} value={values.message} onChange={set("message")} />}
              </Field>
            </div>
            {/* Honeypot: invisible to people and screen readers; bots fill it. */}
            <div aria-hidden="true" className="absolute -left-[10000px] h-px w-px overflow-hidden">
              <label htmlFor="website">Website</label>
              <input id="website" tabIndex={-1} autoComplete="off" value={values.website} onChange={set("website")} />
            </div>
            <div className="sm:col-span-2">
              <label className="flex cursor-pointer items-start gap-2 text-table text-ink-secondary">
                <Checkbox
                  className="mt-0.5"
                  checked={consent}
                  onCheckedChange={(value) => setConsent(value === true)}
                  aria-invalid={Boolean(show("consent")) || undefined}
                />
                {data.consent_text}
              </label>
              {show("consent") ? <p className="mt-1.5 text-label text-danger-ink">{show("consent")}</p> : null}
            </div>
            <div className="sm:col-span-2">
              <Button type="submit" size="lg" className="w-full sm:w-auto" loading={submit.isPending}>
                {submit.isPending ? "Sending your inquiry…" : submit.isError ? "Try again" : "Submit Inquiry"}
              </Button>
            </div>
          </form>
        </Card>
        <p className="mt-4 text-center text-label text-ink-muted">
          Powered by Relay · Your details are only shared with {data.organization_name}.
        </p>
      </div>
    </PublicLayout>
  );
}

function PublicLayout({
  org,
  children,
}: {
  org?: { organization_name: string; organization_phone: string | null };
  children: React.ReactNode;
}) {
  return (
    <div className="min-h-screen bg-canvas">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex h-16 max-w-5xl items-center gap-3 px-6">
          {org ? (
            <>
              <span className="flex size-9 items-center justify-center rounded-control bg-navy text-label font-bold text-white">
                {initials(org.organization_name)}
              </span>
              <span className="font-semibold">{org.organization_name}</span>
              {org.organization_phone ? (
                <a
                  href={`tel:${org.organization_phone.replace(/\s/g, "")}`}
                  className="ml-auto flex items-center gap-1.5 text-table font-medium text-primary hover:text-primary-hover"
                >
                  <Phone className="size-4" aria-hidden="true" />
                  {org.organization_phone}
                </a>
              ) : null}
            </>
          ) : null}
        </div>
      </header>
      <main className="mx-auto flex max-w-5xl justify-center px-6 py-10">{children}</main>
    </div>
  );
}
