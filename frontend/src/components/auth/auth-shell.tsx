import { Check, Sparkles } from "lucide-react";

import { RelayLogo } from "@/components/layout/relay-logo";
import { ThemeToggle } from "@/components/layout/theme-toggle";

/**
 * Sign-in / sign-up layout from the Login and Signup boards: navy brand panel
 * on the left (hidden on small screens), the form on the right.
 * The preview card is an illustration of what Relay does, not real data.
 */
export function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen flex-wrap bg-surface">
      <section className="relative hidden min-h-screen flex-[1_1_520px] flex-col gap-10 overflow-hidden bg-navy px-14 py-12 text-white lg:flex">
        <svg
          aria-hidden="true"
          width="520"
          height="520"
          viewBox="0 0 520 520"
          className="absolute -bottom-40 -right-40 opacity-[0.12]"
        >
          <circle cx="260" cy="260" r="250" fill="none" stroke="#93C5FD" />
          <circle cx="260" cy="260" r="180" fill="none" stroke="#93C5FD" />
          <circle cx="260" cy="260" r="110" fill="none" stroke="#93C5FD" />
        </svg>
        <div className="flex items-center gap-2.5">
          <RelayLogo size={36} />
          <span className="text-[19px] font-bold tracking-[0.02em]">Relay</span>
        </div>
        <div className="max-w-[440px]">
          <h2 className="text-[30px] font-semibold leading-tight tracking-[-0.01em]">
            Turn every inquiry into an opportunity.
          </h2>
          <p className="mt-3 text-body text-sidebar-ink">
            The AI sales workspace for real estate agencies, service businesses and sales teams.
          </p>
          <ul className="mt-6 flex flex-col gap-3 text-body">
            {[
              "Capture inquiries and stop duplicate leads",
              "AI qualifies, scores and drafts replies for you to approve",
              "Pipeline, inbox, calendar and automations in one place",
            ].map((item) => (
              <li key={item} className="flex items-start gap-2.5">
                <span className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-white/10">
                  <Check className="size-3" aria-hidden="true" />
                </span>
                {item}
              </li>
            ))}
          </ul>
        </div>
        <div
          aria-hidden="true"
          className="max-w-[440px] rounded-card border border-white/10 bg-white/[0.06] p-4 text-table"
        >
          <div className="flex items-center justify-between text-label text-sidebar-ink">
            <span>Example · New inquiry · Website</span>
            <span className="inline-flex items-center gap-1 rounded-full bg-ai/30 px-2 py-0.5 text-[#E9D5FF]">
              <Sparkles className="size-3" /> AI processing
            </span>
          </div>
          <p className="mt-2 text-white/90">
            “I want to buy a 2-bedroom apartment in Lahore. My budget is 2 crore. I want to move within 3 months.”
          </p>
          <p className="mt-2 text-label text-sidebar-ink">Purchase · PKR 2 Cr · Lahore · 3 months</p>
        </div>
        <p className="mt-auto text-label text-sidebar-muted">© 2026 Relay · Runs on your own infrastructure</p>
      </section>
      <main className="relative flex min-h-screen flex-[1_1_480px] items-center justify-center px-6 py-12">
        <ThemeToggle className="absolute right-4 top-4" />
        <div className="w-full max-w-[400px]">
          <div className="mb-8 flex items-center gap-2.5 lg:hidden">
            <RelayLogo size={32} />
            <span className="text-[17px] font-bold">Relay</span>
          </div>
          {children}
        </div>
      </main>
    </div>
  );
}

export function AuthHeading({ title, description }: { title: string; description: string }) {
  return (
    <div className="mb-6">
      <h1 className="text-page-title font-semibold tracking-[-0.01em]">{title}</h1>
      <p className="mt-1 text-body text-ink-secondary">{description}</p>
    </div>
  );
}
