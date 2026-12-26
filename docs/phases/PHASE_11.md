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

## Part 2 (next)

- Playwright end-to-end journey + failure scenarios, with `axe` accessibility
  checks (needs installing Playwright and one browser: asked first).
- Performance: 5,000 leads, query plans, bundle size.
- Docker review (healthchecks, restart policies, `.env.example`).
- README for employers, final docs, DEMO_GUIDE rehearsal.
