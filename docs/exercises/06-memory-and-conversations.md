# Exercise 06: Memory and conversations

**Goal.** A **list of conversations** in the chat (resume an old thread, start a new one), an **automatically
generated title**, and a memory that **survives an agent restart**.

**Effort.** 5 to 8 hours. **Prerequisite.** The chat works. Independent of exercises 01 to 05, but it makes the
pauses of exercise 03 survive a restart.

> The code comments that point here say "Exercise 6" (`apps/chat/views.py`, `app/agent.py`,
> `assistant-chat.tsx`).

## What you will learn

- The difference between the agent's memory (a checkpointer) and the app's conversation list (Django models).
- How to key everything by user so two users never mix.
- How to run slow work (a title) in Celery after the stream ends, without slowing the answer.
- A classic PostgreSQL trap: `NULL` ordering.

## Where the starter stands

- The agent's memory is in RAM (`InMemorySaver` in `microservices/agent-service/app/agent.py`). Restart
  `agent-service` and everything is forgotten.
- The chat is a single session: `AssistantChat` creates a random thread id when the page opens.
- Django already prefixes the thread with the user id (`prepare_run`: `"<user id>:<thread>"`). Two users never share
  a thread.

## Provided vs what you write

| Already in the repo | You write |
|---|---|
| `prepare_run` namespacing, `RunState.assistant_text` (the final answer text), `run_to_completion` | the `Conversation` model, its API |
| The marked place in `AgentAguiView.post` after the stream ends (`# Exercise 6 (memory and conversations) hooks in here`) | the hook that saves and starts the title task |
| Celery and Redis running (`make up`), `apps/documents/tasks.py` as a model of a task | a `chat.make_title` task |
| `psycopg` and the event loop fix in `agent-service/run.py` (Windows) | the Postgres checkpointer |
| `AssistantChat` (`useState` thread id) | a conversation panel and a thread id from the URL |

## Steps

### 1. Persist the agent's memory

Replace `InMemorySaver` with a PostgreSQL checkpointer (`langgraph-checkpoint-postgres`, `AsyncPostgresSaver`).
It needs its own connection string, and a one-time `setup()` that creates its tables. Put the string in the agent's
settings (`app/config.py`), not in code. Check the current constructor and `setup` call in the LangGraph docs
(persistence page) for your installed version.

The checkpointer is keyed by `thread_id`, which Django already namespaces by user.

### 2. A `Conversation` model in Django

```python
# backend/apps/chat/models.py (skeleton)
class Conversation(TimeStampedModel):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations")
    title = models.CharField(max_length=120, blank=True)
    last_message_at = models.DateTimeField(null=True, blank=True)
```

The conversation `id` (a UUID) **is** the thread id the browser sends. Add `apps.chat` migrations
(`uv run python manage.py makemigrations chat`).

### 3. Create it on the first run

In `AgentAguiView`, after `prepare_run`, look up the conversation by the client's thread id **and the user**.
If it does not exist, create it. If the id belongs to another user, answer 404 (not 403).

```python
conversation = Conversation.objects.filter(pk=client_thread_id, user=request.user).first()
```

Why: the same rule as everywhere else, "an id from the client is not an authorisation"
([system design, section 5](../system-design.md#5-never-trust-a-client-id)).

Careful: the view is async. ORM calls inside an `async def` need `sync_to_async` (or the async ORM methods such as
`afirst()`). Do the database work before the stream starts, and in the hook after it.

### 4. The API

Put the business functions in `apps/chat/services.py` with `user` first (`list_conversations(user)`,
`rename(user, id, title)`, `delete(user, id)`), and thin views on top:

- `GET /api/v1/chat/conversations`: most recent first.
- `PATCH /api/v1/chat/conversations/<id>`: rename.
- `DELETE /api/v1/chat/conversations/<id>`: delete (soft delete if you want restore).

Use `EnvelopePagination` (`apps/core/pagination.py`). Add a BFF route `app/api/chat/[...path]/route.ts` with
`makeProxyHandlers` (see how `app/api/library/[...path]/route.ts` does it).

### 5. Automatic title

After the stream ends, start a **Celery task**. Pass the conversation id, not the objects. The task asks the model
(or a small prompt) for a title from the first user message. If it fails, use the first 8 words. Make it
idempotent: if the title is already set, do nothing. Same pattern as `documents.process_document`
([system design, section 12](../system-design.md#12-background-work-celery-idempotent-one-entry-point)).

`RunState.assistant_text` holds what the agent said during the run. The first user message is in the payload.

### 6. Front end

- A side panel with the list (use `useServerTable` or a simple fetch with `apiJson`).
- A "New conversation" button. A new conversation is a **draft**: the browser makes the UUID, nothing is saved until
  the first message.
- The thread id taken from the URL (`?c=<id>`), so a refresh does not switch conversation.
- Re-read the list a few seconds after the first answer (for example at 0, 3 and 9 s) to catch the generated title.

Keep this in `features/assistant/` and respect its boundary rule (see its README): no import of the app's own
components other than `ui`, so the module stays reusable.

## Hints

<details><summary>PostgreSQL sorts NULLs first in descending order</summary>

`order_by("-last_message_at")` puts never-used conversations before recent ones. Use
`F("last_message_at").desc(nulls_last=True)`.
</details>

<details><summary>The title arrives after the stream ends</summary>

It is generated in the background. Re-read the list after a few seconds instead of waiting inside the chat request.
</details>

<details><summary>A growing memory is expensive</summary>

Every turn sends the history back to the model. Think about a rolling summary (a second small call) and keep only
the latest raw messages. The front end already sends only the last message: history lives on the server.
</details>

<details><summary>My Postgres checkpointer cannot connect in Docker</summary>

Inside Docker the host is `postgres`, not `localhost`. The agent needs its own `DATABASE_URL`-like variable in
`docker-compose.yml`. Give it a separate database or schema if you do not want its tables next to Django's.
</details>

## How to test

- Service tests (`apps/chat/tests/`): list is per user, rename and delete refuse another user's conversation,
  `last_message_at` ordering puts a never-used conversation last.
- API test with two users: `bob` gets 404 on `admin`'s conversation.
- Task test: `CELERY_TASK_ALWAYS_EAGER` is on in tests (`conftest.py`), so call the task and assert the title. Test
  the fallback (first 8 words) when the model call raises.
- By hand: tell the agent your name, restart `agent-service` (`docker compose restart agent-service`), ask "what is my
  name?".

## Success criteria

- [ ] Restart the agent: the conversation continues.
- [ ] `bob` does not see and cannot open `admin`'s conversations (tested).
- [ ] The title appears by itself, without slowing the answer.
- [ ] A browser refresh does not switch conversation.
- [ ] A new conversation is not in the list until it has a message.

## Going further

- Rolling summary of old messages.
- Per-conversation "stop" and "regenerate".
- Feedback buttons (thumbs up or down) stored per message.
- Delete a conversation and purge its checkpoints.

## Official docs

- LangGraph persistence: <https://docs.langchain.com/oss/python/langgraph/persistence>
- Celery: <https://docs.celeryq.dev>

Next: [exercise 07, RAG over documents](07-rag-over-documents.md).
