# Contributing

Thank you! This repository exists to learn: a small, clear contribution is worth more than a big one.

## Before you start

- Read [`docs/architecture.md`](docs/architecture.md) and [`docs/security.md`](docs/security.md).
- A feature idea? Open an issue first: it must serve **learning** (the starter stays small on purpose) or fix a defect.

## Rules

- **Code, comments and documentation in English.**
- **Business rules live in `services.py`**, not in views nor in agent tools.
- **Every rule has a test**, refusals included. Every permission has a **two-user** test.
- **Reuse before you create** (front): `DataTable`, `FormDialog`, `ConfirmDialog`, `DocumentPreviewDialog`, `apiJson`...
- Python: `uv` only (`uv add`, `uv sync`), `ruff` for lint. Front: `pnpm`.
- **Never a secret** in the repository: `.env` is ignored, use `.env.example`.

## Check before opening a pull request

```bash
cd backend && uv run ruff check . && uv run python manage.py makemigrations --check --dry-run && uv run pytest -q && cd ..
cd microservices/agent-service && uv run pytest -q && cd ../..
cd frontend && pnpm typecheck && pnpm lint && pnpm test && cd ..
```

One pull request = one subject. Describe **what changes**, **why**, and **how you tested it**.
