# Phase 1 report — Foundation, design system & app shell

_Date: 23 Dec 2026 · Status: **Completed · Not Yet Tested** (see "Test status")_

This follows the 12-point report the master prompt (§19) asks for at the end of
every milestone.

## 1. What was implemented

- **One-command local stack** (`docker-compose.yml`, `Makefile`): PostgreSQL 16,
  Redis 7, Mailpit, the FastAPI API, a Celery worker and Celery Beat.
- **Backend foundation** (FastAPI, Python 3.12): typed settings from environment
  variables, database session, JSON logs with request IDs, one error format for
  every error, CORS, two health endpoints, Celery app with two queues and a test
  task, Alembic with a baseline migration, a Dockerfile, 14 unit tests and 2
  integration tests.
- **Frontend foundation** (Next.js, TypeScript, Tailwind v4): design tokens from
  your Main board, a component kit, the app shell from your Shell board, a
  System status page that proves browser → frontend → API → database work, a
  living design-system page, honest placeholder pages for the 8 product
  sections, and 4 test files.
- **CI** on GitHub Actions: lint, type check, security lint, migrations up/down,
  unit tests, production build.
- **Docs**: README, ARCHITECTURE, LEARNING_GUIDE, this report, progress file.

## 2. Why it was built this way

| Choice | Reason |
|---|---|
| Health endpoints first | The simplest real feature that touches every layer: if System status is green, the foundations work. |
| Next.js forwards `/api` to FastAPI | The browser sees one website: login cookies (Phase 2) just work, no CORS issues. |
| Frontend on the Mac, backend in Docker | Instant reload while you design; the backend is identical on every machine and in CI. |
| Tokens in `globals.css` | Your board's colours, radii and type scale live in one place. |
| No buttons that do nothing | Master prompt §12. Search, New, notifications and the user menu appear when they work. |
| Placeholder pages say which phase builds them | Honest status instead of fake data. |

## 3. Files created

```
relay/
├─ docker-compose.yml  .env.example  README.md
├─ to-install/{Makefile.txt, ci.yml.txt}   ← you move these into place (see below)
├─ backend/
│  ├─ pyproject.toml  Dockerfile  .dockerignore  alembic.ini  README.md
│  ├─ app/main.py  app/api/router.py  app/api/routes/health.py
│  ├─ app/core/{config,database,logging,errors}.py
│  ├─ app/schemas/health.py  app/services/health_service.py
│  ├─ app/workers/{celery_app,tasks}.py
│  ├─ app/{models,ai,workflows,integrations}/  (package docstrings only)
│  ├─ migrations/{env.py,script.py.mako,versions/20261223_0001_baseline.py}
│  └─ tests/{conftest,test_health,test_errors_and_middleware,test_config,test_integration_services}.py
├─ frontend/
│  ├─ package.json  tsconfig.json  next.config.ts  postcss.config.mjs
│  ├─ eslint.config.mjs  vitest.config.ts
│  └─ src/
│     ├─ app/{layout,page,providers,not-found}.tsx  globals.css  icon.svg
│     ├─ app/(app)/layout.tsx + system-status, dev/design-system,
│     │  dashboard, pipeline, leads, inbox, calendar, automations, ai-agent, settings
│     ├─ components/ui/{button,badge,form-controls,toggles,avatar,overlays,surfaces,toaster}.tsx
│     ├─ components/layout/{app-shell,sidebar,app-header,page-header,nav-items,relay-logo}
│     ├─ components/shared/{empty-state,planned-page}.tsx
│     ├─ components/system/{health-panel,design-system-showcase}.tsx
│     ├─ services/{api,health}.ts  hooks/use-health-report.ts
│     ├─ lib/{utils,format}.ts  types/health.ts  test/setup.ts
│     └─ *.test.ts(x) — 4 test files
└─ docs/{ARCHITECTURE,LEARNING_GUIDE,IMPLEMENTATION_PROGRESS}.md  docs/phases/PHASE_1.md
```

## 4. How frontend, backend and database interact

`/system-status` → `useHealthReport()` (TanStack Query, refresh every 15 s) →
`getHealthReport()` → `fetch("/api/v1/health/dependencies")` → Next.js rewrite →
FastAPI `routes/health.py` → `services/health_service.py` runs 5 checks in
parallel (PostgreSQL `SELECT 1`, Redis `PING`, Celery worker ping through Redis,
Ollama `/api/version`, Mailpit SMTP `NOOP`) → JSON report → the page lists each
service as Running/Offline with timing.

## 5. APIs

| Method | Path | Response |
|---|---|---|
| GET | `/api/v1/health` | `{status, app, version, environment}` |
| GET | `/api/v1/health/dependencies` | `{status: ok/degraded/down, checked_at, version, dependencies[]}`; HTTP 503 when a required service is down |
| GET | `/api/v1/docs` | Interactive API documentation (Swagger UI) |
| GET | `/api/v1/openapi.json` | Machine-readable API description (used to generate frontend types from Phase 2) |

## 6. Database relationships

None yet: Phase 1 creates only Alembic's `alembic_version` table. The first
tables (organizations, users, memberships, roles, sessions, invitations, audit
logs) arrive in Phase 2. The naming convention for keys and indexes is already
set in `core/database.py`.

## 7. Libraries introduced

| Library | What it does in Relay |
|---|---|
| FastAPI, Uvicorn | Web framework and the server that runs it |
| Pydantic, pydantic-settings | Validates data and settings |
| SQLAlchemy 2, psycopg 3 | Talks to PostgreSQL |
| Alembic | Database migrations |
| Celery, redis-py | Background jobs through Redis |
| httpx | HTTP client (checks Ollama; later calls it) |
| Pytest, Ruff, mypy, Bandit, pip-audit | Tests, lint/format, types, security |
| Next.js, React | Frontend framework |
| Tailwind CSS v4 | Styling with design tokens |
| Radix UI (`radix-ui`) | Accessible menus, dialogs, tabs, tooltips, checkbox, switch |
| class-variance-authority, clsx, tailwind-merge | Component variants and class merging |
| TanStack Query | Fetching, caching and refreshing API data |
| sonner | Toast notifications |
| lucide-react | The outline icon set from the board |
| Vitest, Testing Library, jsdom | Frontend tests |
| openapi-typescript | Generates API types from the backend (Phase 2) |

## 8. Test status (honest)

Claude's sandboxes have no network access, so nothing could be installed. What
was actually checked:

| Check | Result |
|---|---|
| Ruff lint + format on all backend files | **Passed** |
| Python compiles every backend file | **Passed** |
| TypeScript parser on all 46 frontend TS/TSX files | **Passed** (0 syntax errors) |
| PKR formatting + API error handling, run with Node | **Passed** (12/12) |
| docker-compose.yml and ci.yml are valid YAML | **Passed** |
| `make help` runs | **Passed** |
| Backend Pytest (14 unit + 2 integration) | **Not yet run** |
| Frontend Vitest, ESLint, tsc, `next build` | **Not yet run** |
| Docker stack starts; System status shows green | **Not yet run** |
| Visual comparison with Main and Shell boards | **Not yet done** |

## 9. Your test checklist (after Phase 0)

0. Move two protected files into place (your Claude app doesn't let Claude
   write files that can run commands): follow `to-install/README.md`
   (four short Terminal lines).
1. In Terminal:
   ```bash
   cd "/Users/dev/Public/Relay project/relay"
   make check-env          # 0 FAIL
   make setup              # creates .env, installs packages, writes uv.lock
   make up                 # first build takes several minutes
   make ps                 # backend should become "healthy"
   make web                # leave this running
   ```
2. Open http://localhost:3000 → **System status**: PostgreSQL, Redis, Celery
   worker and Mailpit **Running** (Ollama Running if the app is open).
3. See a failure handled: run `docker compose stop mailpit`, click
   **Check again** → overall status "degraded", Mailpit Offline with a clear
   message. Then `docker compose start mailpit` and check again.
4. Open http://localhost:3000/dev/design-system next to
   `design/boards/Main.dc.html`; note any visual differences.
5. Collapse/expand the sidebar; hover icons in collapsed mode for tooltips.
6. In a second Terminal: `make test`, `make lint`, `make typecheck`. Paste any
   errors to Claude.
7. Open http://localhost:8000/api/v1/docs and try `GET /api/v1/health`.
8. Put the project on GitHub (first commit):
   ```bash
   cd "/Users/dev/Public/Relay project/relay"
   git init -b main
   git add .
   git status              # check: no .env, no node_modules, no env-report.txt
   git commit -m "Phase 0–1: project setup and foundation"
   git remote add origin https://github.com/YOUR-USERNAME/relay.git
   git push -u origin main
   ```
   Then open the repository's **Actions** tab: CI should go green. (If it fails,
   paste the log to Claude.)

## 10. Documentation updated

README, ARCHITECTURE (new), LEARNING_GUIDE (new, Phase 1 concepts),
IMPLEMENTATION_PROGRESS, this report.

## 11. Remaining work

- Run and fix everything in section 8 that is "not yet run".
- Phase 0 tasks on your Mac and decisions D1–D12.

## 12. Next milestone

**Phase 2 — Authentication, organizations, roles & team.** It needs decisions
D1 (sessions), D2 (custom roles timing) and D3 (Sales Manager scope). It can be
written before Phase 1 is tested, but it is safer to confirm Phase 1 runs first,
so that any version or setup issue is fixed once rather than in two phases.
