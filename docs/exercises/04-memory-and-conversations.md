# Exercise 4 — Memory and conversations

**Goal**: a **list of conversations** in the chat (resume an old thread, start a new one), an **automatically generated
title**, and a memory that **survives an agent restart**.

## Where the starter stands

- The agent's memory is in **RAM** (`InMemorySaver`): restart `agent-service` and everything is forgotten.
- The chat is a **single session**: a random thread id every time the page opens.
- Django already **prefixes** the thread with the user id (`"<user_id>:<thread>"`): two users never get mixed up.

## Global steps

1. **Persist the agent's memory**: replace `InMemorySaver` with a PostgreSQL checkpointer
   (`langgraph-checkpoint-postgres`, `AsyncPostgresSaver`). It needs a dedicated connection string, and on Windows
   `run.py` already forces the right event loop for async `psycopg`.
2. **A `Conversation` model in Django**: `user`, `title`, `last_message_at`, `created_at`. The conversation `id`
   **is** the `threadId`.
3. **Create it on the first run** (in `AgentAguiView`), checking it belongs to the user (an id of another user → 404).
   Update `last_message_at`.
4. **API**: `GET /api/v1/chat/conversations` (most recent first, mind the `NULL`s, see the hint), `PATCH` to rename,
   `DELETE` (soft delete if you want to be able to restore).
5. **Automatic title**: after the run ends, start a **Celery task** that asks the model for a short title from the first
   message; failing that, the first 8 words. The hook is already marked in `apps/chat/views.py`
   ("Exercise 4 hooks in here").
6. **Front**: a side panel (list), a "New conversation" button, and the `threadId` taken from the URL (`?c=<id>`). A new
   conversation is a **draft** (nothing in the database) until the first message.

## Hints

<details><summary>PostgreSQL sorts NULLs first in descending order</summary>

`order_by("-last_message_at")` puts never-used conversations **before** recent ones. Use
`F("last_message_at").desc(nulls_last=True)`.
</details>

<details><summary>The title arrives after the stream ends</summary>

It is generated in the background: re-read the list after a few seconds (for example at 0, 3 and 9 s) instead of
waiting inside the chat request.
</details>

<details><summary>A growing memory is expensive</summary>

Every turn sends the history back to the model. Think about a **rolling summary** (a second mini-agent) and keep only
the latest raw messages. The front's `messageFilter` already sends only the last message: history lives server-side.
</details>

## Success criteria

- [ ] Restart the agent: the conversation continues ("what is my name?" answers correctly).
- [ ] `bob` does not see, and cannot open, `admin`'s conversations (dedicated test).
- [ ] The title appears by itself, without slowing down the answer.
- [ ] A browser refresh does not switch conversation.
