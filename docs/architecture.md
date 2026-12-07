# Architecture

## The three bricks

```
┌─────────────┐   httpOnly cookie    ┌───────────────────────┐   Bearer JWT    ┌──────────────────────────┐   X-Internal-Token   ┌────────────────┐
│ Browser     │ ───────────────────▶ │ Next.js  (the "BFF")   │ ──────────────▶ │ Django                    │ ───────────────────▶ │ agent-service   │
│ React       │ ◀─────────────────── │ /api/* routes          │ ◀────────────── │ DRF · permissions · rules │ ◀─────────────────── │ LangGraph + LLM │
└─────────────┘   pages + JSON/SSE   └───────────────────────┘   JSON + SSE     │ Postgres · Redis · Celery │   AG-UI stream (SSE) └────────────────┘
                                                                                  │ Typesense                 │
                                                                                  └──────────────────────────┘
```

**Why three bricks?** To separate what is *sensitive* from what is *experimental*.

| Brick | Responsibility | What it never does |
|---|---|---|
| **Django** | Data, permissions, business rules, tokens, quotas | Call a language model on the path of a normal request |
| **agent-service** | Reason, pick a tool, write an answer | Write to the database, know a password or a user token |
| **Next.js** | Pages, session cookies, JSON/SSE relay | Let the browser talk to Django or the agent; store a token readable by JavaScript |

The guiding thread: **the model proposes, Django decides.** An agent tool never bypasses a rule: it calls the same
function (`services.py`) as the REST API, with the user's identity.

## The path of a chat message

1. `CopilotChat` (browser) sends the message to `/api/copilotkit` (a Next route).
2. The route reads the `access` cookie, checks it is not expired, and calls Django `POST /api/v1/chat/agui` with an
   `Authorization: Bearer`.
3. Django (`apps/chat`) **authenticates, rate-limits, then rewrites the request**: it imposes
   `threadId = "<user id>:<client id>"` and `forwardedProps.user_id`. The client chooses none of that.
4. Django relays to `agent-service` **frame by frame** (an asynchronous relay, otherwise nothing would show before the
   end of the answer), adding `X-Internal-Token`.
5. The agent answers with a stream of [AG-UI](https://docs.ag-ui.com) events (`TEXT_MESSAGE_CONTENT`, `RUN_FINISHED`...).
   A failure or a timeout becomes a **valid, readable** `RUN_ERROR` frame; the provider's raw error is never returned
   to the client (it can contain a key).

The **e-mail channel** (`apps/mailbox`) is *another client of the same agent*: same identity rules, but the stream is
consumed entirely (`run_turn_sync`) and then sent by e-mail.

## Authentication

- Sign-in `POST /api/v1/auth/login` → access JWT (15 min) + refresh JWT (5 days, **rotation** + blacklist).
- A weekly **session end** caps every token; **"sign everybody out"** is an admin action (global generation bumped).
- Optional: **LDAP** directory (`LDAP_AUTH_ENABLED`) and **e-mail OTP** (`OTP_ENABLED`).
- Tokens **never** reach the browser's JavaScript: they live in `httpOnly` cookies set by the BFF. `proxy.ts` (Next 16,
  replaces `middleware.ts`) only does *optimistic* checks on those cookies.

## Roles

Two roles, carried by Django groups (`backend/apps/users/roles.py`):

| Role | Can |
|---|---|
| `admin` | Manage the catalogue (create, edit, delete books and their files), read every loan and every task. |
| `reader` | Browse and search the catalogue, borrow and return books, manage their own projects and tasks. A signed-in user in no group is a reader. |

One function decides: `is_library_admin(user)`. `role_of(user)` is what `/auth/me` returns, and the front end only uses it
to hide buttons (`frontend/lib/use-role.ts`). Django enforces every rule anyway. Details:
[system design, section 4](system-design.md#4-one-permission-decision-per-concern).

## Data model

```
User ──< Project ──< Task ──< TaskAttachment >── Document ──< DocumentChunk
 │                                                  ▲  ▲
 │                                                  │  └── Book.document (SET_NULL, optional)
 ├──< Loan >── Book ────────────────────────────────┘
 └──< Document (owner)                 Document.expires_at: NULL = permanent, a date = provisional
```

| Model | App | Notes |
|---|---|---|
| `Book` | `library` | `copies`; availability is computed (`copies` minus loans not returned). One optional `document` (the book's file). |
| `Loan` | `library` | A partial unique constraint: one active loan per user and book. |
| `Project`, `Task` | `tasks` | A task belongs to a project, a project to its owner. |
| `TaskAttachment` | `tasks` | Links a task to a document. Its reverse name `task_attachments` is used by the document ACL. |
| `Document` | `documents` | The file's metadata and extracted text; `owner`; `status` (`PENDING`, `READY`, `FAILED`); `expires_at` (provisional); `embedding` (optional). |
| `DocumentChunk` | `documents` | A citable fragment: text, pages, heading path. `tsv` (full text, filled by a Postgres trigger) and `embedding` (pgvector, filled by you in exercise 07). |

All models inherit `TimeStampedModel` (UUID primary key, `created_at`, `updated_at`). The database is PostgreSQL
with the `vector` extension (image `pgvector/pgvector:pg16`). There is no SQLite fallback.

## Documents

Upload → file stored under its **hash** (the same content occupies the disk once) → Celery task
`documents.process_document` (text extraction, cut into chunks, `embed_chunks` hook, Typesense indexing) → search.
Django stays **the only authority**: `visible_documents(user)` (`apps/documents/acl.py`) is the one function that says
who sees which document, and every Typesense result is re-checked against it before being served.

A user sees a document if they own it, if it is attached to a book (the catalogue is public to signed-in users), or if
it is attached to a task they can see. Search never returns a provisional upload.

## Request flows

### Upload a file and attach it (a book or a task)

```
1  Browser   picks a file in DocumentField
2  Browser   uploadDocument(file)  ->  POST /api/documents (BFF)  ->  POST /api/v1/documents  provisional=1
3  Django    stores the blob, creates Document(expires_at = now + 24 h, status PENDING), queues processing on commit
4  Browser   the user fills the rest of the form and saves:  POST /api/library/books { ..., document_id }
5  Django    services.create_book(user, ...) in ONE transaction:
             attachable_document(user, id) -> provisional.confirm(document) -> Book.objects.create(document=...)
6  Celery    process_document: extract text -> save_chunks -> embed_chunks -> index
   (if the user cancels: abandonUpload(id) = DELETE /documents/<id>?provisional=1; if the tab dies: the purge
    command removes the expired upload)
```

### A chat message

```
1  Browser   CopilotChat -> POST /api/copilotkit (BFF route)
2  BFF       reads the httpOnly `access` cookie -> POST /api/v1/chat/agui with Bearer
3  Django    authenticates, throttles, prepare_run: stamps user_id, thread = "<user id>:<thread>", drops other forwardedProps
4  Django    async relay -> agent-service /api/v1/agui/stream  (X-Internal-Token)
5  Agent     the model answers or calls a tool; a tool is an MCP call back to Django (exercises 01-02)
6  Agent     an AG-UI event stream: TEXT_MESSAGE_CONTENT, TOOL_CALL_*, RUN_FINISHED (or an interrupt outcome, exercise 03)
7  Django    relays frame by frame; a provider error becomes a readable RUN_ERROR (friendly_error)
8  Browser   renders text, tool results (exercise 04) and a run error card with "Try again"
```

## Where to put what when you add a feature

| You want... | You touch... |
|---|---|
| A business rule | `backend/apps/<app>/services.py` (never in the view, never in the tool) |
| A permission rule | the `visible_*` / `managed_*` function of the app, or `apps/users/roles.py` for a role |
| An API | `serializers.py`, `views.py`, `urls.py` of your app |
| A page | `frontend/app/(app)/<page>/page.tsx` + a route `app/api/<app>/[...path]/route.ts` (1 file: `makeProxyHandlers`) + one line in `frontend/config/navigation.ts` (sidebar **and** global search) |
| A file on your object | a foreign key to `Document`, `attachable_document` + `confirm` in your service, `DocumentField` in the form |
| An agent action | an MCP tool that calls your `services.py` (exercises 01-02) |
| A confirmation before an action | human in the loop (exercise 03) |
| A nicer display of a tool result | a renderer in the chat (exercise 04) |
| Search by meaning in documents | `embed_chunks` and hybrid search (exercise 07) |

## Decisions worth knowing

- **No ORM on the agent side.** The agent has no database connection string for business data.
- **UUIDs** as primary keys: no identifier enumeration.
- **PostgreSQL only, tests included.** The schema uses pgvector, `ArrayField`, a full-text trigger, partial unique
  indexes and row locks. SQLite has none of them, and a test suite on another engine would prove nothing.
- **Typesense is optional**: without it, search goes through the database (Postgres full text on the chunks).
- **One document preview** (`DocumentPreviewDialog`), **one table** (`DataTable`), **one file field** (`DocumentField`):
  extend them, do not recreate them.
- **A 404, not a 403**, for what you may not see.

The practices behind these decisions, with the files that implement them: [`system-design.md`](system-design.md).
