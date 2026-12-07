# nextjs-django-ai-agent-starter: the everyday commands.
#
#   make            -> list of targets
#   make up         -> build, start, wait until everything is healthy
#   make logs s=backend
#
# Works in bash / zsh / Git Bash. On Windows, install make once
# (`winget install ezwinports.make`, or `choco install make`) and run it from Git Bash.

COMPOSE := docker compose
AGENT   := microservices/agent-service
FRONT   := frontend
# Inside the backend container.
MANAGE  := $(COMPOSE) exec backend uv run python manage.py

.DEFAULT_GOAL := help
.PHONY: help env up prod down restart ps logs build rebuild migrate seed superuser shell-backend \
        reset health test test-backend test-agent test-front lint check-front \
        infra dev-backend dev-agent dev-front dev-worker mail-test

help: ## This list
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS=":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# --- Setup ---------------------------------------------------------------------
env: ## Create .env from .env.example (never overwrites an existing .env)
	@if [ -f .env ]; then echo ".env already exists: left untouched."; \
	else cp .env.example .env && echo ".env created: fill in the change-me values (docs/getting-started.md)."; fi

# --- Docker stack --------------------------------------------------------------
up: ## Build, start in order, return when every service is healthy
	@[ -f .env ] || { echo "No .env: run 'make env' first."; exit 1; }
	$(COMPOSE) up -d --build --wait
	@$(COMPOSE) ps
	@echo ""
	@echo "App:      http://localhost:$${FRONTEND_PORT:-3000}  (admin / Student12345)"
	@echo "Mailbox:  http://localhost:$${MAILPIT_UI_PORT:-8025}"

prod: ## Production-like run: code baked into the images, no reload (ignores docker-compose.override.yml)
	$(COMPOSE) -f docker-compose.yml up -d --build --wait

down: ## Stop everything (data kept)
	$(COMPOSE) down

restart: ## Restart the app services: picks up worker/watcher code and new dependencies (backend and agent reload alone)
	$(COMPOSE) restart backend celery-worker mail-watcher agent-service frontend

ps: ## State and health of the containers
	$(COMPOSE) ps

logs: ## Follow logs: 'make logs s=agent-service' for one service
	$(COMPOSE) logs -f --tail=100 $(s)

build: ## Rebuild every image
	$(COMPOSE) build

rebuild: ## Rebuild and recreate the containers
	$(COMPOSE) up -d --build --force-recreate --wait

health: ## Ping the backend and the agent
	@printf "backend -> "; curl -s -o /dev/null -w "%{http_code}\n" http://localhost:$${BACKEND_PORT:-8500}/health/ || true
	@printf "agent   -> "; curl -s -o /dev/null -w "%{http_code}\n" http://localhost:$${AGENT_PORT:-8508}/health || true

reset: ## DANGER: stop and ERASE all data (database, files, search index)
	@printf "Erase ALL data (volumes)? [y/N] "; read c; \
	[ "$$c" = "y" ] && $(COMPOSE) down -v || echo "Cancelled."

# --- Django (in the container) -------------------------------------------------
migrate: ## Apply Django migrations
	$(MANAGE) migrate

seed: ## Reload the demo users, books and tasks (idempotent)
	$(MANAGE) seed_demo_users
	$(MANAGE) seed_demo_library
	$(MANAGE) seed_demo_tasks

superuser: ## Create a Django admin account
	$(COMPOSE) exec -it backend uv run python manage.py createsuperuser

shell-backend: ## Django shell
	$(MANAGE) shell

mail-test: ## Send a test mail to the agent's mailbox (answer lands in Mailpit)
	$(MANAGE) send_test_mail admin@example.com "What can you do?"

# --- Quality -------------------------------------------------------------------
test: test-backend test-agent test-front ## All the tests (native: needs uv and pnpm)

# The backend tests need PostgreSQL + pgvector (no SQLite): run `make infra` first. pytest creates a
# throw-away `test_<db>` database, so your data is never touched. DATABASE_URL defaults to the
# compose database on localhost; the password is never written here: export POSTGRES_PASSWORD
# (the value from your .env), or export a complete DATABASE_URL.
POSTGRES_USER ?= starter
POSTGRES_DB   ?= starter
POSTGRES_PORT ?= 5432
TEST_DATABASE_URL = postgres://$(POSTGRES_USER):$${POSTGRES_PASSWORD}@localhost:$(POSTGRES_PORT)/$(POSTGRES_DB)

test-backend: ## Django tests (needs Postgres: `make infra` first, and POSTGRES_PASSWORD or DATABASE_URL exported)
	@[ -n "$$DATABASE_URL" ] || [ -n "$$POSTGRES_PASSWORD" ] || { echo "Export POSTGRES_PASSWORD (or DATABASE_URL) and run 'make infra' first."; exit 1; }
	cd backend && uv run ruff check . && DATABASE_URL="$${DATABASE_URL:-$(TEST_DATABASE_URL)}" uv run pytest -q

test-agent: ## Agent tests (fake model, no API key)
	cd $(AGENT) && uv run pytest -q

test-front: ## Frontend types, lint and tests
	cd $(FRONT) && pnpm typecheck && pnpm lint && pnpm test

lint: ## Python lint only
	cd backend && uv run ruff check .

check-front: ## Frontend quality gate in Docker (types, lint, tests), starts nothing
	docker build --target check ./$(FRONT)

# --- Native development (hot reload; one terminal per target) ------------------
infra: ## Start only the infrastructure in Docker (Postgres, Redis, Typesense, Mailpit)
	$(COMPOSE) up -d --wait postgres redis typesense mailpit

dev-backend: ## Django on :8500 (ASGI, reload), after migrations, static files and demo data
	cd backend && uv sync && uv run python manage.py migrate && \
	uv run python manage.py collectstatic --noinput -v 0 && \
	uv run python manage.py seed_demo_users && uv run python manage.py seed_demo_library && \
	uv run python manage.py seed_demo_tasks && \
	uv run uvicorn config.asgi:application --port 8500 --reload

dev-agent: ## The agent on :8508 (reload)
	cd $(AGENT) && uv sync && uv run python run.py --reload

dev-front: ## Next.js on :3000 (hot reload)
	cd $(FRONT) && pnpm install && pnpm dev

dev-worker: ## Celery worker (document extraction and indexing)
	cd backend && uv run celery -A config worker --loglevel=info
