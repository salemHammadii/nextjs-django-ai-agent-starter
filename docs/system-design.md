# System design: the engineering practices of this starter

This starter is small, but it is built the way a production application is built. You are here to learn how to build
agent features (tools, human validation, memory, RAG, chat components). You should not have to invent the
engineering around them. This page lists the practices already applied, and shows how to reuse each one in your own
feature.

Each practice has four parts:

- **What**: the rule, in one sentence.
- **Why**: what goes wrong without it.
- **Where**: the files that implement it. Read them, they are short.
- **How to apply it**: what you do in your own feature.

Contents:

1. [Django is the only writer](#1-django-is-the-only-writer)
2. [The browser talks only to the BFF](#2-the-browser-talks-only-to-the-bff)
3. [One business function per rule](#3-one-business-function-per-rule)
4. [One permission decision per concern](#4-one-permission-decision-per-concern)
5. [Never trust a client id](#5-never-trust-a-client-id)
6. [Provisional uploads](#6-provisional-uploads)
7. [The identity is never a model argument](#7-the-identity-is-never-a-model-argument)
8. [An asynchronous streaming relay](#8-an-asynchronous-streaming-relay)
9. [Errors are a contract](#9-errors-are-a-contract)
10. [Search and pagination happen on the server](#10-search-and-pagination-happen-on-the-server)
11. [Let the database enforce the invariants](#11-let-the-database-enforce-the-invariants)
12. [Background work: Celery, idempotent, one entry point](#12-background-work-celery-idempotent-one-entry-point)
13. [Tests at the right level](#13-tests-at-the-right-level)
14. [Configuration by environment, secrets never in code](#14-configuration-by-environment-secrets-never-in-code)
15. [Development and production containers](#15-development-and-production-containers)
16. [Checklist for a new feature](#checklist-for-a-new-feature)

---

## 1. Django is the only writer

**What.** Only Django writes to the database. The agent service reasons and returns an event stream. It has no
database connection string for your business data.

**Why.** An agent can be fooled by text it reads. If it could write to the database directly, a fooled agent would
bypass every rule. If every write goes through Django, a fooled agent can do at most what the signed-in user could do.

**Where.**

- `docs/architecture.md` (the three bricks).
- `microservices/agent-service/app/` has no Django model and no business table.
- `backend/apps/*/services.py` are the only functions that change business data.

**How to apply it.** A new agent capability is never "give the agent access to a table". It is a function in
`services.py` and an MCP tool that calls it (exercises 01 and 02).

The agent service may have its own storage for its own needs (the conversation memory of exercise 06 uses a
checkpointer table). That is state of the agent, not business data.

## 2. The browser talks only to the BFF

**What.** The browser calls Next.js routes (`frontend/app/api/*`). Those routes read an `httpOnly` cookie and call
Django with a `Bearer` token. The browser never sees a token and never calls Django or the agent directly.

**Why.** A token readable by JavaScript is stolen by any script injected in the page. An `httpOnly` cookie is not.
A single entry point also gives you one place for CSRF checks and for refreshing an expired access token.

**Where.**

- `frontend/lib/server-fetch.ts` (calls Django with the cookie, refreshes the token).
- `frontend/lib/bff-proxy.ts` (`makeProxyHandlers`: a whole proxy route in three lines) and
  `frontend/app/api/library/[...path]/route.ts` (an example of use).
- `frontend/lib/origin.ts` (CSRF check on write routes).
- `frontend/proxy.ts` (optimistic redirect of anonymous visitors; Next 16 name for what used to be `middleware.ts`).
- `frontend/features/assistant/server/runtime.ts` (the chat goes through the same door).

**How to apply it.** For a new API, add `app/api/<your_app>/[...path]/route.ts` with `makeProxyHandlers`. Do not
write `fetch("http://localhost:8500/...")` in a React component.

## 3. One business function per rule

**What.** A business rule lives in one function, in `services.py`. Its first parameter is the user. It raises a
business error with a stable `code`. It knows nothing about HTTP, DRF or the agent.

**Why.** Without this rule the same check is copied into the REST view, the admin, the mail channel and the agent
tool. The copies drift, and the agent ends up allowed to do what the page refuses. With one function, a human click
and an agent action can never disagree.

**Where.**

- `backend/apps/library/services.py`: `borrow_book(user, book_id)`, `create_book(user, ...)`, `LibraryError(code, message)`.
- `backend/apps/tasks/services.py`: `create_task(user, ...)`, `set_status(user, ...)`, `TaskError`.
- Callers: `apps/library/views.py` (maps `code` to an HTTP status in `ERROR_STATUS`), the Django admin, the mail
  channel (`apps/mailbox/processing.py` calls the agent, which calls tools), and your MCP tools.

Look at `borrow_book`: it locks the row (`select_for_update`), checks the rules in a fixed order, and raises
`no_copy_left` or `already_borrowed`. The REST view only translates the error to HTTP 409.

**How to apply it.** In your feature:

1. Write `services.py` first, with `user` as an explicit first parameter.
2. Raise one error class with `code` and `message`. Never raise a bare `ValueError` for a business refusal.
3. Test the service directly (no HTTP, no LLM).
4. The REST view and the MCP tool are thin wrappers: parse input, call the service, translate the result.

If you catch yourself writing `if book.copies < 1:` in a tool, stop and call the service.

## 4. One permission decision per concern

**What.** Each question "who may do this?" is answered in exactly one function. Everything else calls it.

| Question | The one function | File |
|---|---|---|
| Is this user an admin? | `is_library_admin(user)` | `backend/apps/users/roles.py` |
| Which role to show in the UI? | `role_of(user)` (`admin` or `reader`) | `backend/apps/users/roles.py` |
| May this request write the catalogue? | `IsLibraryAdminOrReadOnly` (calls `is_library_admin`) | `backend/apps/users/permissions.py` |
| Which loans can this user see? | `visible_loans(user)` | `backend/apps/library/services.py` |
| Which tasks can this user read / change? | `visible_tasks(user)` / `managed_tasks(user)` | `backend/apps/tasks/services.py` |
| Which documents can this user see? | `visible_documents(user)` | `backend/apps/documents/acl.py` |

**Why.** Permission bugs are leaks. When a rule exists in five places, one of the five is wrong. Search, file
download, preview and RAG must all hide the same documents. They do, because they all call `visible_documents`.

**Roles.** There are two: `admin` and `reader`, carried by Django groups. A user in no group is a reader (safe
default). The groups are created by the migration `apps/users/migrations/0002_role_groups.py`. A superuser counts as
admin for the checks, but the JWT API refuses to sign in a superuser: use the `admin` demo user for the app and
`root` only for `/admin/`.

**404, not 403.** A resource you may not see answers "not found". A 403 would confirm that the id exists.
See `get_queryset` filtering in the views and `_get_visible` in `apps/documents/views.py`.

**How to apply it.** Need a new rule ("only the project owner")? Add it to the `visible_*` or `managed_*` function of
your app and nothing else. Need a new role? Add it in `roles.py`. Never write `if user.username == "admin"`.

## 5. Never trust a client id

**What.** An id that comes from outside (a JSON body, a form, a tool argument chosen by the model) is not an
authorisation. For documents, `attachable_document(user, id)` is the only way to turn such an id into a `Document`:
it returns the document only if the user owns it.

**Why.** Without it, a user sends the id of somebody else's file in a form and attaches it to their own book, then
reads it. The same applies to an agent: a booby-trapped text can make the model pass any id.

**Where.** `backend/apps/documents/provisional.py` (`attachable_document`), used by
`apps/library/services.py::_attach_document` and `apps/tasks/services.py::attach_documents`.
Never write `Document.objects.get(pk=client_id)` in a service.

**How to apply it.** For every id you receive, ask: "which function proves the user may use this id?" For documents it
is `attachable_document`. For your own objects it is a `visible_*` or `managed_*` queryset filtered by the id:
`managed_tasks(user).filter(pk=task_id).first()`, then "not found" if `None`.

## 6. Provisional uploads

**What.** A form uploads its file before the object that will own it exists. The upload is provisional, and the
server makes it permanent inside the transaction that creates the object. Anything still provisional after its
deadline is purged.

**Why.** Between the upload and the "Save" click, anything can fail: the form is refused, the tab is closed, the
agent run is interrupted. If consistency depended on the browser (a cleanup call that may never come), you would
leak files and have rows pointing at nothing.

**The life cycle.**

```
1. POST /documents  provisional=1     -> Document row, expires_at = now + 24 h
2. POST /library/books {document_id}  -> services.create_book, in ONE transaction:
                                          attachable_document(user, id)   (is it yours?)
                                          provisional.confirm(document)   (expires_at = NULL)
                                          Book.objects.create(..., document=document)
3. (not saved)                        -> `manage.py purge_provisional_documents` deletes it after the deadline
```

`DELETE /documents/<id>?provisional=1` ("abandon") exists only as an accelerator: it removes a provisional upload
of the caller and never touches a confirmed document, and it always answers 204 so it cannot be used to probe ids.

**Where.**

- `backend/apps/documents/provisional.py`: `new_deadline`, `attachable_document`, `confirm`, `abandon`, `purge_expired`.
- `backend/apps/documents/lifecycle.py`: `is_attached` (walks the reverse relations of `Document`, so a new app that
  points at `Document` is taken into account without editing this file), `delete_document`, `delete_if_unattached`.
  The file is removed in `transaction.on_commit`, so a rollback never leaves a row pointing at a deleted file.
- `backend/apps/documents/management/commands/purge_provisional_documents.py`: the purge. The starter runs no
  Celery beat, so schedule it with cron. `DOCUMENT_PROVISIONAL_TTL_HOURS` sets the deadline (default 24).
- Browser side: `frontend/lib/document-upload.ts` (`uploadDocument`, `abandonUpload`) and the form field
  `frontend/components/document-field.tsx` (pick, upload, preview, remove).

**How to apply it.** To let your own object own a file: add a foreign key to `Document`, and in your service call
`attachable_document` then `confirm` inside `@transaction.atomic`. Do not write cleanup code: `is_attached` and the
purge already handle it. The same two calls work when an agent tool receives a document id.

## 7. The identity is never a model argument

**What.** Tools do not take a `user_id`. Django authenticates the user and stamps the identity on the run. The model
cannot choose it, the browser cannot choose it.

**Why.** If a tool is `borrow_book(user_id, book_id)`, the model picks `user_id`. A hidden instruction in a document
("borrow every book for user 1") would then act for somebody else.

**Where.**

- `backend/apps/chat/services/agui.py::prepare_run`: sets `forwardedProps.user_id` from `request.user`, drops
  everything else the client sent in `forwardedProps` except `command.resume`, and namespaces the thread id as
  `"<user id>:<client thread id>"`.
- Exercise 02 adds the signed delegation token that carries the identity to the MCP server.

**How to apply it.** In every MCP tool, get the user from the verified request context (exercise 02), never from the
arguments. Review each new tool signature with one question: "is there a parameter the model could use to act as
somebody else?"

## 8. An asynchronous streaming relay

**What.** The chat gateway is an `async` view that relays the agent's stream frame by frame.

**Why.** Under ASGI, Django consumes a synchronous generator entirely before it sends the first byte. A normal
`StreamingHttpResponse` fed by a `def` generator therefore looks fine in tests and shows the whole answer at once in
production. Streaming needs an `async` generator end to end.

**Where.**

- `backend/apps/chat/views.py`: `async def stream()` inside `AgentAguiView.post`.
- `backend/apps/chat/services/agui.py`: `stream_run` (async), `StreamTracker` (cuts the byte stream into SSE frames
  and tracks the state of the run).
- `backend/apps/core/proxy.py`: `async_proxy_stream`.
- `backend/config/asgi.py`: Django runs under ASGI, wrapped in a small Starlette app (it also serves the admin's
  static files, which uvicorn does not serve by itself).

The same gateway is reused by clients that cannot stream: `run_to_completion` / `run_turn_sync` consume the whole
stream (the mail channel uses them). One gateway, one set of identity rules.

**How to apply it.** Never call a blocking function (`requests.get`, a heavy ORM loop) inside the relay. If you add a
hook after the run (save the transcript, make a title), do it after the stream ends and hand the heavy part to
Celery (exercise 06).

## 9. Errors are a contract

**What.** Every error leaves the API as `{"error": "<readable message>", "code": "<stable_code>"}`. The `code` is for
programs. The `error` is for people. A technical message (a stack trace, a provider error with a key in it) is logged
and never returned.

**Why.** The front end must be able to react to a refusal (`no_copy_left` shows a different message than
`already_borrowed`). The agent must be able to read a tool refusal and explain it. And users must never see
`litellm.RateLimitError: ... sk-...`.

**Where.**

- `backend/apps/core/exceptions.py`: the DRF handler. Unknown exceptions are logged with their trace and returned as a
  generic 500.
- `backend/apps/library/views.py`: `ERROR_STATUS` maps a service `code` to an HTTP status.
- Agent runs: `friendly_error` in `apps/chat/services/agui.py` rewrites a provider's raw `RUN_ERROR` into a sentence
  ("The AI provider is saturated (quota reached)..."). A transport failure or a stream that closes without a terminal
  event becomes a valid `RUN_ERROR` frame (`_transport_error_frame`, `_incomplete_stream_frame`).
- Browser: `frontend/features/assistant/ui/assistant-chat.tsx` listens to the agent and shows a card with a "Try
  again" button. The pure message logic is in `features/assistant/core/run-error.ts` (with a test).

**How to apply it.**

- A new business refusal: add a `code` to your error class and a line to your `ERROR_STATUS`.
- A new provider failure you want to explain: add a rule to `_ERROR_RULES` in `agui.py`. The card does not change.
- A tool returns the same shape to the model: `{"ok": false, "code": "...", "error": "..."}` (exercise 02).

## 10. Search and pagination happen on the server

**What.** Filtering, sorting, searching and paging run in the database (or the search engine), and the browser asks
for one page at a time.

**Why.** If the browser downloads everything and filters it, the page works with 20 demo rows and breaks with 20 000.
It also leaks: the browser would receive rows the user has no reason to see. And a filter done in the browser applies
only to the page that was loaded.

**Where.**

- `backend/apps/core/pagination.py`: `EnvelopePagination` (`{count, next, previous, results}`, explicit `page_size`,
  a 400 `invalid_page_size` instead of silent clamping).
- `backend/apps/library/services.py::search_books` (filter in SQL, `available` computed by an annotation).
- `backend/apps/documents/search.py`: Typesense first, Postgres full-text search as fallback, and every hit is
  re-checked with `visible_documents` before being served.
- `frontend/lib/use-server-table.ts` and `frontend/components/data-table.tsx`: the table sends `q`, `page` and sort
  to the API.

**How to apply it.** A list endpoint takes its filters as query parameters and passes them to a service function that
returns a queryset. A tool that lists things (`search_books`) calls the same function and returns at most N results
(say 20) with a total count, so the prompt stays small.

## 11. Let the database enforce the invariants

**What.** A rule that must always be true is a database constraint, trigger or index, not only a Python `if`.

**Why.** Python checks can be bypassed by a second code path, a race between two requests, a bulk insert or a bug.
The database cannot be bypassed.

**Where (each one is in the code, read it).**

| Invariant | Mechanism | File |
|---|---|---|
| A user cannot hold the same book twice | `UniqueConstraint(..., condition=Q(returned_at__isnull=True))` | `apps/library/models.py` |
| Two people cannot take the last copy | `select_for_update()` inside `@transaction.atomic` | `apps/library/services.py::borrow_book` |
| A task has one attachment per document | `UniqueConstraint` | `apps/tasks/models.py` |
| A vector always records the model that made it | `CheckConstraint` `chunk_embedding_has_model` | `apps/documents/models.py` |
| A chunk's last page is not before its first | `CheckConstraint` `chunk_pages_consistent` | `apps/documents/models.py` |
| The full-text column always matches the text | a Postgres trigger on `INSERT/UPDATE` | `apps/documents/migrations/0002_chunks_and_provisional.py` |
| Fast full-text and vector search | GIN index on `tsv`, HNSW index with `vector_cosine_ops` | `apps/documents/models.py` |

The trigger is worth a note: Django cannot compute a `tsvector` at insert time, and a `GENERATED` column cannot
include the `heading_path` array. A trigger fills `tsv` for every write, including `bulk_create` and raw SQL, so no
Python code can forget it.

The HNSW index uses `vector_cosine_ops`. The operator you query with must match the index operator class, otherwise
Postgres silently ignores the index. The starter queries with cosine distance (exercise 07).

**Why PostgreSQL only (no SQLite).** pgvector (`VectorField`), `ArrayField`, `SearchVectorField`, partial unique
indexes and row locks do not exist in SQLite. A test suite on SQLite would test a different database than the one you
run. So there is no fallback: `config/settings/base.py` builds `DATABASE_URL` from the `POSTGRES_*` variables and
fails loudly if none is set. Tests run on Postgres too (see section 13).

**How to apply it.** For each rule you write in a service, ask "what happens if two requests run it at the same
time, or if someone calls `bulk_create`?" If the answer is "it breaks", add the constraint or the lock.

## 12. Background work: Celery, idempotent, one entry point

**What.** Slow work runs in a Celery task, started from one function, and can be run twice without harm.

**Why.** A 40-page PDF must not hold an HTTP request open. A task can fail and be retried, or be delivered twice. If
running it twice duplicates data, you have a bug that only appears under load.

**Where.** `backend/apps/documents/tasks.py`.

- Entry point: `schedule_processing(document)` queues the task with `transaction.on_commit`, so the worker never
  runs before the row is visible. If the broker is down it processes inline instead of losing the document.
- The task `documents.process_document` extracts text, then `save_chunks` **replaces** the chunks of the document
  (delete then insert in one transaction, never append), so a retry leaves no duplicates.
- A missing document returns `"missing"` instead of raising (it may have been deleted before the worker ran).
- `embed_chunks(document)` is the hook of exercise 07 (RAG).
- Settings: JSON serializer only, time limits, `CELERY_TASK_ALWAYS_EAGER=True` in tests so tasks run inline.

**How to apply it.** Write the task as "make the state correct" rather than "do the next step". Pass ids, not
objects. Give it one public entry function and call that from views, tools and commands.

## 13. Tests at the right level

**What.** Test the service functions and the API against a real PostgreSQL. Use a fake model for the agent. Do not
call a real LLM in tests.

| Level | What it proves | Example |
|---|---|---|
| Service | The rule, and every refusal, with no HTTP | `apps/library/tests/test_library.py::TestRules` |
| API | Permissions and status codes (two users: one must not see the other's data) | same file, `TestApi` classes; `apps/tasks/tests/test_tasks.py` |
| Roles | The two roles behave as documented | `apps/users/tests/test_roles.py` |
| Documents | ACL, provisional life cycle, chunking, search | `apps/documents/tests/` |
| Gateway | Identity stamping, error rewriting, streaming | `apps/chat/tests/test_agui_gateway.py` |
| Agent | A fake model produces an answer or an interrupt, no API key | `microservices/agent-service/tests/test_agent_api.py` |

**How it runs.**

- `backend/conftest.py` gives each test its own storage folder, turns Celery eager, turns Typesense off, uses a fast
  password hasher, and runs `transaction.on_commit` callbacks immediately (they never fire inside a test
  transaction otherwise). Fixtures: `make_user("bob", role="reader")`, `admin`, `bob`, `library_admin`, `reader`,
  `client_for(user)`.
- pytest-django creates a throw-away `test_<db>` database next to yours and drops it. Your data is never touched.
- Needs Postgres: `make infra`, then `make test-backend`.

**How to apply it.** For each new service function write: the success test, one test per refusal code, and one
two-user test (a user must not see or change the other's object). Write the service test before the tool.

## 14. Configuration by environment, secrets never in code

**What.** Everything that changes between machines is an environment variable, read in `config/settings/base.py`
with `python-decouple`. Secrets are never committed.

**Where.**

- `.env.example` is the public template, `.env` is ignored by git, and CI scans for leaked secrets (gitleaks).
- `backend/config/settings/{base,dev,prod}.py`: `prod` refuses to start with a missing or default secret.
- `INTERNAL_TOKEN` (Django to agent) is compared in constant time and the agent refuses to start without it in
  production.
- One model setting set for every provider: `LLM_MODEL`, `LLM_API_KEY`, `LLM_API_BASE` (LiteLLM).
- Switches: `OTP_ENABLED`, `LDAP_AUTH_ENABLED`, `TYPESENSE_ENABLED`, `CELERY_TASK_ALWAYS_EAGER`.
- Sizes that are baked into the database: `EMBEDDING_DIMENSIONS` (see exercise 07).

**How to apply it.** A new setting gets a default in `base.py`, a commented line in `.env.example`, and a line in the
docs. Never read `os.environ` in the middle of a function.

## 15. Development and production containers

**What.** One `docker-compose.yml` describes the stack as it runs in production (code baked into the images). A
second file, `docker-compose.override.yml`, is loaded automatically by `docker compose` and changes only what a
developer needs: it mounts your code and enables reload.

**Why.** You edit code without rebuilding images, and the production file stays free of development shortcuts.

**Where.**

- `docker-compose.yml`: `pgvector/pgvector:pg16` (Postgres 16 plus the `vector` extension), Redis, Typesense,
  Mailpit, GreenMail, backend, Celery worker, mail watcher, agent, frontend, with healthchecks and
  `depends_on: condition: service_healthy`.
- `docker-compose.override.yml`: bind mounts and `UVICORN_RELOAD`. The container keeps its own virtualenv
  (`/app/.venv` anonymous volume) because a venv cannot be shared between your host and a Linux container.
- Production-like run: `make prod` (= `docker compose -f docker-compose.yml up -d --build --wait`).
- Native development: `make infra` starts only Postgres, Redis, Typesense and Mailpit; you run backend, agent and
  frontend on your machine.

## Checklist for a new feature

Copy this list into your pull request and tick it.

**Backend**

- [ ] The rule is a function in `services.py`, with `user` as first parameter and a business error with a `code`.
- [ ] "Who may do this?" is answered by an existing `visible_*` / `managed_*` / `is_library_admin`, or by one new
      function, never inline.
- [ ] Every id received from outside is checked (`attachable_document`, or a filtered queryset), never fetched by
      bare `pk`.
- [ ] A resource the user may not see answers 404.
- [ ] Invariants are constraints or locks, not only `if` statements. The migration is committed.
- [ ] Slow work is a Celery task, safe to run twice, started from one function.
- [ ] Lists are paginated and filtered on the server.
- [ ] Tests: success, each refusal, and a two-user test. They run on Postgres.

**Agent**

- [ ] The tool calls the service. It has no identity parameter.
- [ ] A write tool is behind human validation (exercise 03).
- [ ] The tool returns `{"ok": ..., "code": ..., "error": ...}` and never raises on a business refusal.
- [ ] The tool returns a bounded amount of data.
- [ ] Text read by the agent (documents, tool results) is treated as data (see `docs/security.md`).
- [ ] An agent test with a fake model checks the tool is called, or that the run is interrupted.

**Frontend**

- [ ] The browser calls a BFF route, never Django or the agent.
- [ ] A table, a form, a dialog or a document preview that already exists in `frontend/components` is reused.
- [ ] A role-dependent button is hidden for the roles that cannot use it (and the server refuses them anyway).
- [ ] A deletion is confirmed in a `ConfirmDialog`.
- [ ] Errors from the API show the `error` message.

**Operations**

- [ ] New settings have a default, a line in `.env.example` and a line in the docs.
- [ ] No secret in the repository.
- [ ] `make test` passes.
