# Relay — AI Sales & Customer Engagement Platform

Relay is a multi-company CRM for real estate agencies and service businesses. It
captures website inquiries, **qualifies leads with a local AI model**, runs a
drag-and-drop sales pipeline, drafts customer replies with AI that **a person
must approve before anything is sent**, books meetings without double-booking,
and automates follow-ups with a visual workflow builder.

Everything runs on one laptop, for free: no cloud AI, no paid services, and no
email leaves the machine during development (Mailpit catches it).

> Portfolio project. Status of every phase: [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md).
> A 10-minute walkthrough: [`docs/DEMO_GUIDE.md`](docs/DEMO_GUIDE.md).

## What it does

| Area | Highlights |
|---|---|
| **Lead capture** | Public inquiry form per company; deduplication by email/phone that holds under concurrent submissions (advisory locks + a unique index); every inquiry kept as received; CSV import with column matching, preview and a background job |
| **AI qualification** | Local Ollama model returns validated JSON (score, priority, summary, missing info); scoring rules stay in code; low-confidence results go to human review; a rule-based provider for machines without the model |
| **Pipeline** | Kanban board with keyboard-accessible drag and drop, optimistic concurrency (no lost updates), won/lost reasons |
| **Inbox & AI drafts** | Conversations per lead; AI reply drafts, sentiment and summaries; approval flow; idempotent sending (an email is never sent twice) |
| **Calendar** | Meetings with working hours, conflict detection, reminders, `.ics` export |
| **Automations** | Visual builder (triggers, conditions, AI steps, approvals, waits); versioned workflows; retries with back-off; loop protection; test runs |
| **Dashboard** | KPIs vs previous period, 12-week chart, pipeline value, sources, "next steps", automation health; CSV export; per-person layout |
| **Team & security** | Organizations isolated with row-level security in PostgreSQL; Owner/Admin/Manager/Agent plus custom roles; invitations; audit log; email verification; session management |

## Architecture

```
Browser ──► Next.js (React, TypeScript) ──/api──► FastAPI ──► PostgreSQL 16 (RLS)
                                                    │
                                     outbox events  ▼
                                   Redis ◄── Celery workers + Beat ──► Ollama (local AI)
                                                    └──► Mailpit (SMTP, dev)
```

- **Multi-tenancy, two layers:** every query filters by organization, and
  PostgreSQL row-level security (`FORCE RLS`, a non-owner app role) refuses
  anything else, even if a query forgets.
- **Reliable background work:** an outbox table + dispatcher, idempotency keys,
  `FOR UPDATE SKIP LOCKED`, resumable jobs and a stale-task sweeper.
- **AI is an assistant, not an authority:** outputs are schema-validated,
  scores are computed by code, and emails need human approval.

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) ·
[`docs/SECURITY.md`](docs/SECURITY.md) · [`docs/DATABASE.md`](docs/DATABASE.md) ·
[`docs/API.md`](docs/API.md) · [`docs/AI_INTEGRATION.md`](docs/AI_INTEGRATION.md) ·
[`docs/WORKFLOW_ENGINE.md`](docs/WORKFLOW_ENGINE.md)

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Radix UI, TanStack Query, dnd-kit; charts and the workflow canvas are hand-built SVG |
| Backend | Python 3.12, FastAPI, Pydantic 2, SQLAlchemy 2, Alembic (SQL migrations) |
| Data & jobs | PostgreSQL 16, Redis, Celery + Beat |
| AI | Ollama (`llama3.2:3b` by default), behind a provider adapter |
| Email (dev) | Mailpit |
| Quality | Pytest (API, RLS, migrations, a generated permission matrix), Vitest, Playwright + axe, Ruff, mypy, ESLint, Bandit, pip-audit, GitHub Actions |

## Run it

Needs macOS (or Linux), Docker Desktop, Node.js 22, uv, and the Ollama app for
live AI. Setup notes: [`docs/PHASE_0_SETUP.md`](docs/PHASE_0_SETUP.md);
`make check-env` checks your machine (read-only).

```bash
make setup     # first time: .env, frontend packages, backend lock file
make up        # PostgreSQL, Redis, Mailpit, API, workers, Beat (Docker)
make seed      # optional, on an empty database: demo companies, team, 60 leads, history
make web       # frontend on http://localhost:3000
```

| URL | What |
|---|---|
| http://localhost:3000 | Relay |
| http://localhost:3000/f/skyline-realty | A public inquiry form (after `make seed`) |
| http://localhost:8000/api/v1/docs | Interactive API docs |
| http://localhost:8025 | Mailpit (every email Relay "sends") |

`make down` stops everything (data kept); `make reset` deletes local data
(asks first); `make help` lists all commands.

## Tests

```bash
make test        # backend (Pytest in Docker, real PostgreSQL) + frontend (Vitest)
make e2e         # browser journeys + accessibility checks (Playwright; needs `make up`)
make perf        # response times with 5,000 leads, in a throw-away organization
make lint        # Ruff + ESLint
make typecheck   # mypy + tsc
make security    # Bandit, pip-audit, npm audit
```

The backend suite covers, among others: row-level security isolation,
concurrent duplicate submissions, workflow retries that never send an email
twice, dashboard numbers on a fixed dataset, every endpoint × every role
(403/401), and every migration down and up again.

## Troubleshooting

| Problem | Fix |
|---|---|
| "Can't reach the Relay API" | `make up`, wait ~30 s, `make ps` (backend "healthy"), `make logs-backend` |
| Banner: background worker offline | `make logs-worker`, then `make restart` |
| Banner: local AI not reachable | Open the Ollama app; AI tasks wait and retry meanwhile |
| Port already in use | `make check-env` shows which program; stop it or change the port in `docker-compose.yml` |
| Mac slow | Docker Desktop → Resources → Memory 5 GB |

## Project documents

| File | Contents |
|---|---|
| `docs/DEMO_GUIDE.md` | The demo, step by step |
| `docs/IMPLEMENTATION_PROGRESS.md` | What is done and how it was tested |
| `docs/phases/PHASE_*.md` | One report per phase |
| `docs/LEARNING_GUIDE.md` | Concepts explained with Relay's own code |
| `docs/RELAY_IMPLEMENTATION_PLAN.md`, `docs/DECISIONS.md` | The plan and the decisions behind it |
