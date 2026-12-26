# Phase 11 — Quality, security, responsive, documentation & demo

Phase 11 is done in two parts so each can be checked on your Mac.

## Part 1 (2026-12-26) — Completed · Partly tested

**Security review**
- Generated permission matrix test: every endpoint × every role (incl. a
  one-permission custom role) → 403; every non-public endpoint → 401 when signed
  out; the public list is reviewed in the test (`tests/test_security_matrix.py`).
- Security headers on the API and on every page (see SECURITY.md §7d).
- Request log masks invitation tokens (tested).
- Email verification at sign-up (migration 0011): email link, banner with "Send
  it again", `/verify-email` page. Existing accounts count as verified.
- `make security` already runs Bandit + pip-audit + npm audit (run it on your Mac).

**Migration review**
- `tests/test_migrations.py`: empty database → head, then every migration down,
  up and down again, then head again. The same chain was run in Claude's sandbox
  on PostgreSQL 16 (all 11 migrations: passed).

**Demo seed** (`make seed`, after `make reset` / on an empty database)
- Skyline Realty: 8 team members, 60 leads over 12 weeks (35 website inquiries,
  25 added by hand), AI qualifications (rule-based model, so no Ollama needed
  while seeding), 8 customer replies, 12 meetings, all 5 workflow templates
  (3 active), run history including **one failed run** to retry.
- Brightline Properties: a second organization with 5 leads (isolation demo).
- One shared password: set `DEMO_PASSWORD`, or a random one is printed once.
- Not created: 7 workflows (Relay ships 5 templates; the seed uses those).

**Phones and tablets**
- Under 768 px the sidebar becomes a drawer (menu button in the header); 768–1024
  px keeps the icon rail.
- Leads list shows cards on phones.
- Banners on every page: background worker offline, local AI unreachable,
  email not confirmed.

**Tests**

| Test | Where | Result |
|---|---|---|
| Migration chain down/up/down for all 11 migrations | PostgreSQL 16 in Claude's sandbox | Passed |
| Unit tests (Phase 8–10) | Sandbox | Passed |
| `test_security_matrix.py`, `test_migrations.py`, new tests in `test_auth_api.py` | Your Mac, `make test` | Not yet run |
| `make seed` on an empty database | Your Mac | Not yet run |
| Phone layout (browser at 390 px) | Your Mac | Not yet checked |

Part 1 was committed on your Mac after `make test` (fixes on the way: a real bug in the
email-confirmation link and making the matrix test independent of FastAPI
internals).

## Part 2 (2026-12-26) — Completed · Not yet run on your Mac

**Browser tests (Playwright) + accessibility (axe)** — `frontend/e2e/`, `make e2e`
- `auth.spec.ts`: sign up (with the email banner), sign out, sign in; wrong password.
- `leads.spec.ts`: public form inquiry twice → one lead; add a lead by hand and open it.
- `access.spec.ts`: another organization gets "Lead not found"; a Sales Agent
  sees no other leads and no team settings (invitation read from Mailpit).
- `search-import.spec.ts`: ⌘K finds and opens a lead; sample CSV import
  (preview 44 / 3 / 3, then the report from the real worker).
- `mobile.spec.ts` (390 px): menu drawer, lead cards.
- `accessibility.spec.ts`: axe (WCAG 2.1 A/AA) on 16 pages; serious or critical
  problems fail the test and are listed.
- Every test makes its own organization, so they don't depend on demo data.
- The deeper failure scenarios (AI down, invalid AI output, meeting conflicts,
  email outage → retry) are covered by the backend tests, which control time
  and fake the AI; the browser tests don't repeat them.

**Performance** — `make perf` (`backend/scripts/perf_check.py`)
- Throw-away organization with 5,000 leads + 2,000 timeline entries, timings
  of 10 common pages (median of 5, budget 300 ms) and the query plan of the leads
  list. The bulk insert was checked on PostgreSQL 16 in Claude's sandbox; the
  list query uses `ix_leads_org_created` (0.04 ms there).

**Docker review**
- Workers and Beat now wait until the API is healthy (migrations done) before
  starting. Restart policies, healthchecks (PostgreSQL, Redis, API) and
  127.0.0.1-only ports were already in place.
- `.env.example`: `DEMO_PASSWORD` and the advanced settings documented.
- Not changed: Mailpit stays on `:latest` (no network here to check a version tag).

**README** rewritten for someone reviewing the project.

**Tests**

| Test | Where | Result |
|---|---|---|
| Perf bulk insert SQL, list query plan | PostgreSQL 16 in Claude's sandbox | Passed |
| docker-compose.yml parses, workers depend on the API | Sandbox (YAML check) | Passed |
| `make e2e` (11 browser tests, 16 pages checked by axe) | Your Mac | Not yet run |
| `make perf` | Your Mac | Not yet run |
