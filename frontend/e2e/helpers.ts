import type { APIRequestContext, Browser, Page } from "@playwright/test";

export const PASSWORD = "E2e-Relay-2026!";
const MAILPIT = process.env.E2E_MAILPIT_URL ?? "http://localhost:8025";

export function unique(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

async function csrf(request: APIRequestContext): Promise<string> {
  const response = await request.get("/api/v1/auth/csrf");
  return ((await response.json()) as { csrf_token: string }).csrf_token;
}

/** Call the API as the signed-in person of this page (cookies are shared). */
export async function api<T = unknown>(page: Page, method: string, path: string, data?: unknown): Promise<T> {
  const token = await csrf(page.request);
  const response = await page.request.fetch(`/api/v1${path}`, {
    method,
    data,
    headers: { "X-CSRF-Token": token },
  });
  if (!response.ok()) throw new Error(`${method} ${path} → ${response.status()} ${await response.text()}`);
  return (response.status() === 204 ? null : await response.json()) as T;
}

export interface Org {
  email: string;
  name: string;
  slug: string;
  organizationId: string;
}

/** A brand-new organization with its Owner signed in on this page. */
export async function newOrganization(page: Page, label = "E2E Realty"): Promise<Org> {
  const email = `${unique("owner")}@example.com`;
  const name = `${label} ${unique("org").slice(-6)}`;
  const me = await api<{ organization: { id: string; slug: string } }>(page, "POST", "/auth/signup", {
    full_name: "Test Owner",
    email,
    password: PASSWORD,
    organization_name: name,
    accept_terms: true,
  });
  return { email, name, slug: me.organization.slug, organizationId: me.organization.id };
}

export async function newLead(page: Page, firstName: string, extra: Record<string, unknown> = {}) {
  const result = await api<{ lead: { id: string; full_name: string } }>(page, "POST", "/leads", {
    first_name: firstName,
    email: `${unique(firstName.toLowerCase())}@example.com`,
    ...extra,
  });
  return result.lead;
}

/** The newest invitation link Mailpit received for `to` (Mailpit runs in Docker). */
export async function invitationToken(request: APIRequestContext, to: string): Promise<string> {
  for (let attempt = 0; attempt < 20; attempt++) {
    const search = await request.get(`${MAILPIT}/api/v1/search?query=${encodeURIComponent(`to:${to}`)}`);
    const found = (await search.json()) as { messages: { ID: string }[] };
    const newest = found.messages?.[0];
    if (newest) {
      const message = await request.get(`${MAILPIT}/api/v1/message/${newest.ID}`);
      const text = ((await message.json()) as { Text: string }).Text;
      const token = /\/invite\/([A-Za-z0-9_-]+)/.exec(text)?.[1];
      if (token) return token;
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`No invitation email for ${to} in Mailpit`);
}

/** Invite someone with `roleKey` and sign them in on a fresh page (own cookies). */
export async function inviteAndJoin(owner: Page, browser: Browser, roleKey: string, fullName: string): Promise<Page> {
  const email = `${unique("member")}@example.com`;
  await api(owner, "POST", "/team/invitations", { email, role_key: roleKey });
  const token = await invitationToken(owner.request, email);
  const context = await browser.newContext();
  const page = await context.newPage();
  await api(page, "POST", `/invitations/${token}/accept`, { full_name: fullName, password: PASSWORD });
  return page;
}
