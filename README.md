# Relay — AI Sales & Customer Engagement Platform

Relay helps real estate agencies, marketing agencies and service businesses
capture inquiries, qualify leads with a **local AI model**, manage a sales
pipeline, reply to customers with AI drafts that **a person approves**, book
meetings and automate follow-ups. Everything is free and runs on your own computer.

> **Status: Phases 1–3 written (foundation; sign-in, organizations & team;
> inquiry form, deduplication & leads). Not yet run on a Mac.**
> See [`docs/IMPLEMENTATION_PROGRESS.md`](docs/IMPLEMENTATION_PROGRESS.md).

## Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js, React, TypeScript, Tailwind CSS, shadcn-style components (Radix), TanStack Query, Recharts*, React Flow*, dnd-kit*, React Hook Form*, Zod* |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic, Alembic |
| Data | PostgreSQL 16 |
| Background jobs | Redis, Celery, Celery Beat |
| AI | Ollama with a small open model (Phase 5) |
| Email (dev) | Mailpit |
| Tooling | Docker Compose, uv, Pytest, Vitest, Playwright*, Ruff, mypy, ESLint, Bandit, GitHub Actions |

\* added in the phase that first needs it.

## Prerequisites

macOS 15+, Docker Desktop, Node.js 22, uv, Git, and (from Phase 5) Ollama.
Step-by-step instructions: [`docs/PHASE_0_SETUP.md`](docs/PHASE_0_SETUP.md).
Check your machine any time with `make check-env` (read-only).

## Run it

**First time only:** move the `Makefile` and the CI workflow into place as
described in [`to-install/README.md`](to-install/README.md) (Claude can't write
files that run commands into your folder).

```bash
cd "/Users/dev/Public/Relay project/relay"
make setup     # first time only: creates .env, installs frontend packages, locks backend packages
make up        # starts PostgreSQL, Redis, Mailpit, API, worker, Beat in Docker
make web       # starts the frontend (keep this Terminal open)
```

Open:

| URL | What |
|---|---|
| http://localhost:3000 | Relay: sign up or sign in |
| http://localhost:3000/f/your-org-slug | Your public inquiry form (link in Settings → Organization) |
| http://localhost:3000/system-status | System status (after sign-in, Developer section of the sidebar) |
| http://localhost:3000/dev/design-system | Living design system — compare with `design/boards/Main.dc.html` |
| http://localhost:8000/api/v1/docs | Interactive API documentation |
| http://localhost:8025 | Mailpit test inbox |

Stop with `make down` (data is kept). `make help` lists every command.

## Test

```bash
make test               # backend (Pytest, in Docker) + frontend (Vitest)
make test-integration   # backend tests against the running services
make lint               # Ruff + ESLint
make typecheck          # mypy + tsc
make security           # Bandit, pip-audit, npm audit
```

## Environment variables

See [`.env.example`](.env.example) — every variable is explained there.
`make setup` copies it to `.env` (ignored by git; never commit secrets).

## Troubleshooting

| Problem | Fix |
|---|---|
| System status says "Can't reach the Relay API" | Run `make up`, wait ~30 s, then `make ps` — `backend` should be "healthy". `make logs-backend` shows errors. |
| Port already in use | `make check-env` shows which program uses it; stop it or change the port in `docker-compose.yml`. |
| Ollama shows Offline | Open the Ollama app (llama icon in the menu bar). Optional until Phase 5. |
| Celery worker shows Offline | `make logs-worker`; then `make restart`. |
| Mac becomes slow | Docker Desktop → Settings → Resources → Memory 5 GB. Close unused browser tabs. |
| `npm install` fails on a version | Paste the error to Claude; versions were chosen without network access and may need one adjustment. |

## Project documents

| File | Contents |
|---|---|
| `docs/RELAY_IMPLEMENTATION_PLAN.md` | Complete phased plan (Phase 0 → 12) |
| `docs/IMPLEMENTATION_PROGRESS.md` | What is done, tested, pending |
| `docs/ARCHITECTURE.md` | How the parts fit together |
| `docs/LEARNING_GUIDE.md` | Concepts explained with Relay's own files |
| `docs/DECISIONS.md` | Product/technical decisions D1–D12 |
| `docs/phases/PHASE_1.md` | Phase 1 report and your test checklist |
| `design/boards/` | The 29 Claude Design boards |
