# Phase 2 report — Authentication, organizations, roles & team

_Date: 23 Dec 2026 · Status: **Completed · Partly tested** (see §9)_

## 1. What was implemented

**Backend**
- Sign-up (creates you, your organization, and makes you Owner), sign-in with
  "Remember me for 30 days", sign-out, "who am I".
- Server-side sessions in an HttpOnly cookie; CSRF protection on every
  state-changing request.
- Login lockout (5 failures / 15 min per email + IP), Argon2 password hashing,
  the Signup board's password policy.
- Forgot / reset password by email (Mailpit), change password (signs out your
  other devices), list and sign out signed-in devices.
- Several organizations per person: organization switcher and "Create
  organization".
- Team: invite by email (7-day link, resend makes a new link, revoke), accept as
  a new or existing account, change role, deactivate / reactivate (signs them
  out of that organization at once), seat limit (placeholder 10).
- Read-only roles & permissions matrix from one permission table in code.
- Organization settings (business details and regional preferences).
- Audit log of important changes.
- **Tenant isolation in two layers**: every query filters by organization, and
  PostgreSQL row-level security as a limited `relay_app` role.

**Frontend**
- Login, Signup, Forgot password, Reset password, Invitation pages (Login and
  Signup boards, all states: error, disabled, signing in, redirecting).
- Sign-in gate around the app; Next.js `proxy.ts` sends signed-out visitors to
  Login; any expired session sends you back to Login once.
- Sidebar: organization switcher (with Create organization) and the signed-in
  user with Log out. Header breadcrumb shows organization › section › page.
- Settings: Organization, Team (filters, invite modal, role menu, deactivate
  with confirmation, pending invitations with Resend/Revoke), Roles &
  permissions (matrix), Profile (details, password, signed-in devices).

## 2. Why it was built this way

| Choice | Reason |
|---|---|
| Sessions, not JWT (D1) | Can be ended instantly: sign out, deactivate, "sign out that device". |
| Four fixed roles in code (D2) | One permission table, simple and testable. Custom roles (Roles board) come in Phase 9 without changing any route. |
| Sales Manager sees all leads (D3) | No "teams" concept needed yet. |
| Row-level security + `SET ROLE relay_app` | A forgotten `WHERE organization_id` can't leak data; superusers would skip RLS, so the API uses a limited role. |
| 404 for other organizations' IDs | Doesn't confirm the record exists. |
| Hide, don't disable, future features | Logo upload, notification preferences, custom roles, Settings overview, Integrations, Security tab appear in the phase that builds them. |
| Email after commit, through the worker | Never email a link for something that was rolled back; the user doesn't wait for SMTP. |

## 3. Files created or changed

```
backend/
  migrations/versions/20261223_0002_auth_orgs_team.py   (new, plain SQL incl. RLS)
  app/core/{security,permissions,tenancy,rate_limit,queries}.py   (new)
  app/core/{config,database}.py, app/main.py   (changed: settings, SET ROLE, tenant context, CSRF)
  app/models/{identity,audit,_types,__init__}.py   (new)
  app/schemas/{auth,organization,team,roles,common}.py   (new)
  app/services/{auth,organization,team,audit,email,me}_service.py, pipeline_defaults.py   (new)
  app/integrations/email/{message,smtp}.py   (new)
  app/workers/tasks.py   (email.send task)
  app/api/deps.py, app/api/routes/{auth,organizations,team,roles,invitations}.py, app/api/router.py
  tests/conftest.py (real test database), tests/helpers.py,
  tests/test_{security_unit,auth_api,team_api,tenancy}.py   (new)
  pyproject.toml (argon2-cffi, email-validator)
frontend/src/
  proxy.ts
  app/(auth)/{layout, login, signup, forgot-password, reset-password, invite/[token]}
  app/(app)/layout.tsx (sign-in gate), app/(app)/settings/{page, organization, team, roles, profile}
  app/{page,providers}.tsx
  components/auth/{auth-shell,auth-gate,password-input,password-checklist,create-organization-form,auth-forms.test}.tsx
  components/layout/{sidebar,app-header,nav-items,organization-switcher,user-card}
  components/settings/{settings-page,invite-member-dialog}.tsx
  components/shared/{form-alert,confirm-dialog}.tsx
  services/{api (CSRF), auth, team}.ts, hooks/use-current-user.ts
  lib/{password-policy,dates,navigation,devices,organization-options}.ts + tests
docs/ SECURITY.md, DATABASE.md, phases/PHASE_2.md
.env.example, docker-compose.yml (APP_BASE_URL, SESSION_COOKIE_SECURE)
to-install/Makefile.txt (test-backend starts PostgreSQL), to-install/ci.yml.txt (REQUIRE_DB=1)
```

## 4. Database changes

Migration **0002**: `organizations`, `users`, `roles` (4 system roles seeded),
`organization_memberships`, `invitations`, `user_sessions`,
`password_reset_tokens`, `audit_logs`, helper functions, RLS policies, and the
`relay_app` role with its grants. Details: `docs/DATABASE.md`.

## 5. API endpoints

| Method & path | Who |
|---|---|
| `GET /auth/csrf` | anyone |
| `POST /auth/signup`, `POST /auth/login`, `POST /auth/logout` | anyone |
| `GET/PATCH /auth/me` | signed in |
| `POST /auth/switch-organization`, `POST /auth/organizations` | signed in |
| `POST /auth/password/change` | signed in |
| `POST /auth/password/forgot`, `POST /auth/password/reset` | anyone |
| `GET /auth/sessions`, `DELETE /auth/sessions/{id}` | signed in |
| `GET /organizations/current` | member · `PATCH` needs `org.settings` |
| `GET /team/members`, `PATCH /team/members/{id}` | `team.manage` |
| `POST /team/invitations`, `POST …/{id}/resend`, `DELETE …/{id}` | `team.manage` |
| `GET /team/directory` | any member |
| `GET /roles` | any member |
| `GET /invitations/{token}`, `POST /invitations/{token}/accept` | link holder |

## 6. Background jobs

`email.send` (queue `default`): sends invitation and password-reset emails to
SMTP (Mailpit), retrying with back-off on SMTP errors.

## 7. AI features

None in this phase.

## 8. Security considerations

See `docs/SECURITY.md`. Highlights: Argon2, hashed tokens, HttpOnly + SameSite
cookies, CSRF header, lockout, no account enumeration on login or reset,
RLS as `relay_app`, 404 across tenants, audit log, external SMTP blocked.

## 9. Test status (honest)

| Check | Result |
|---|---|
| Migration 0002 SQL applied to a real **PostgreSQL 16.15** in Claude's sandbox: upgrade, downgrade, upgrade again | **Passed** |
| Row-level security on that database as `relay_app`: no org → 0 rows; org A → only A's row; insert for org B refused; `UPDATE roles`, `DELETE audit_logs`, `ALTER TABLE` refused | **Passed** |
| Ruff lint + format (all backend code and tests) | **Passed** |
| Pure frontend logic run with Node (password rules, dates, safe redirects, device names, PKR formatting) | **26/26 passed** |
| All 81 frontend TS/TSX files parse; cross-file type check with stand-in types for missing packages | No errors in Relay's own code (remaining messages came only from the stand-ins) |
| Backend Pytest: 12 unit test functions (19 cases) + 26 database tests (16 auth, 8 team, 2 tenancy) | **Written, not run** (FastAPI/SQLAlchemy can't be installed here) |
| Vitest: auth forms, API client CSRF, password rules, dates… | **Written, not run** |
| `next build`, `tsc` with real types, ESLint, mypy | **Not run** |
| Clicking through in a browser | **Not done** |

## 10. Known limitations

- Avatar and logo upload, notification preferences, custom roles, Settings
  overview, Integrations, Security tab (audit viewer), Delete organization and
  ownership transfer: later phases, hidden until then.
- No email verification at sign-up yet; no two-factor sign-in.
- The Terms/Privacy checkbox has no linked documents (portfolio project).
- The design boards show "Inbox 12" and notifications in the shell; those arrive
  with Inbox (Phase 6) and Notifications (Phase 9).

## 11. How to test it yourself (after Phase 0)

1. Move the Makefile/CI files into place if you haven't (`to-install/README.md`).
2. `make setup && make up && make web`, then `make test` (backend tests use a
   separate `relay_test` database).
3. In the browser (http://localhost:3000):
   1. You land on **Login**. Click *Create an account*, sign up as Ali Raza /
      Skyline Realty. You arrive in the app; the sidebar shows Skyline Realty ·
      Owner.
   2. **Settings → Team → Invite Member**: invite `bilal@skylinerealty.pk` as Sales
      Agent. Open **Mailpit** (http://localhost:8025), click the link.
   3. Open the link in a **private window**, choose a name and password, join.
   4. As Bilal: Settings shows no Team tab; `/settings/team` says only Owners and
      Admins manage the team.
   5. As Ali: change Bilal's role, then deactivate him. Bilal's window is sent to
      Login on the next action; signing in shows "You're not in an organization".
   6. As Ali: organization switcher → *Create organization* "Brightline
      Marketing". Its team list doesn't contain Bilal or anyone from Skyline.
   7. Try 6 wrong passwords: the 6th attempt is locked for 15 minutes.
   8. Forgot password → Mailpit → reset → you're signed out everywhere.
4. Approve Phase 2, or tell me what's wrong (with the error ref if one is shown).

## 12. Recommended next step

Phase 3 (lead capture, deduplication, leads table and lead details) follows
directly and was built in the same session; see `PHASE_3.md`.
