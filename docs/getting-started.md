# Getting started: run the project step by step

This guide takes you from a fresh clone to a working chat, and explains every key and token on the way.

## 0. What you need

- **Docker Desktop**, running.
- **An LLM**: a free Gemini key, a free OpenRouter key, or Ollama on your machine.
- `uv` and `pnpm`: only if you develop natively (step 8).

## 1. Create your `.env`

From the project root. The commands in this guide work as they are in **bash, zsh, Git Bash (Windows), macOS and
Linux terminals, and PowerShell 7**. The two that differ are shown for each.

```bash
cp .env.example .env
```

In Windows PowerShell you can also write `Copy-Item .env.example .env`.

`.env` is never committed (it is in `.gitignore`). `.env.example` is the public template.

## 2. Generate secrets

For every secret value, build a random string. Pick the command that fits your terminal, one run per secret:

```bash
openssl rand -hex 32
```

(Linux, macOS and Git Bash all have `openssl`.) Anywhere Python is installed, this works too:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

In Windows PowerShell:

```powershell
[Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
```

Each prints 64 hexadecimal characters. Run it once per secret below and paste each result into `.env`.

## 3. Fill in `.env`, variable by variable

| Variable | What to put | Required? |
|---|---|---|
| `POSTGRES_PASSWORD` | A generated secret. | **Yes** (compose refuses to start without it) |
| `TYPESENSE_API_KEY` | A generated secret. See "What is the Typesense key?" below. | **Yes** (same) |
| `INTERNAL_TOKEN` | A generated secret (32+ characters). | Recommended. Empty in dev: the protection is off. |
| `DJANGO_SECRET_KEY` | A generated secret. | Recommended. Otherwise an unsafe dev value is used. |
| `LLM_MODEL` | The model you chose, see step 4. | **Yes** |
| `LLM_API_KEY` | The key of the chosen provider (empty for Ollama). | Depends on the model |
| `PRODUCT_NAME` | The name shown in e-mails and the API title. | No |
| `LDAP_AUTH_ENABLED`, `OTP_ENABLED` | Leave `False` to begin with. | No |

You can leave the `MAIL_*` variables as they are (they point to GreenMail and Mailpit in the compose file).

`DATABASE_URL`, `REDIS_URL` and `TYPESENSE_ENABLED` are commented out: **leave them that way for Docker** (the database
is PostgreSQL with pgvector, started by compose). The compose
file provides the right internal values itself.

## 4. Choose the model

The three variables are the same for every provider (`LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE`): to switch, comment
one block of `.env` and uncomment another.

**Option A: Gemini (simplest).**
1. Create a free key at <https://aistudio.google.com/apikey>.
2. In `.env`:
   ```
   LLM_MODEL=gemini/gemini-3.5-flash
   LLM_API_KEY=<your key>
   ```
   Gemini sometimes answers "high demand" (503): that is the provider, not your setup.

**Option B: OpenRouter** (free models).
```
LLM_MODEL=openrouter/<model>:free
LLM_API_KEY=<your key>
```

**Option C: Ollama on your machine** (no key, offline).
1. Install Ollama, then `ollama pull llama3.1`.
2. In `.env`:
   ```
   LLM_MODEL=ollama_chat/llama3.1
   LLM_API_BASE=http://host.docker.internal:11434
   ```
   `host.docker.internal` lets the container reach your machine. A small local model often calls tools badly: that
   matters for exercises 01 to 03. On **Linux**, Ollama listens on `127.0.0.1` only by default: start it with
   `OLLAMA_HOST=0.0.0.0` so the container can reach it.

## 5. Start

```bash
docker compose up -d --build --wait
```

(or `make up` if you have `make`: see `make help`.)

What this does, in order:

1. **Builds** the images. The frontend is built **for production**: a broken import or a type error stops here, with
   one clear error, instead of appearing later in the browser.
2. **Starts** the services in dependency order: Postgres and Redis, then the backend (it runs the migrations and loads
   the demo users, books and tasks), then everything that needs the backend (worker, mail watcher, frontend). The agent
   starts in parallel.
3. **Waits** (`--wait`) until every service reports *healthy*, then returns your prompt. No wall of mixed logs.

The first run builds everything: allow several minutes (the frontend install is the longest part). Next runs reuse the
cache and take seconds.

To read the logs, follow **one service at a time**:

```bash
docker compose logs -f backend
```

(`frontend`, `agent-service`, `celery-worker`, `mail-watcher`... Press `Ctrl+C` to stop following; the services keep running.)

To check the frontend quality gate on its own (types, lint, tests) without starting anything:

```bash
docker build --target check ./frontend
```

## 6. Check that everything works

(If a default port was already taken on your machine, set another one in `.env`: see "Host ports" in `.env.example`.
The addresses below use the defaults.)

| What | Where |
|---|---|
| The app | <http://localhost:3000> |
| Test mailbox | <http://localhost:8025> |
| API and its explorer | <http://localhost:8500/api/schema/swagger-ui/> |

1. Sign in with **`admin` / `Student12345`** (see the demo users below).
2. Open **Chat** and write "Hello". An answer must appear word by word.
3. Try **Library** (borrow a book), **Tasks** and **Documents** (upload a `.docx` or `.txt`, then search a word it contains).
4. Sign in as `bob` (a reader) and compare: the catalogue has no "Add a book" button for him.

### Demo users

Created by `make seed` (`manage.py seed_demo_users`), safe to run again.

| User | Password | Role | What it can do |
|---|---|---|---|
| `admin` | `Student12345` | `admin` | Manage the catalogue (books and their files), read every loan and task. A normal user named admin, not the Django superuser. |
| `librarian` | `Student12345` | `admin` | Same as `admin`. |
| `bob` | `Student12345` | `reader` | Browse and search the catalogue, borrow and return books, manage their own tasks. |
| `root` | `Root12345` | superuser | Only for the Django admin `/admin/`. The API refuses to sign in a superuser. |

A user in no group is a reader. Roles are explained in [`architecture.md`](architecture.md#roles).

If something is wrong, look at the services and the logs:

```bash
docker compose ps
```

```bash
docker compose logs --tail 80 backend agent-service
```

## 7. Stop, restart, start from scratch

```bash
docker compose down
```

This stops everything and keeps the data. To **erase everything** (database, uploaded files, search index):

```bash
docker compose down -v
```

**Classic trap:** the Postgres password is stored in its volume the first time it is created. If you change
`POSTGRES_PASSWORD` afterwards, Postgres keeps the old one and the backend can no longer connect. Run
`docker compose down -v` and start again.

**The database image changed.** The compose file uses `pgvector/pgvector:pg16` (PostgreSQL 16 plus the `vector`
extension that the documents schema needs), no longer `postgres:16-alpine`. Their data volumes do not mix. If you
started the project before this change, erase the old volume **once**: `make reset` (it asks first), then `make up`.
Without it the backend fails to start with a database error.

After any change to `.env`, run `docker compose up -d` to recreate the affected containers.

**Changing the code: no rebuild needed.** `docker-compose.override.yml` (loaded automatically) mounts your code into
the containers:

| You changed | What to do |
|---|---|
| Python in `backend/` or `microservices/agent-service/` | Nothing: the backend and the agent **reload by themselves** when you save. |
| Code used by the Celery worker or the mail watcher | `docker compose restart celery-worker mail-watcher` |
| A dependency (`uv add ...`, so `uv.lock`) | `docker compose restart <service>`: `uv run` installs it at start. |
| The frontend | It is a production build: `docker compose up -d --build frontend`. For hot reload, run it natively instead: `docker compose stop frontend`, then `make dev-front`. |
| A `Dockerfile` | `docker compose up -d --build --wait` (or `make up`). |

To run like production (code baked into the images, no reload), skip the override file:
`docker compose -f docker-compose.yml up -d --build --wait` (or `make prod`).

## 8. Develop natively (optional)

See the README, "Develop natively". In short: infrastructure stays in Docker (`make infra`, which starts Postgres,
Redis, Typesense and Mailpit), you uncomment `REDIS_URL`, `TYPESENSE_ENABLED` and `TYPESENSE_HOST` in `.env`, and you
run backend, agent and frontend in three terminals.

**PostgreSQL everywhere.** There is no SQLite: not in development, not in tests. A backend run on your machine finds the
database by itself: if `DATABASE_URL` is empty, `config/settings/base.py` builds it from `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_DB` and `POSTGRES_PORT` of your `.env`, on `localhost`. If none is set it stops with a
message that tells you to run `make infra`.

## 9. Run the tests

The backend tests need the Postgres container (with pgvector):

```bash
make infra                         # starts Postgres, Redis, Typesense, Mailpit
export POSTGRES_PASSWORD=<the value in your .env>      # PowerShell: $env:POSTGRES_PASSWORD="<value>"
make test-backend                  # ruff + pytest
make test-agent                    # the agent, with a fake model, no API key
make test-front                    # types, lint, vitest
```

pytest creates a throw-away `test_<db>` database next to yours and drops it afterwards: your data is never touched.
You can also export a complete `DATABASE_URL` instead of `POSTGRES_PASSWORD`. To run a single file:
`cd backend && uv run pytest apps/library -q`. Why Postgres and not SQLite:
[system design, section 11](system-design.md#11-let-the-database-enforce-the-invariants).

## 10. Where to go next

Read [`system-design.md`](system-design.md) (the practices this project applies), then start the
[exercises](exercises/README.md).

## Common problems

| Symptom | Cause and fix |
|---|---|
| `set POSTGRES_PASSWORD in .env` when starting | The variable is empty or missing: fill it in (same for `TYPESENSE_API_KEY`). |
| The chat says "Agent unavailable" or "unreachable" | The agent is not running or `INTERNAL_TOKEN` differs between services: use one `.env` and recreate with `docker compose up -d`. |
| The chat says the provider is saturated, or access refused | Quota, a wrong `*_API_KEY`, or a model that no longer exists: check `LLM_MODEL` and the key. |
| The backend exits with a `vector` extension error (`could not open extension control file`, `type "vector" does not exist`) | The database is on the old `postgres:16-alpine` image or volume. Use the pgvector image and erase the old volume once: `make reset`, then `make up`. |
| A native backend or the tests stop with "No database configured" | Start Postgres (`make infra`) and set `POSTGRES_PASSWORD` in `.env` (or export `DATABASE_URL`). |
| The backend exits with `password authentication failed for user "starter"` | The Postgres volume of a previous run keeps its old password. Either put the old password back in `.env`, or erase the volumes (and the demo data with them): `docker compose down -v`. |
| `port is already allocated` / `address already in use` | Another program uses the port. Set another one in `.env` (`FRONTEND_PORT`, `BACKEND_PORT`, `AGENT_PORT`, `POSTGRES_PORT`... see "Host ports" in `.env.example`), then `docker compose up -d`. |
| The frontend image fails to build | That is the point of a production build: read the single error it prints (a missing import, a type error). Fix it and rebuild; `docker build --target check ./frontend` runs types, lint and tests alone. |
| The build is slow and "transfers" gigabytes of context | A `.dockerignore` is missing or was deleted: `frontend/`, `backend/` and `microservices/agent-service/` each need theirs (they keep `node_modules`, `.venv`, `.next` out of the build). |
| The Django admin has no style and its buttons do nothing | Its CSS/JS are not collected: uvicorn (ASGI) does not serve static files by itself. In Docker the backend runs `collectstatic` at start (`docker compose up -d --build`); natively run `uv run python manage.py collectstatic --noinput` (or `make dev-backend`). |
| `watch_mailbox` fails with `getaddrinfo failed` (backend run natively) | `.env` has `MAIL_IMAP_HOST=greenmail`, a name that only exists inside Docker: comment the line (and `EMAIL_HOST=mailpit`). See "Mail" below. |
| `watch_mailbox --once` says "No new mail" | In Docker the `mail-watcher` service polls every 10 s and has already answered: look in Mailpit, or `docker compose logs mail-watcher`. |
| The mail watcher logs `LOGIN failed` | Local GreenMail uses the address as the password: keep `MAIL_IMAP_PASSWORD=assistant@example.com`. A real mailbox needs its real password. |
| The mail watcher or the agent logs an LLM error | Normal until `LLM_MODEL` and `LLM_API_KEY` are set: the mail is recorded as `FAILED` in the admin (Processed mails) and not retried forever. |

---

# Mail: Mailpit, GreenMail, or a real Gmail account

The project sends and receives mail in two places, and Docker gives each one a **fake local server**, so that it works
out of the box, offline, without anybody's password:

| Need | Local server (default) | Why not a real account from the start |
|---|---|---|
| **Send** (OTP codes, the agent's answers) | **Mailpit**: an SMTP server that **keeps** every mail and sends nothing out. Read them on <http://localhost:8025>. | A class of students hammering real addresses with test mails gets an account blocked, and a real password would have to sit in every `.env`. With Mailpit, `admin@example.com` "receives" its code even though the address does not exist. |
| **Receive** (the mailbox the agent watches) | **GreenMail**: an SMTP + IMAP server whose mailboxes are created on the fly (password = the address). | Same reasons, plus: the agent answers whoever writes to it. A public mailbox needs the protections of `apps/mailbox/security.py` set up properly first. |

## Switch to a real Gmail account

Use a **dedicated** account (not your personal one). Gmail requires an **app password**: turn on 2-Step Verification
on the account, then create an app password (Google Account > Security). Your normal password will be refused.

To **send** for real, in `.env`:

```
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=assistant.demo@gmail.com
EMAIL_HOST_PASSWORD=<the app password>
DEFAULT_FROM_EMAIL=assistant.demo@gmail.com
```

To let the agent **read** that mailbox (IMAP must be allowed in the Gmail settings):

```
MAIL_IMAP_HOST=imap.gmail.com
MAIL_IMAP_PORT=993
MAIL_IMAP_SSL=True
MAIL_IMAP_USER=assistant.demo@gmail.com
MAIL_IMAP_PASSWORD=<the app password>
MAIL_REPLY_FROM=assistant.demo@gmail.com
MAIL_ALLOWED_DOMAINS=gmail.com
MAIL_REQUIRE_AUTH_RESULTS=True
```

Then `docker compose up -d`. Two rules still apply: the agent only answers a sender who has an **account in the app
with that same e-mail address**, and only for the domains in `MAIL_ALLOWED_DOMAINS`. `MAIL_REQUIRE_AUTH_RESULTS=True`
makes it check that Gmail authenticated the sender (a `From` header alone is easy to forge).

## Running the backend natively

Leave `EMAIL_HOST` and `MAIL_IMAP_HOST` **commented** in `.env`: Docker then uses `mailpit` / `greenmail`, and a
backend run on your machine uses `localhost` (both servers publish their ports). If `.env` says
`MAIL_IMAP_HOST=greenmail`, a native backend fails with `getaddrinfo failed`: that name only exists inside Docker.

# What the keys and tokens are for

There are **three families**: the users' tokens, the key between services, and the keys of external providers.

```
Browser ──httpOnly cookies──▶ Next.js ──JWT Bearer──▶ Django ──INTERNAL_TOKEN──▶ agent-service ──LLM key──▶ Gemini/OpenRouter
                                                         └──TYPESENSE_API_KEY──▶ Typesense
```

**1. What identifies a user**
- **Access token (`access`, 15 min)**: a JWT signed by Django. It proves "I am admin" on every request. It is short so
  that a stolen one does little harm.
- **Refresh token (`refresh`, 5 days)**: it obtains a new access token without signing in again. At every use it is
  replaced and the old one is invalidated.
- **`temp_2fa`**: a 5-minute ephemeral token, used only when `OTP_ENABLED=True`, between the password and the code
  received by e-mail.
- These three tokens live in **`httpOnly` cookies** set by Next.js: the page's JavaScript cannot read them, so an
  injected script cannot steal them.
- **`JWT_SIGNING_KEY`** (default: `DJANGO_SECRET_KEY`) is the key that signs these JWTs. Whoever knows it can forge
  tokens. In production it must differ from `DJANGO_SECRET_KEY`.
- **`DJANGO_SECRET_KEY`** also signs Django sessions and peppers the OTP hashes. Change it and everybody is signed out.

**2. What protects services from each other**
- **`INTERNAL_TOKEN`** is a password shared between Django and the agent. Django sends it in the `X-Internal-Token`
  header on every call; the agent refuses any request without it. It stops somebody who could reach port 8508 from
  talking to the agent directly. It is **not** a user token. In production it is mandatory (32+ characters), otherwise
  the service refuses to start.
- The user's identity does not travel in this token: Django stamps it into the request itself, never the browser nor
  the model.

**3. What opens external services**
- **`LLM_API_KEY`**: your personal key at the model provider. It is billed or limited on
  **your** account. Never commit it.
- **`TYPESENSE_API_KEY`**: see below.

# What is the Typesense key?

Typesense is the full-text search engine (documents are indexed in it). It is a separate server listening on port 8108.

**You do not get this key from anywhere: you invent it.** In the compose file, Typesense starts with
`--api-key=<your value>`. From then on:

- the server only accepts requests carrying that value in the `X-TYPESENSE-API-KEY` header;
- Django and the Celery worker know it (they index and search);
- the browser **never** knows it: it never talks to Typesense, only to Django, which checks permissions before
  returning a result.

It is an **admin key**: it can read, write and delete everything in the index. Use a strong random secret, and do not
expose port 8108 in production.

If you change the key later, restart the Typesense container **and** the backend with the new value. The index data
stays, since only a startup parameter changes.
