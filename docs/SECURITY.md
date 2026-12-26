# Relay — Security

How Relay protects accounts and keeps each organization's data separate.
Written for learning: each section says **what**, **why** and **where in the code**.

_Last updated: Phase 2 (23 Dec 2026)_

## 1. Authentication (who are you?)

| Topic | How Relay does it | Code |
|---|---|---|
| Passwords | Stored only as **Argon2id** hashes (slow, salted, one-way). We can check a password but never read it back. | `backend/app/core/security.py` |
| Password policy | ≥ 12 characters, a number, a symbol, not your email (Signup board). Checked on the server; the browser shows the same rules live. | `security.password_problems`, `frontend/src/lib/password-policy.ts` |
| Unknown email vs wrong password | Same message, same timing (a dummy hash is checked when the email is unknown), so the login form can't be used to discover accounts. | `auth_service.login` |
| Brute force | 5 failed attempts per email + IP → locked for 15 minutes (Redis counter). | `core/rate_limit.py` |
| Sessions (decision **D1**) | After sign-in the browser gets a cookie with a random 256-bit token. The database stores only its **SHA-256 hash**. | `auth_service.create_session` |
| Cookie flags | `HttpOnly` (JavaScript can't read it), `SameSite=Lax`, `Secure` when `SESSION_COOKIE_SECURE=true` (required in production). | `api/deps.set_session_cookie` |
| Expiry | Normal: 12 h idle, 7 days max. "Remember me": 30 days. | `auth_service.resolve_session` |
| Sign out | Deletes the session row, so the cookie stops working immediately. | `POST /auth/logout` |
| Password change | Signs out every *other* device. | `auth_service.change_password` |
| Password reset | Emailed link (Mailpit locally) with a one-time token, valid 60 min. Same answer whether the email exists or not. Using it signs out every device. | `auth_service.request_password_reset / reset_password` |
| Invitations | Emailed link with a one-time token (hash stored), valid 7 days. "Resend" creates a new token; the old link stops working. | `team_service` |

**Why server-side sessions instead of JWT?** A session can be ended instantly
(sign out, deactivate a member, "sign out that device"). A JWT stays valid
until it expires unless you build a revocation list, which is a session table
again.

## 2. CSRF (cross-site request forgery)

Because the browser sends the session cookie automatically, a malicious website
could try to make your browser POST to Relay. Two layers stop that:

1. `SameSite=Lax` cookies are not sent with cross-site POSTs.
2. **Double-submit token**: every POST/PUT/PATCH/DELETE must carry an
   `X-CSRF-Token` header equal to the `relay_csrf` cookie. Other sites can't
   read Relay's cookies, so they can't build that header. The frontend's
   `services/api.ts` adds it automatically.

Exempt: `/api/v1/public/*` (the website inquiry form in Phase 3, which has no
session and uses rate limits instead). Code: `backend/app/main.py`.

## 3. Authorization (what may you do?)

* **Role-based access control (RBAC).** Each membership has one role: Owner,
  Admin, Sales Manager or Sales Agent (decision **D2**: these four are fixed in
  code; custom roles come in Phase 9).
* **One permission table**: `backend/app/core/permissions.py`. Routes never
  check role names; they ask for a permission: `Depends(require("team.manage"))`.
* **Scopes**: some permissions are `"assigned"` for Sales Agents (only leads
  assigned to them, from Phase 3).
* **Sales Manager sees the whole organization** (decision **D3**).
* The **Owner** can't be demoted or deactivated by anyone; nobody can change
  their own role or status.
* The frontend hides what you can't do, but **every request is checked again
  on the server**. Hiding is for convenience, not security.

## 4. Multi-tenancy (keeping companies apart)

All organizations share one database. Two independent layers keep them apart:

1. **Application layer.** The active organization comes from your session,
   never from the request body. Every service filters by `organization_id`.
   IDs belonging to another organization answer **404**, not 403, so they
   don't even confirm the record exists.
2. **Database layer: PostgreSQL row-level security (RLS).**
   * The API connects and then runs `SET ROLE relay_app`. That role can read and
     write rows but has `NOBYPASSRLS` and can't change tables. (Superusers and
     table owners skip RLS, which is why the API must not use them.)
   * Before each transaction the API sets `app.current_org` (see
     `core/database.py` and `core/tenancy.py`).
   * Each tenant table has the policy
     `organization_id = app_current_org()`, so a query that forgot its
     `WHERE organization_id = …` still returns nothing from other companies,
     and inserting a row for another company is refused.
   * `system_context()` turns the check off for a few deliberate lookups that
     happen before an organization is known (an invitation token). Those
     functions filter by hand.
   * `relay_app` may not modify system roles or delete audit entries.

Tables with RLS in Phase 2: `invitations`, `audit_logs`. Every tenant table
added later (leads, inquiries, …) gets the same policy in its migration.

Tests: `backend/tests/test_tenancy.py` checks both layers (API and raw SQL as
`relay_app`).

## 5. Audit log

Important changes are recorded in `audit_logs` (who, what, when, from which IP):
organization created/updated, sign-in, password changed, invitations
created/resent/revoked/accepted, role changes, deactivation/reactivation. The
app role can only insert rows, never edit or delete them. A viewer comes in
Phase 9.

## 6. Email safety

* Locally every email goes to **Mailpit** (http://localhost:8025); nothing
  leaves your Mac.
* Relay refuses to use any SMTP server other than Mailpit/localhost unless
  `ALLOW_EXTERNAL_SMTP=true` is set on purpose (`integrations/email/smtp.py`).
* AI-written customer emails (Phase 6) will additionally need human approval.

## 7. Secrets and logs

* `.env` is git-ignored; `.env.example` holds safe local defaults only.
* Logs never contain passwords, tokens, or message bodies. Sign-in failures are
  logged without the email address.
* Errors returned to the browser never include stack traces or SQL; they carry
  a request ID to find the server log line.

## 7b. Phase 9 additions

* **Custom roles.** Stored per organization in `roles.permissions`, cleaned on
  every read (`clean_permissions`): unknown permissions are dropped, "assigned
  only" is allowed only where it makes sense, and Owner-only permissions
  (delete organization) can never be given. A database trigger refuses any
  change to the four system roles by the app role, even with RLS bypass.
* **Uploads.** Logo and profile photo: max 512 KB, PNG/JPEG/WebP recognised by
  their first bytes (not by the browser's claim). SVG is refused (it can carry
  scripts). Images are served only to signed-in users, with
  `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'none'`.
  Logos are tenant rows (RLS); another organization gets 404.
* **Delete organization.** Owner only (`org.delete`), typed name confirmation,
  audit entry + server log line, organization locked at once (HTTP 410), then
  deleted by a background job through `ON DELETE CASCADE`. Other organizations
  and the users' other memberships are untouched (tested).
* **Audit log viewer.** `audit.view` only; entries are append-only (the app role
  has no UPDATE/DELETE on `audit_logs`).
* **Notifications** are per person and per organization; marking read only
  touches your own rows. Muting a category means the row is not created.

## 7c. Phase 10 additions

* **CSV import** (`leads.import`: Owner, Admin, Sales Manager). Files are read as
  text only, never executed: max 2 MB, 5,000 rows, 50 columns, 1,000 characters
  per cell; binary files (for example .xlsx) are refused. The file is stored in
  the tenant's own row (RLS) and deleted when the import ends. Rows go through
  the normal deduplication, so an import can't create duplicates or overwrite
  existing data (it only fills empty fields). The "skipped rows" download is
  protected against spreadsheet formulas.
* Imported leads **don't trigger AI or automations** unless the importer turns
  that on, so old contacts never get surprise workflow emails.
* **⌘K search** uses the same visibility rules as the pages (agents find only
  their leads and those leads' conversations; automations need a workflow
  permission). Search terms are escaped for LIKE.
* **Sessions list for admins** (`team.manage`): only sessions signed in to this
  organization; nobody but the Owner can sign the Owner out; every sign-out is
  in the audit log. Your own session is ended from Sign out / Profile.

## 7d. Phase 11 security review

* **Every endpoint is checked by a generated test** (`tests/test_security_matrix.py`):
  - every route that asks for a permission is called by every role that lacks it
    (Owner, Admin, Sales Manager, Sales Agent and a one-permission custom role)
    and must answer 403;
  - every route outside a short, reviewed public list must answer 401 when
    nobody is signed in. A new public route fails the test until it is added
    to that list on purpose.
* **Security headers.** API: `nosniff`, `X-Frame-Options: DENY`,
  `Content-Security-Policy: default-src 'none'`, `Referrer-Policy: no-referrer`,
  `Cache-Control: no-store`, HSTS in production. Pages (Next.js): `nosniff`,
  referrer policy, permissions policy, no framing except the public inquiry
  form (`/f/...`), and a Content-Security-Policy in the production build.
* **Logs.** The request log masks secrets in URLs (invitation tokens) and never
  includes query strings or bodies; tested.
* **Email verification at sign-up.** A one-time link (48 hours, only its hash is
  stored, only valid for the address it was sent to). Resending is limited to 3
  an hour. Invited people are verified by their invitation link. Accounts made
  before this feature are treated as verified.
* **Migrations**: a test builds an empty database to the newest version and
  undoes/redoes every migration one step at a time.
* **Dependency and code scans**: `make security` runs Bandit, pip-audit and
  npm audit (needs internet on your Mac to download the vulnerability lists).

## 8. Known limits (honest list)

* An unverified email doesn't block the app; it shows a banner. (Relay never
  emails customers from an unverified account's address anyway: all mail goes
  to Mailpit locally.)
* Error tracebacks in the server log may contain database values when a query
  fails unexpectedly. Logs stay on your Mac.
* No two-factor authentication (out of scope for v1).
* The login lockout is per email + IP. A distributed attack from many IPs is
  slowed by Argon2 but not blocked.
* `X-Forwarded-For` is trusted (`TRUST_PROXY_HEADERS=true`) because the API is
  only reachable through Next.js on your Mac. Turn it off if the API is ever
  exposed directly.
