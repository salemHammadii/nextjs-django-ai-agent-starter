# Contributing

Thank you! This repository exists to learn: a small, clear contribution is worth more than a big one.

## Before you start

- Read [`docs/architecture.md`](docs/architecture.md), [`docs/system-design.md`](docs/system-design.md) (the practices
  your change must follow) and [`docs/security.md`](docs/security.md).
- A feature idea? Open an issue first: it must serve **learning** (the starter stays small on purpose) or fix a defect.

## Rules

- **Code, comments and documentation in English.**
- **Business rules live in `services.py`**, not in views nor in agent tools.
- **Every rule has a test**, refusals included. Every permission has a **two-user** test.
- **An id from the client is never an authorisation**: documents go through `attachable_document` or
  `visible_documents`, other objects through a `visible_*` / `managed_*` queryset.
- **Commit the migration** with every model change (CI runs `makemigrations --check`).
- **Reuse before you create** (front): `DataTable`, `FormDialog`, `ConfirmDialog`, `DocumentPreviewDialog`, `apiJson`...
- Python: `uv` only (`uv add`, `uv sync`), `ruff` for lint. Front: `pnpm`.
- **Never a secret** in the repository: `.env` is ignored, use `.env.example`.

## Check before opening a pull request

**The backend tests need PostgreSQL with pgvector** (there is no SQLite fallback). Start it first:

```bash
make infra                          # Postgres (pgvector image), Redis, Typesense, Mailpit in Docker
export POSTGRES_PASSWORD=...        # the value from your .env (PowerShell: $env:POSTGRES_PASSWORD="...")
make test-backend                   # ruff + pytest on a throw-away test_<db> database; your data is not touched
```

(or export a full `DATABASE_URL`). The same checks without `make`:

```bash
cd backend && uv run ruff check . && uv run python manage.py makemigrations --check --dry-run && uv run pytest -q && cd ..
cd microservices/agent-service && uv run pytest -q && cd ../..
cd frontend && pnpm typecheck && pnpm lint && pnpm test && cd ..
```

One pull request = one subject. Describe **what changes**, **why**, and **how you tested it**.
