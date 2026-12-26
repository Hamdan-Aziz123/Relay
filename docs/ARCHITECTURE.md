# Relay — Architecture

_Status: Phase 1 (foundation). This document grows with every phase._

## 1. The big picture

Relay is a **modular monolith**: one backend application, organized into clear
modules, instead of many small services. It is simpler to build, test, run on
one laptop and host for free, and modules can still be split later if needed.

```
 Your browser
     │  http://localhost:3000
     ▼
 ┌──────────────────────────┐        runs on your Mac (npm run dev)
 │ Next.js frontend         │  pages, components, TanStack Query
 │  /api/* is forwarded ────┼──┐
 └──────────────────────────┘  │
                               ▼  http://localhost:8000/api/v1
 ┌──────────────────────────────────────────────────────────── Docker ──┐
 │ FastAPI backend ──────► PostgreSQL   (all business data)             │
 │      │                                                               │
 │      └── jobs ───────► Redis ───────► Celery worker ──► (results     │
 │                          ▲                 │              saved in   │
 │          Celery Beat ────┘ (schedules)     │              PostgreSQL)│
 │                                            ├──► Mailpit (test email) │
 └────────────────────────────────────────────┼─────────────────────────┘
                                              ▼
                               Ollama on your Mac (local AI, Phase 5)
```

| Part | Technology | Where it runs | Port |
|---|---|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind, shadcn-style components | Your Mac (`make web`) | 3000 |
| API | FastAPI (Python 3.12) | Docker `backend` | 8000 |
| Database | PostgreSQL 16 | Docker `postgres` | 5432 |
| Job mailbox | Redis 7 | Docker `redis` | 6379 |
| Background worker | Celery | Docker `worker` | — |
| Scheduler | Celery Beat | Docker `beat` | — |
| Test email | Mailpit | Docker `mailpit` | 1025 (SMTP), 8025 (web) |
| Local AI | Ollama | Your Mac (the app) | 11434 |

All Docker ports are bound to `127.0.0.1`, so other computers on your network
can't reach them.

## 2. How the frontend talks to the backend

1. A page calls a **service function**, e.g. `getHealthReport()` in
   `frontend/src/services/health.ts`.
2. It uses `apiRequest()` (`services/api.ts`), which calls `/api/v1/...` on the
   **same origin** as the page.
3. Next.js forwards (rewrites) `/api/*` to FastAPI (`next.config.ts`). The
   browser never talks to port 8000 directly, so the login cookie (Phase 2) is
   an ordinary first-party cookie and there are no CORS problems.
4. FastAPI handles the request and returns JSON.
5. **TanStack Query** (`hooks/use-health-report.ts`) caches the result, shows
   loading and error states, and refreshes it.

Every error from the API has one shape, which `apiRequest` turns into an
`ApiError`:

```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Some fields are invalid.",
             "fields": { "email": "..." }, "request_id": "a1b2c3d4e5f6" } }
```

## 3. Backend structure

```
backend/app/
├─ main.py            builds the app: request-ID middleware, CORS, errors, routes
├─ api/router.py      mounts every route module under /api/v1
├─ api/routes/        HTTP only (health.py now; auth, leads, … later)
├─ services/          business logic (health_service.py now)
├─ schemas/           Pydantic request/response models (the API contract)
├─ models/            SQLAlchemy tables (from Phase 2)
├─ core/              config, database, logging, errors
├─ workers/           Celery app + tasks (system.ping now)
├─ ai/  workflows/  integrations/    filled in Phases 5–8
└─ migrations/        Alembic (0001 baseline now)
```

**Rule:** routes stay thin (read input → call a service → return a schema).
Business rules live in services, never in routes or React components.

## 4. Requests, IDs and logs

- Every request gets an ID (`X-Request-ID` header). A safe ID sent by the
  caller is reused; otherwise a new 12-character one is created.
- Every log line is one JSON object and includes the request ID.
- Unexpected errors are logged in full on the server; the browser only gets
  `INTERNAL_ERROR` and the request ID (no stack traces or secrets).

## 5. Health checks

| Endpoint | Purpose |
|---|---|
| `GET /api/v1/health` | Is the API process alive? Fast, no database call. Used by Docker. |
| `GET /api/v1/health/dependencies` | Can the API reach PostgreSQL, Redis, a Celery worker, Ollama and Mailpit? |

Overall status: **down** if a required service (PostgreSQL, Redis) is
unreachable (HTTP 503); **degraded** if an optional one is (worker, Ollama,
Mailpit); otherwise **ok**. Checks run in parallel with a 2-second timeout each.
The frontend shows this at **/system-status**.

## 6. Background jobs (prepared in Phase 1)

- Celery uses Redis as the broker (mailbox).
- Two queues: `default` (emails, workflow steps) and `ai` (AI tasks, one at a
  time because they use the whole CPU).
- `task_acks_late=True`: a job is removed from the queue only after it
  finishes, so a crash means it is delivered again. Therefore every task must
  be **idempotent** (safe to run twice).
- Job results that matter are saved in PostgreSQL by our own code, not in Redis.

## 7. Frontend structure and design system

```
frontend/src/
├─ app/                 routes (App Router)
│  ├─ (app)/            pages with the sidebar + header
│  │  ├─ system-status/ Phase 1 proof page
│  │  ├─ dev/design-system/  living copy of the Main design board
│  │  └─ dashboard, leads, …  honest "built in Phase N" placeholders
│  ├─ layout.tsx        Inter font, providers
│  └─ globals.css       design tokens (colours, radii, shadows, type scale)
├─ components/ui/       Button, Badge, form controls, overlays, …
├─ components/layout/   sidebar, header, page header
├─ services/            API calls        hooks/  data hooks
├─ lib/                 helpers (PKR formatting, class merging)
└─ types/               API types (generated from OpenAPI from Phase 2)
```

Design tokens come from `design/boards/Main.dc.html` and live in
`frontend/src/app/globals.css`. Components use token classes (`bg-primary`,
`text-ink-muted`, `rounded-card`), never raw hex values, so the look stays
consistent.

## 8. Decisions recorded in Phase 1

| Decision | Why |
|---|---|
| Next.js proxies `/api` to FastAPI | Same-origin cookies, no CORS, one URL for the browser |
| Frontend runs natively, backend in Docker | Fast hot-reload on the Mac; identical backend everywhere |
| Ollama runs natively, not in Docker | Docker on macOS has a fixed RAM allowance and no GPU; avoids double RAM reservation |
| psycopg 3 driver | Current PostgreSQL driver for Python; works with SQLAlchemy 2 |
| uv for Python | Fast, installs Python 3.12 per project, no Homebrew |
| Hand-written shadcn-style components | The shadcn CLI needs network access during setup; the components follow the same open-source patterns (Radix + Tailwind + cva) |
| Native `<select>` for simple dropdowns | Accessible and keyboard-friendly with no extra code |
| No placeholder buttons | Features appear in the shell only when they work (master prompt §12) |


## 9. Adapters and the human in the loop (Phase 6)

Relay talks to outside services through small **adapters**: one interface, one
class per provider. Business code never knows which one is used.

| Interface | Implementations | Chosen by |
|---|---|---|
| `AIProvider` (`app/ai/client.py`) | `OllamaProvider`, `RuleBasedProvider` | AI Agent → Model Settings |
| `EmailSender` (`app/integrations/email/base.py`) | `SmtpSender` (Mailpit locally), `MemorySender` (tests) | `EMAIL_BACKEND` |

Adding Gmail, SendGrid or an IMAP inbox later means adding a class, not changing
the inbox code.

**Why the AI never sends email:** an AI draft is only text in `email_drafts`. To
leave Relay it must be submitted, approved by a person allowed to approve (the
approval row records who, when and which version), and then sent by the worker,
which checks that approval again and uses a unique idempotency key so a retry
can never send twice.

## 10. Calendar (Phase 7)

- **Relay's own calendar** is the only active provider. `app/integrations/calendar/base.py`
  lists Google and Outlook as "Coming later" so the adapter shape is ready.
- **Two layers of conflict protection.** `calendar_service` checks for overlaps first
  (to give a friendly message and a suggested free time). The database
  exclusion constraint is the final guard for races; its error is turned into the
  same friendly 409.
- **Time zones.** The database stores UTC. Working hours are checked in the
  organization's time zone (`Asia/Karachi` by default). The browser draws the
  calendar in that same zone (`lib/tz.ts`), not the laptop's zone.
- **Reminders.** Rows in `meeting_reminders`; Celery Beat runs
  `calendar.send_reminders` every 60 s. Due rows are locked and marked sent in the
  same transaction, so a reminder is never sent twice.
- **Customer emails** (confirmation / new time / cancelled / reminder) use fixed
  templates, not AI, and go out after the database commit through the email
  adapter (Mailpit in development).
- **.ics** files are built by hand (RFC 5545) in `integrations/calendar/ics.py`.

## 11. Workflow engine (Phase 8)

Outbox events → dispatcher → `engine.on_event` → runs and steps in PostgreSQL →
Celery `workflows.execute_step` jobs on the default queue. Celery Beat adds
`workflows.tick` (every 15 s: due retries, waits, lost jobs) and
`workflows.run_schedules` (every minute). Each step runs in one transaction with
a row lock, so jobs may be delivered twice without harm. Full details:
[WORKFLOW_ENGINE.md](WORKFLOW_ENGINE.md).

Decision recorded: the builder canvas is plain HTML + SVG instead of React Flow.
It needs no new dependency (nothing to install on your Mac), and the graphs here
are small (≤ 40 steps). React Flow can replace it later if zoom/minimap are needed.

## 12. Dashboard, notifications, custom roles (Phase 9)

- **Dashboard**: one service (`dashboard_service.py`) runs a handful of SQL
  aggregates (`count(*) FILTER (WHERE …)`, `date_trunc('week', …)` in the
  organization's time zone). Results are cached 30 s in Redis per person and
  period; if Redis is down the numbers are simply computed every time.
- **Charts** are plain SVG components (no chart library to install).
- **Notifications**: created by `event_service.notify` everywhere in the app;
  the bell polls the unread count every 30 s. Celery Beat runs
  `notifications.send_digests` every 15 minutes; each person gets at most one
  summary email per day after 09:00.
- **Custom roles**: `permissions_for_role(role)` returns the code table for
  system roles and the cleaned stored map for custom roles. Every existing
  permission check works unchanged.
- **Images** (logo, profile photo) are stored in PostgreSQL (`media`), so no
  Docker volume or file service is needed. Decision: fine for small images
  (≤ 512 KB); a file store can replace it later behind `media_service`.

## 13. Import, next steps and search (Phase 10)

- **CSV import** = upload → map columns → preview → import job → report. The
  preview runs every row through the same checks as the import, with two batch
  queries for existing leads, so the numbers you see are the numbers you get.
  The job (`leads.import`, Celery) saves each row through
  `deduplication_service.capture` inside a savepoint and commits progress every
  25 rows; the stale-task sweep restarts an import whose worker died, from the
  last saved row. Imports add `bulk_import` to the outbox events; the AI
  dispatcher and the workflow engine skip those events unless the importer
  opted in.
- **Next steps** are plain rules in `next_action_service.py` (duplicate → AI
  review → customer waiting → overdue follow-up → no owner → never contacted →
  follow-up today → quiet 7 days → the AI's own suggestion). Read-only; two
  batch queries per page of leads.
- **⌘K** calls `GET /search`, which reuses each page's own visibility filters.
  Pages and "Create" actions are filtered in the browser by permission.
- **Shortcuts**: ⌘K/Ctrl+K search, L new lead, M new meeting, W new automation,
  N opens the New menu (ignored while typing or when a dialog is open).
