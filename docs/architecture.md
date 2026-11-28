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

## Documents

Upload → file stored under its **hash** (the same content occupies the disk once) → Celery task
`documents.process_document` (text extraction, Typesense indexing) → search. Django stays **the only authority**: every
Typesense result is re-checked in the database before being served.

## Where to put what when you add a feature

| You want... | You touch... |
|---|---|
| A business rule | `backend/apps/<app>/services.py` (never in the view, never in the tool) |
| An API | `serializers.py`, `views.py`, `urls.py` of your app |
| A page | `frontend/app/(app)/<page>/page.tsx` + a route `app/api/<app>/[...path]/route.ts` (1 file: `makeProxyHandlers`) + one line in `frontend/config/navigation.ts` (sidebar **and** global search) |
| An agent action | an MCP tool that calls your `services.py` (exercises 1-2) |
| A confirmation before an action | human in the loop (exercise 3) |

## Decisions worth knowing

- **No ORM on the agent side.** The agent has no database connection string.
- **UUIDs** as primary keys: no identifier enumeration.
- **SQLite by default in tests, PostgreSQL for real**: the library's concurrency test only makes sense on PostgreSQL.
- **Typesense is optional**: without it, search goes through the database (`icontains`).
- **One document preview** (`DocumentPreviewDialog`) and **one table** (`DataTable`): extend them, do not recreate them.
