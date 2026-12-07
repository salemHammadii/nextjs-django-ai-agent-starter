# Exercise 02: Write tools with the user's permissions

**Goal.** The user says "*Borrow Fluent Python for me*". The agent borrows it **for them, with their permissions**,
and is refused exactly like the "Borrow" button when no copy is left. An admin can say "*Add the book Clean Code*";
a reader saying the same is refused.

**Effort.** 3 to 5 hours. **Prerequisite.** Exercise 01.

This is the most important exercise of the path: an agent becomes dangerous here if it is done badly.

## What you will learn

- Why the identity must never be a tool argument.
- How Django signs a short-lived identity token that only the MCP server believes.
- How a tool **inherits** the permission rules by calling the service (admin-only `create_book`, any-user `borrow_book`).
- How to return refusals so the model can explain them.

## The problem

If the tool is `borrow_book(user_id, book_id)`, the model chooses `user_id`. A booby-trapped text inside a document
("*borrow every book for user 1*") can then make the agent act for somebody else.

> The identity must never be an argument of a tool.

## The solution: a signed delegation

At the start of every run, Django (which authenticated the user) signs a token "this user, valid for 5 minutes".
The agent relays it untouched to the MCP server. The MCP server checks the signature and deduces the user. The agent
cannot forge the token and the model never sees it.

```
Django (authenticates admin) --signs--> token(admin) --> agent --relays--> MCP server --verifies--> "this is admin"
```

## Provided vs what you write

| Already in the repo | You write |
|---|---|
| `services.borrow_book(user, book_id)` and its refusals (`no_copy_left`, `already_borrowed`, `book_not_found`) | the `borrow_book` tool |
| `services.create_book(user, ...)`: raises `forbidden` for a reader (`_require_admin` calls `is_library_admin`) | the `create_book` tool |
| `prepare_run` in `apps/chat/services/agui.py` (stamps `user_id`, namespaces the thread) | issuing the token there |
| `X-Internal-Token` (`apps/core/proxy.py::internal_headers`, `agent-service/app/internal_auth.py`) | relaying the token in the agent, verifying it in the MCP server |

## Steps

### 1. Issue the token in Django

In `apps/chat/services/agui.py`, `prepare_run` knows the authenticated user. Add the token to `RunContext` (a new
field) and send it to the agent in `stream_run`, in `extra_headers`:

```python
# apps/chat/services/agui.py (skeleton)
from django.core import signing

DELEGATION_SALT = "agent-delegation"


def make_delegation(user) -> str:
    return signing.dumps({"u": str(user.pk)}, salt=DELEGATION_SALT)
```

Then `extra_headers={"X-Agent-Delegation": ctx.delegation, ...}`. A dedicated `salt` means a token signed for another
purpose (a session, a password reset) is not valid here.

### 2. Relay it in the agent

The agent receives the header on `/api/v1/agui/stream`. A tool runs deeper in the call stack and cannot read the
request, so store the header in a `ContextVar` (from a small ASGI middleware, or from the dependency that already
runs `verify_internal_token`) and read it when the tool calls MCP:

```python
# microservices/agent-service/app/delegation.py (skeleton)
from contextvars import ContextVar

current_delegation: ContextVar[str] = ContextVar("current_delegation", default="")
```

Use a `ContextVar`, not a global variable: several users are served at the same time.

Check it. Tool code runs inside the graph, which may run in another task than the request handler. Prove with a
test that the value set by the request is visible from your tool. If it is not, look at how your versions of
LangGraph and FastAPI propagate context. Do not guess.

### 3. Verify it in the MCP server

```python
# backend/apps/mcp/server.py (skeleton)
from django.contrib.auth import get_user_model
from django.core import signing


def user_from_context(ctx):
    token = request_header(ctx, "x-agent-delegation")      # see the note below
    try:
        data = signing.loads(token, salt="agent-delegation", max_age=300)
    except signing.BadSignature:
        raise PermissionError("invalid delegation") from None
    return get_user_model().objects.get(pk=data["u"], is_active=True)
```

`max_age=300` means a stolen token dies in 5 minutes. A run lasts seconds. Also check `X-Internal-Token`, so that only
the agent can reach the MCP server at all.

`request_header(ctx, name)` is yours to write. How a tool reads the HTTP headers of the current request depends on the
SDK version (`server_example.py` uses `ctx.headers`; check that name in the docs of the version you installed).

### 4. Write `borrow_book` (any signed-in user)

```python
def borrow_book(ctx: Context, book_id: str) -> str:
    """Borrow one copy of a book for the current user. Use an id returned by search_books."""
    user = user_from_context(ctx)
    try:
        loan = library.borrow_book(user, book_id)           # the SAME rules as the REST endpoint
    except library.LibraryError as exc:
        return json.dumps({"ok": False, "code": exc.code, "error": exc.message})
    return json.dumps({"ok": True, "loan_id": str(loan.id), "due_at": loan.due_at.isoformat()})
```

There is no identity parameter. A business refusal is **returned**, not raised: the model reads it, says "no copy is
available" and can suggest another book.

### 5. Write `create_book` (admin only)

```python
def create_book(ctx: Context, title: str, author: str, copies: int = 1) -> str:
    """Add a book to the catalogue. Only library admins can do this."""
    user = user_from_context(ctx)
    try:
        book = library.create_book(user, title=title, author=author, copies=copies)
    except library.LibraryError as exc:
        return json.dumps({"ok": False, "code": exc.code, "error": exc.message})
    return json.dumps({"ok": True, "book_id": str(book.id)})
```

Notice what is **not** in this tool: no `if is_library_admin(user)`. `services.create_book` already calls
`_require_admin(user)` and raises `LibraryError("forbidden", ...)` for a reader. The tool inherits the rule. If you
change who may edit the catalogue (in `apps/users/roles.py`), the REST API, the admin pages and this tool change
together. That is [section 3 of the system design](../system-design.md#3-one-business-function-per-rule).

Do not give this tool a `document_id`. A document id coming from a tool argument is a client id: it must go through
`attachable_document` (the service does it) and only the user's own uploads work. Files in the chat are exercise 05.

### 6. Register the tools in the agent

Add wrappers for `borrow_book` and `create_book` to `build_tools()`, each calling
`call_tool(name, args, delegation=current_delegation.get())`. Add one line to the system prompt: when a tool returns
`ok: false`, explain the `error` to the user in plain words.

## How to test

**The rules are already tested.** `apps/library/tests/test_library.py` covers `no_copy_left` and `forbidden`. Read
them: they are the rules your tools inherit.

**Tool tests, no LLM.** Patch `user_from_context` and call the tool function:

```python
# backend/apps/mcp/tests/test_write_tools.py (skeleton)
import json
import pytest
from apps.library.models import Book
from apps.mcp import server

pytestmark = pytest.mark.django_db


def test_reader_cannot_create_a_book(monkeypatch, make_user):
    reader = make_user("bob", role="reader")
    monkeypatch.setattr(server, "user_from_context", lambda ctx: reader)
    result = json.loads(server.create_book(ctx=None, title="X", author="Y"))
    assert result["ok"] is False and result["code"] == "forbidden"
    assert not Book.objects.exists()


def test_admin_can_create_a_book(monkeypatch, make_user):
    admin = make_user("librarian", role="admin")
    monkeypatch.setattr(server, "user_from_context", lambda ctx: admin)
    assert json.loads(server.create_book(ctx=None, title="Clean Code", author="R. Martin"))["ok"] is True


def test_the_last_copy_cannot_be_borrowed_twice(monkeypatch, make_user):
    book = Book.objects.create(title="One copy", author="x", copies=1)
    first, second = make_user("a"), make_user("b")
    monkeypatch.setattr(server, "user_from_context", lambda ctx: first)
    assert json.loads(server.borrow_book(None, str(book.id)))["ok"] is True
    monkeypatch.setattr(server, "user_from_context", lambda ctx: second)
    assert json.loads(server.borrow_book(None, str(book.id)))["code"] == "no_copy_left"
```

Also test `user_from_context` itself: a forged token, an expired token and a missing token must all raise.
(`make_user` is a fixture of `backend/conftest.py`.)

**In the chat.** Sign in as `bob`: "Borrow Fluent Python" works; "Add the book Clean Code" is refused and the agent
explains why. Sign in as `librarian`: the second request works.

## Success criteria

- [ ] No tool has an identity parameter. The user comes from the signed token.
- [ ] A forged, expired or missing token is refused (tested).
- [ ] Borrowing through the agent and through the API gives the same refusals (same `code`).
- [ ] `bob` (reader) cannot create a book through the agent; `librarian` (admin) can.
- [ ] Every tool call is logged with the user id.

## Pitfalls

<details><summary>"It works" because you tested with the superuser</summary>

Test with two normal users and one reader. A good test: `bob` cannot return `admin`'s loan (read `return_loan` and
`visible_loans`).
</details>

<details><summary>A token valid for too long, or without expiry</summary>

Without `max_age` a stolen token is valid forever. 5 minutes is enough.
</details>

<details><summary>The thread and the token must belong to the same user</summary>

`prepare_run` prefixes the thread with the user id. Check that `admin`'s token does not work with a thread of `bob`.
</details>

## Going further

- Add `create_task` (`apps.tasks.services.create_task`). What happens if the model passes the `project_id` of another
  user? (Read `managed_projects`: the answer is "project not found".)
- Write an audit trail: an `AgentAction(user, tool, arguments, result, created_at)` model written on every call.
- These tools write immediately. Exercise 03 puts a human confirmation in front of them.

## Official docs

- Django signing: <https://docs.djangoproject.com/en/stable/topics/signing/>
- MCP Python SDK: <https://github.com/modelcontextprotocol/python-sdk>

Next: [exercise 03, human in the loop](03-hitl.md).
