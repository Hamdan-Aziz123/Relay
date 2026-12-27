# Relay — common commands. Run `make` or `make help` to see them all.
#
# A Makefile is just a list of named shortcuts: `make up` runs the commands
# under "up:". Lines must be indented with a TAB.

SHELL := /bin/bash
COMPOSE := docker compose
BACKEND_RUN := $(COMPOSE) run --rm --no-deps backend

.DEFAULT_GOAL := help
.PHONY: help check-env setup lock up down restart ps logs logs-backend logs-worker \
        migrate revision psql seed seed-workspace perf web worker-ping test test-backend test-frontend e2e \
        test-integration lint lint-backend lint-frontend format typecheck security gen-api reset

help: ## Show this list
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- setup
check-env: ## Read-only check of your Mac (writes env-report.txt)
	@bash scripts/check_env.sh

setup: ## First-time setup: .env, frontend packages, backend lock file
	@test -f .env || (cp .env.example .env && echo "Created .env from .env.example")
	cd frontend && npm install
	cd backend && uv lock
	@echo "Setup done. Next: make up, then make web"

lock: ## Refresh backend/uv.lock after changing backend dependencies
	cd backend && uv lock

# ---------------------------------------------------------------- run
up: ## Start PostgreSQL, Redis, Mailpit, API, worker and Beat (Docker)
	@test -f .env || cp .env.example .env
	$(COMPOSE) up -d --build
	@echo ""
	@echo "API:        http://localhost:8000/api/v1/docs"
	@echo "Mailpit:    http://localhost:8025"
	@echo "Frontend:   run 'make web', then open http://localhost:3000"

down: ## Stop everything (data is kept)
	$(COMPOSE) down

restart: ## Restart the backend containers (API, workers, Beat)
	$(COMPOSE) restart backend worker worker-ai beat

ps: ## Show container status
	$(COMPOSE) ps

logs: ## Follow logs of all containers
	$(COMPOSE) logs -f --tail=100

logs-backend: ## Follow API logs
	$(COMPOSE) logs -f --tail=100 backend

logs-worker: ## Follow Celery worker logs
	$(COMPOSE) logs -f --tail=100 worker

logs-ai: ## Follow the AI worker logs (lead qualification)
	$(COMPOSE) logs -f --tail=100 worker-ai

web: ## Start the Next.js frontend on http://localhost:3000
	cd frontend && npm run dev

worker-ping: ## Send a test job to the Celery worker and wait for "pong"
	$(COMPOSE) exec backend python -c "from app.workers.tasks import ping; r = ping.apply_async(ignore_result=False); print('queued', r.id)"
	@echo "Check 'make logs-worker' for: system.ping task received"

# ---------------------------------------------------------------- database
migrate: ## Apply all database migrations
	$(COMPOSE) exec backend alembic upgrade head

revision: ## Create a migration from model changes: make revision m="add leads"
	@test -n "$(m)" || (echo 'Usage: make revision m="describe the change"' && exit 1)
	$(COMPOSE) exec backend alembic revision --autogenerate -m "$(m)"

psql: ## Open a PostgreSQL shell
	$(COMPOSE) exec postgres psql -U relay -d relay

seed: ## Fill an EMPTY database with the demo (Skyline Realty + a second organization)
	@echo "Pausing the workers while the demo is created (the seed does their work itself)…"
	$(COMPOSE) stop worker worker-ai beat
	$(COMPOSE) run --rm backend python scripts/seed_demo.py; status=$$?; \
	$(COMPOSE) start worker worker-ai beat; exit $$status

seed-workspace: ## Lots of demo data in YOUR own organization: make seed-workspace NAME="..." EMAIL=... ORG="..."
	@if [ -z "$(NAME)" ] || [ -z "$(EMAIL)" ] || [ -z "$(ORG)" ]; then \
		echo 'Usage: make seed-workspace NAME="Your Name" EMAIL=you@example.com ORG="Your Company"'; exit 2; fi
	@echo "Pausing the workers while the data is created (the seed does their work itself)…"
	$(COMPOSE) stop worker worker-ai beat
	$(COMPOSE) run --rm backend python scripts/seed_workspace.py --name "$(NAME)" --email "$(EMAIL)" --org "$(ORG)"; status=$$?; \
	$(COMPOSE) start worker worker-ai beat; exit $$status

perf: ## Speed check with 5,000 test leads (in a throw-away organization)
	$(COMPOSE) run --rm backend python scripts/perf_check.py

# ---------------------------------------------------------------- quality
test: test-backend test-frontend ## Run all unit tests

test-backend: ## Backend tests (inside Docker; starts PostgreSQL, uses a separate relay_test database)
	$(COMPOSE) run --rm backend pytest

test-integration: ## Backend tests against the running Docker services
	$(COMPOSE) exec -e RUN_INTEGRATION=1 backend pytest -m integration

test-ollama: ## Live AI test against Ollama on your Mac (needs the Ollama app running)
	$(COMPOSE) run --rm -e RUN_OLLAMA=1 backend pytest -m ollama

benchmark-ai: ## Compare local models for lead qualification: make benchmark-ai ARGS="--runs 3"
	$(COMPOSE) run --rm backend python scripts/benchmark_models.py $(ARGS)

test-frontend: ## Frontend unit tests (Vitest)
	cd frontend && npm test

e2e: ## Browser tests (Playwright + accessibility). Needs `make up`; starts the frontend if needed
	cd frontend && npx playwright test

lint: lint-backend lint-frontend ## Lint backend and frontend

lint-backend:
	$(BACKEND_RUN) ruff check .
	$(BACKEND_RUN) ruff format --check .

lint-frontend:
	cd frontend && npm run lint

format: ## Auto-format backend code
	$(BACKEND_RUN) ruff format .
	$(BACKEND_RUN) ruff check --fix .

typecheck: ## Type-check backend (mypy) and frontend (tsc)
	$(BACKEND_RUN) mypy app
	cd frontend && npm run typecheck

security: ## Security checks: Bandit, pip-audit, npm audit
	$(BACKEND_RUN) bandit -c pyproject.toml -r app
	$(BACKEND_RUN) pip-audit
	cd frontend && npm audit --audit-level=high

gen-api: ## Regenerate frontend API types from the running backend
	cd frontend && npm run gen:api

# ---------------------------------------------------------------- danger zone
reset: ## DELETE the local database and start fresh (asks first)
	@read -p "This deletes ALL local Relay data (database volume). Type 'reset' to continue: " answer; \
	if [ "$$answer" = "reset" ]; then $(COMPOSE) down -v && echo "Local data deleted."; else echo "Cancelled."; fi
