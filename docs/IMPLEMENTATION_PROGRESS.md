# Relay — Implementation Progress

Statuses: **Completed · In Progress · Pending · Blocked · Tested · Not Yet Tested**
Full plan: [`RELAY_IMPLEMENTATION_PLAN.md`](RELAY_IMPLEMENTATION_PLAN.md)

_Last updated: 2026-12-26_

## Phases

| Phase | Name | Status | Notes |
|---|---|---|---|
| 0 | Mac setup & decisions | **Completed** | `make check-env`: 24 PASS / 0 FAIL on your Mac; D1–D12 kept |
| 1 | Foundation, design system, app shell | **Completed · Not Yet Tested** | All code written and statically checked; full install/build/test needs your Mac (Phase 0) or GitHub CI |
| 2 | Auth, organizations, roles, team | **Completed · Partly tested** | Migration + row-level security verified on PostgreSQL 16; app tests written, not run. D1–D3 defaults applied |
| 3 | Lead capture, deduplication, leads | **Completed · Partly tested** | Migration, RLS, concurrency pattern verified on PostgreSQL 16; app tests written, not run. D7, D9, D12 defaults applied |
| 4 | CRM pipeline | **Completed · Tested** | `make test` green on your Mac (115 backend, 62 frontend). See phases/PHASE_4.md |
| 5 | Background jobs + AI qualification | **Completed · Partly tested** | Unit tests pass; DB tests + benchmark + live Ollama check on your Mac. See phases/PHASE_5.md, AI_INTEGRATION.md |
| 6 | Inbox, AI drafting, approval, Mailpit | **Completed · Partly tested** | Unit tests pass; DB tests + browser/Mailpit check on your Mac. See phases/PHASE_6.md |
| 7 | Calendar & meetings | **Completed · Tested** | `make test` green on your Mac (178 backend, 72 frontend); browser checks done. See phases/PHASE_7.md |
| 8 | Workflow engine & builder | **Completed · Tested** | `make test` green on your Mac; failure → retry → one email demo done. See phases/PHASE_8.md, WORKFLOW_ENGINE.md |
| 9 | AI Agent, dashboard, settings, notifications | **Completed · Tested** | Browser checks done on your Mac; the 2 failing tests were fixed (digest now names the lead; test used POST instead of PATCH). See phases/PHASE_9.md |
| 10 | Remaining features (CSV import, ⌘K, …) | **Completed · Tested** | `make test` and browser checks done on your Mac. See phases/PHASE_10.md |
| 11 | Quality, security, responsive, docs, demo | **In Progress (part 1 of 2 done)** | Part 1: security review, email verification, migration test, demo seed, phones. Part 2: Playwright + accessibility, performance, Docker review, README. See phases/PHASE_11.md |
| 12 | Optional hosted demo | Pending | |

## Phase 0 checklist

| Item | Who | Status |
|---|---|---|
| Create `relay/` project folder, move design boards in | Claude | Completed |
| `.gitignore`, `.editorconfig`, `README.md` | Claude | Completed |
| `scripts/check_env.sh` (read-only) | Claude | Completed · Tested in Claude's Linux sandbox, not yet on your Mac |
| `docs/PHASE_0_SETUP.md`, `docs/DECISIONS.md` | Claude | Completed |
| macOS 15+, 40 GB free, git, Docker (5 GB/4 CPU), Ollama + 3 models, Node 22, uv | You | Pending |
| Public GitHub repo `relay` | You | Pending |
| `make check-env` → 0 FAIL | You | Pending |
| Decisions D1–D12 confirmed | You | Pending |

## Phase 1 checklist

| Item | Status | How it was checked |
|---|---|---|
| Repository layout (backend, frontend, docs, scripts, design) | Completed | — |
| Docker Compose: PostgreSQL, Redis, Mailpit, API, worker, Beat | Completed · Not Yet Tested | YAML validated |
| Makefile (setup, up, web, test, lint, typecheck, security, migrate, reset…) | Completed · Not Yet Tested · **you move it into place** (`to-install/`) | `make help` runs |
| `.env.example` documented | Completed | — |
| Backend: settings, DB session, JSON logging + request IDs, standard errors | Completed · Not Yet Tested | Ruff lint + format clean, Python compiles |
| Backend: `/api/v1/health`, `/api/v1/health/dependencies` | Completed · Not Yet Tested | Ruff clean; 14 Pytest tests written |
| Celery app (queues `default`, `ai`) + `system.ping` task | Completed · Not Yet Tested | Ruff clean |
| Alembic configured + baseline migration 0001 | Completed · Not Yet Tested | Ruff clean |
| Backend Dockerfile (Python 3.12, uv, non-root user) | Completed · Not Yet Tested | — |
| Frontend: Next.js, TypeScript, Tailwind v4 tokens from Main board | Completed · Not Yet Tested | All 46 TS/TSX files parse without syntax errors |
| UI kit: Button, Badge, ScoreBadge, inputs, select, checkbox, switch, avatar, tabs, segmented, tooltip, menu, dialog, drawer, card, skeleton, toasts | Completed · Not Yet Tested | Syntax check |
| App shell: navy sidebar 240/72 px with tooltips, header with breadcrumb | Completed · Not Yet Tested | Syntax check |
| System status page (FE → BE → DB proof) | Completed · Not Yet Tested | Syntax check; 4 Vitest tests written |
| Design system page `/dev/design-system` | Completed · Not Yet Tested | Syntax check |
| Placeholder pages for the 8 product sections (say which phase builds them) | Completed | — |
| `lib/format.ts` (PKR lakh/crore) and `services/api.ts` (errors) | Completed · **Tested** | Run with Node in Claude's sandbox: 12/12 checks passed |
| GitHub Actions CI (backend + frontend) | Completed · Not Yet Tested · **you move it into place** (`to-install/`) | YAML validated |
| Docs: README, ARCHITECTURE, LEARNING_GUIDE, PHASE_1 report | Completed | — |

## Phase 2 checklist

| Item | Status | How it was checked |
|---|---|---|
| Migration 0002 (orgs, users, roles, memberships, invitations, sessions, resets, audit, `relay_app`, RLS) | Completed · **Tested** | Applied, rolled back and re-applied on PostgreSQL 16.15 in Claude's sandbox |
| Row-level security as `relay_app` (isolation, refused cross-org insert, no edits of roles/audit) | Completed · **Tested** | Same database, direct SQL |
| Sign-up, sign-in (remember me), sign-out, sessions, CSRF, lockout | Completed · Not Yet Tested | Ruff clean; 16 Pytest tests written |
| Forgot/reset/change password, signed-in devices | Completed · Not Yet Tested | Pytest written |
| Organizations: switcher, create, settings | Completed · Not Yet Tested | Pytest written |
| Team: invite (Mailpit), accept, resend, revoke, roles, deactivate, seats | Completed · Not Yet Tested | 8 Pytest tests written |
| Roles matrix (read-only) | Completed · Not Yet Tested | Pytest written |
| Tenant isolation tests (API + SQL) | Completed · Not Yet Tested | 2 Pytest tests written |
| Frontend: Login, Signup, Forgot/Reset, Invite, sign-in gate, proxy | Completed · Not Yet Tested | Syntax + stand-in type check; Vitest written |
| Frontend: Settings → Organization, Team, Roles, Profile; org switcher; user card | Completed · Not Yet Tested | Syntax + stand-in type check |
| Password rules, dates, safe redirects, device names | Completed · **Tested** | Run with Node: 26/26 |
| Docs: SECURITY.md, DATABASE.md, PHASE_2.md | Completed | — |

## Phase 3 checklist

| Item | Status | How it was checked |
|---|---|---|
| Migration 0003 (pipelines, leads, inquiries, activities, notes, events, notifications, forms, counters, RLS) | Completed · **Tested** | Up/down/up on PostgreSQL 16.15, back-fill checked |
| Dedup concurrency pattern (advisory lock + unique index) | Completed · **Tested** | 10 parallel sessions → 1 lead, 10 inquiries |
| Append-only inquiries/activities | Completed · **Tested** | Refused as `relay_app`; FK cascade still works |
| Normalization (phone, email, budget, prefixes) | Completed · Partly tested | Budget/prefix run in Python; phone needs `phonenumbers` (Pytest written) |
| Public form API (honeypot, rate limits, idempotency, references) | Completed · Not Yet Tested | Pytest written |
| Leads API (views, filters, search, sort, pages, counts, export, bulk, stages, notes, delete) | Completed · Not Yet Tested | 16 Pytest tests written |
| Agent scope and tenant isolation for leads | Completed · Not Yet Tested | Pytest written |
| Frontend: inquiry form, Leads page, Add/Edit drawer, Lead details, New menu | Completed · Not Yet Tested | Syntax + stand-in type check; Vitest written |
| URL filters and pagination helpers | Completed · **Tested** | Run with Node |
| Docs: API.md, DATABASE.md, LEARNING_GUIDE.md, PHASE_3.md | Completed | — |

## Decisions applied with their recommended defaults

D1 sessions in cookies · D2 four fixed roles (custom roles Phase 9) · D3 Sales
Managers see all leads · D4 company name as text · D7 six stages, Won/Lost
terminal · D9 agents move their own leads, Lost needs a reason · D10 Skyline
Realty in examples · D12 deal value defaults to budget. Say if you want any
changed; the others (D5, D6, D8, D11) matter from Phase 5 on.

## Known limitations

- **No package downloads in Claude's sandboxes** (network off for this account).
  So Phase 1 could not be installed, built or run here. First run happens on
  your Mac (`make setup && make up && make web && make test`) or in GitHub CI.
- Package versions in `frontend/package.json` and `backend/pyproject.toml` are
  ranges chosen without checking the registries. If `npm install` or `uv lock`
  rejects one, it needs a one-line change.
- Your Claude app blocks remote writes of files that can run commands, so
  `Makefile` and `.github/workflows/ci.yml` are delivered as `.txt` files in
  `to-install/` for you to move into place.
- `git init` and the first commit happen from your Mac's Terminal (see
  `docs/phases/PHASE_1.md`).
- Search (⌘K) and notifications are not in the shell yet; the New menu has only
  New Lead. Each item appears in the phase where it works.
- Nothing from Phases 1–3 has run on a real Mac yet. Expect a short round of
  fixes after the first `make setup && make up && make test`.

## Important technical decisions

See [`DECISIONS.md`](DECISIONS.md) and section 8 of [`ARCHITECTURE.md`](ARCHITECTURE.md).
