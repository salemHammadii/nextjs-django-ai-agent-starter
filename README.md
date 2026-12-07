# nextjs-django-ai-agent-starter

An **open source** foundation to build an **AI agent** plugged into a **Django** business application.

Made for learning: the **question-and-answer chat works out of the box**, on an enterprise-grade base that you do not
have to build. What makes a real agent, **tools that act on your application**, **human validation before an
action**, **rich tool results in the chat**, **memory** and **RAG over documents**, is deliberately left as **guided
exercises** ([`docs/exercises/`](docs/exercises/README.md)).

## What you get

- **Authentication and roles**: JWT in `httpOnly` cookies, optional LDAP and e-mail OTP. Two roles, `admin` and
  `reader`, decided in one place.
- **Two example business apps** with their rules in `services.py`: a Library (books, loans) and Tasks (projects,
  tasks, attachments).
- **Documents**: upload with a provisional life cycle, text extraction (Celery), chunks with citations, full-text
  search (Postgres or Typesense), preview, per-user access control. pgvector columns and an HNSW index are ready for RAG.
- **A streaming chat**: an async Django gateway to a LangGraph agent, readable run errors with "Try again".
- **An e-mail channel**: the agent answers incoming mails.
- **Reusable UI**: `DataTable`, `FormDialog`, `ConfirmDialog`, `DocumentField`, `DocumentPreviewDialog`, `BookCard`.
- **The engineering around it**, written down: [`docs/system-design.md`](docs/system-design.md).

Roles and demo users:

| User | Password | Role |
|---|---|---|
| `admin`, `librarian` | `Student12345` | `admin`: manages the catalogue, reads every loan and task |
| `bob` | `Student12345` | `reader`: browses, borrows, manages their own tasks |
| `root` | `Root12345` | Django superuser, `/admin/` only |

```
Browser ──▶ Next.js (BFF)  ──▶  Django (API, permissions, chat gateway)  ──▶  agent-service (LangGraph + LLM)
           httpOnly cookies      Postgres · Redis/Celery · Typesense          AG-UI event stream
```

- **Django** writes to the database and owns authentication, permissions and business rules.
- **agent-service** reasons and returns an event stream; it **never** writes to the database.
- **Next.js** talks **only to Django**, never to the agent or the database.

Step-by-step setup, every key explained: [`docs/getting-started.md`](docs/getting-started.md) · architecture:
[`docs/architecture.md`](docs/architecture.md) · engineering practices: [`docs/system-design.md`](docs/system-design.md)
· security: [`docs/security.md`](docs/security.md) · exercises: [`docs/exercises/`](docs/exercises/README.md).

The database is **PostgreSQL with pgvector** (image `pgvector/pgvector:pg16`), in development and in tests. Coming from
an earlier version of this repo with the old `postgres:16-alpine` volume? Run `make reset` once, then `make up`.

## Quick start (Docker)

Commands work in bash / zsh / Git Bash and PowerShell 7 (the few that differ are noted). Requirements: Docker, and **an LLM** (Ollama locally, or a free Gemini / OpenRouter key).

```bash
cp .env.example .env              # PowerShell: Copy-Item .env.example .env
```

In `.env`, replace the `change-me` values (Postgres password, Typesense key, `INTERNAL_TOKEN`) and pick your model
(examples are in the file):

```
LLM_MODEL=gemini/gemini-3.5-flash        # or ollama_chat/llama3.1, or openrouter/<model>:free
LLM_API_KEY=...                           # the key of the chosen provider (same variable for all)
```

```bash
docker compose up -d --build --wait   # builds, starts in order, returns when everything is healthy
docker compose logs -f backend        # then follow ONE service at a time
```

Your code is **mounted** into the containers (`docker-compose.override.yml`): the backend and the agent reload by
themselves when you save, no rebuild needed. Details: [`docs/getting-started.md`](docs/getting-started.md), step 7.

**With `make`** (the same commands, shorter; `make` alone lists them all):

```bash
make env          # creates .env from .env.example, never overwrites an existing one
make up           # = docker compose up -d --build --wait, then prints the addresses
make logs s=backend
make test         # backend + agent + frontend tests (native: uv and pnpm)
make reset        # asks before erasing all data
```

On Windows, install `make` once (`winget install ezwinports.make` or `choco install make`) and use it from Git Bash.

| What | Where |
|---|---|
| The app | <http://localhost:3000>, sign in with `admin` / `Student12345` (or `bob` as a reader, `librarian`) |
| Django API + schema | <http://localhost:8500/api/schema/swagger-ui/> |
| Django admin | <http://localhost:8500/admin/> (create an account: `docker compose exec backend uv run python manage.py createsuperuser`) |
| Test mailbox (OTP codes, agent answers) | <http://localhost:8025> |

Ollama in a container (optional): `docker compose --profile ollama up`, then `LLM_API_BASE=http://ollama:11434`.

## Develop natively (recommended for coding)

Infrastructure stays in Docker, code runs on your machine (hot reload):

```bash
docker compose up -d postgres redis typesense mailpit
```

In `.env`, uncomment `REDIS_URL` (the `localhost` version). The backend builds its database URL from `POSTGRES_*` by
itself (or set a full `DATABASE_URL`). Then, in three terminals:

```bash
# 1. Django backend (ASGI is required: the chat relay streams)
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py collectstatic --noinput   # admin CSS/JS: uvicorn does not serve them by itself
uv run python manage.py seed_demo_users
uv run python manage.py seed_demo_library
uv run python manage.py seed_demo_tasks
uv run uvicorn config.asgi:application --port 8500 --reload

# 2. Agent
cd microservices/agent-service
uv sync
uv run python run.py            # reads .env; see microservices/agent-service/.env.example

# 3. Frontend
cd frontend
pnpm install
pnpm dev                        # DJANGO_URL=http://127.0.0.1:8500 (see frontend/.env.example)
```

A Celery worker (text extraction of documents, indexing): `cd backend; uv run celery -A config worker -l info`.

With `make`: `make infra`, then `make dev-backend`, `make dev-agent`, `make dev-front` (and `make dev-worker`), one per terminal.

Why `microservices/`? The agent is a separate service (its own Python project, its own Docker image, its own
tests). Django is the core; anything stateless you add next (an OCR, a scraper, a second agent) goes next to it in
`microservices/`.
Without it, uploading a document processes the file inside the request: everything works, just slower.

## What is inside

| Folder | Role |
|---|---|
| `backend/apps/users` | JWT sign-in, **LDAP** (`LDAP_AUTH_ENABLED`), **e-mail OTP** (`OTP_ENABLED`), revocable sessions, the two **roles** (`roles.py`, `permissions.py`) |
| `backend/apps/chat` | The chat gateway: authenticates, stamps the identity, relays the agent's stream **live**, readable run errors |
| `backend/apps/documents` | Upload (**provisional** until attached), text extraction and **chunks** (Celery), full-text search (Postgres or **Typesense**), **ACL** (`acl.py`), vector columns and HNSW index for RAG |
| `backend/apps/library`, `apps/tasks` | Two example business apps: rules in `services.py` (user passed explicitly), DRF API, documents attached |
| `backend/apps/mailbox` | The **e-mail channel**: the agent answers incoming mails (IMAP, or Exchange EWS as an option) |
| `backend/apps/mcp` | The **commented skeleton** of exercises 01-02 (not mounted) |
| `microservices/agent-service/` | The agent: LangGraph `create_agent` + LiteLLM, no tool at the start, AG-UI interrupts enabled |
| `frontend/features/assistant` | The **reusable** chat module ([its README](frontend/features/assistant/README.md)) |
| `frontend/components`, `frontend/lib` | The frame (sidebar, top bar with the **global search** ⌘K) and reusable pieces: `DataTable`, `FormDialog`, `ConfirmDialog`, `DocumentPreviewDialog`, `DocumentField` and `uploadDocument` (provisional upload), `BookCard`, `useRole` |

## The switches (environment variables)

| Variable | Default | Effect |
|---|---|---|
| `LDAP_AUTH_ENABLED` | `False` | Sign in through a corporate directory (see `config/settings/base.py`) |
| `OTP_ENABLED` | `False` | A 6-digit code sent by e-mail at sign-in |
| `TYPESENSE_ENABLED` | `False` (`True` in Docker) | Full-text search; otherwise falls back to the database |
| `MAIL_TRANSPORT` | `imap` | `ews` for Exchange (`uv sync --extra ews`) |
| `MAIL_ALLOWED_DOMAINS` | `example.com` | The only domains served **and** written to by the agent |
| `CELERY_TASK_ALWAYS_EAGER` | `False` | Run tasks without a worker (tests, a quick try) |

Full, commented list: [`.env.example`](.env.example).

## Try the e-mail channel

Locally nothing leaves your machine: **Mailpit** catches every outgoing mail and **GreenMail** plays the watched
mailbox. Why, and how to switch to a real Gmail account: [`docs/getting-started.md`, "Mail"](docs/getting-started.md#mail-mailpit-greenmail-or-a-real-gmail-account).

**In Docker** the `mail-watcher` service already polls the mailbox every 10 seconds: just send a mail and wait.

```bash
make mail-test                       # or: docker compose exec backend uv run python manage.py send_test_mail admin@example.com "What can you do?"
docker compose logs -f mail-watcher  # watch it pick the mail up and answer
```

The agent's answer lands in Mailpit (<http://localhost:8025>). GreenMail plays the IMAP mailbox. One poll by hand
also works (`docker compose exec backend uv run python manage.py watch_mailbox --once`), but the running
`mail-watcher` has usually answered first.

**Natively** (backend on your machine, GreenMail and Mailpit still in Docker), leave `EMAIL_HOST` and `MAIL_IMAP_HOST`
commented in `.env` (they then default to `localhost`), then:

```bash
cd backend
uv run python manage.py send_test_mail admin@example.com "What can you do?"
uv run python manage.py watch_mailbox --once
```

## Tests

```bash
make infra                          # the backend tests need PostgreSQL with pgvector (no SQLite)
export POSTGRES_PASSWORD=...        # the value from your .env, or export a full DATABASE_URL
make test-backend                   # ruff + pytest, on a throw-away test_<db> database
make test-agent                     # the agent, with a fake model (no API key)
make test-front                     # types, lint, vitest
```

`make test` runs the three. Some tests are skipped until their service is there: a real Typesense
(`TYPESENSE_TEST_URL` and `TYPESENSE_TEST_KEY`), PDF extraction (`pypdf`).

## The exercises

This is the pedagogical core. Read [`docs/system-design.md`](docs/system-design.md) first, then in order
(details and prerequisites: [`docs/exercises/README.md`](docs/exercises/README.md)):

1. [A first read-only MCP tool](docs/exercises/01-first-mcp-tool.md): the agent searches the books
2. [Write tools with the user's permissions](docs/exercises/02-write-tool.md): `borrow_book` for anyone, `create_book` for admins only
3. [Human in the loop](docs/exercises/03-hitl.md): a "Confirm?" card before acting
4. [Render tool results in the chat](docs/exercises/04-render-tool-results.md): cards in the chat, reuse or dedicated components
5. [Attachments in the chat](docs/exercises/05-attachments-in-the-chat.md): the agent reads an uploaded document
6. [Memory and conversations](docs/exercises/06-memory-and-conversations.md): history, automatic title
7. [RAG over documents](docs/exercises/07-rag-over-documents.md): embeddings, hybrid search, citations
8. [Plug in **your own** business application](docs/exercises/08-your-own-app.md)

## License

MIT, see [LICENSE](LICENSE). Security: see [SECURITY.md](SECURITY.md).
