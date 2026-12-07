# Exercise 01: A first read-only MCP tool

**Goal.** The user asks "*Which books are about Python?*" and the agent answers with the real catalogue instead of
inventing titles.

**Effort.** 2 to 3 hours. **Prerequisite.** The chat works (see [getting started](../getting-started.md)).

## What you will learn

- What a tool is, and why the model picks one only from its description.
- What MCP is, and why the tools run in Django and not in the agent.
- How a tool reuses a business function (`services.py`) instead of querying the database itself.
- How to test a tool without an LLM.

## The ideas first

- A **tool** is a function the model can ask to call. The model does not run it. It sends
  `{"name": "search_books", "arguments": {"query": "python"}}`, your code runs, and the result goes back into the
  conversation.
- **MCP** (Model Context Protocol) is a standard way to expose tools: a server lists them (name, description, argument
  schema), a client calls them. Here **Django is the MCP server** and **the agent is the MCP client**.
- The agent has no database access (see [system design, section 1](../system-design.md#1-django-is-the-only-writer)).
  The tools run in Django, where the rules and permissions live.
- The model reads the **docstring** and the **type hints** of your function. A vague docstring means a tool that is
  never called.

```
chat -> Next (BFF) -> Django /chat/agui -> agent-service --MCP call--> Django /api/v1/mcp -> services.py
```

## Provided vs what you write

| Already in the repo | You write |
|---|---|
| `apps/library/services.py::search_books`, `visible_loans` (the rules) | `backend/apps/mcp/server.py` (tools) |
| `apps/mcp/server_example.py` (commented skeleton) | the mount of the server in `config/asgi.py` |
| `agent-service/app/tools/mcp_client_example.py` (commented skeleton) | the client and `build_tools()` in `app/tools/__init__.py` |
| `config/asgi.py` (Starlette wrapper with a marked place for MCP) | `backend/apps/mcp/tests/test_tools.py` |

## Steps

### 1. Read the skeletons

Read `backend/apps/mcp/server_example.py` and `microservices/agent-service/app/tools/mcp_client_example.py`.
Both are fully commented out. Nothing runs until you decide to.

### 2. Django side: the server

```bash
cd backend
uv add "mcp>=2.3"
```

Add `"apps.mcp"` to `INSTALLED_APPS` (`config/settings/base.py`), add an `apps.py` and an `__init__.py` to
`backend/apps/mcp/` if they are missing, and copy `server_example.py` to `server.py`.

Write the first tool. It is a thin wrapper:

```python
# backend/apps/mcp/server.py (skeleton; the names come from server_example.py)
import json
from mcp.server.mcpserver import Context, MCPServer
from apps.library import services as library

mcp_server = MCPServer("starter", instructions="Internal server. Never ask the model for a user id.")


def search_books(ctx: Context, query: str = "", only_available: bool = False) -> str:
    """Search the library catalogue by title, author, ISBN or document text.

    Use it whenever the user asks which books exist or whether a book is available.
    Returns at most 20 books.
    """
    books = library.search_books(query, only_available)[:20]   # the SAME function as the REST API
    return json.dumps([
        {"id": str(b.id), "title": b.title, "author": b.author, "available": b.available}
        for b in books
    ])


mcp_server.tool(name="search_books", title="Search books", structured_output=False)(search_books)
```

Points to notice:

- No SQL and no `Book.objects` in the tool. The rule "what counts as available" lives in
  `services.books_with_availability`.
- The result is **bounded** (`[:20]`). A tool that returns 5 000 rows fills the model's context and your bill.
- The result is a string the model will read. Keep the keys short and meaningful.

> About the user. `search_books` takes no `user` because the catalogue is readable by every signed-in user. The call
> must still come from a signed-in user: exercise 02 adds the signed identity and makes the server refuse anything
> else. Until then, never expose the MCP server to the internet. Only the agent should reach it (private network).

To see a tool that **does** depend on the user, add this one once exercise 02 gives you `user_from_context`:

```python
def list_my_loans(ctx: Context) -> str:
    """List the books the current user has borrowed and not returned yet."""
    user = user_from_context(ctx)
    loans = library.visible_loans(user).filter(returned_at__isnull=True)[:20]
    return json.dumps([{"loan_id": str(l.id), "title": l.book.title, "due_at": l.due_at.isoformat()} for l in loans])
```

`visible_loans(user)` shows an admin every loan and a reader only their own. The tool inherits that rule.

### 3. Mount the server

In `backend/config/asgi.py`, the comment `# Exercise 1: mount the MCP server HERE` marks the spot. Add the MCP routes
before the `Mount("/", app=django_application)` line, on the path `/api/v1/mcp`, and run the MCP session manager in
the Starlette `lifespan`. The lines are sketched at the end of `server_example.py`. How to get the ASGI app of the MCP
server changes between SDK releases: check the docs of the version you installed.

Start the backend with ASGI (`make dev-backend`, or `uvicorn config.asgi:application`). `runserver` does not serve it.

### 4. Agent side: the client

In `microservices/agent-service`:

```bash
uv add "mcp>=2.3"
```

Copy `app/tools/mcp_client_example.py` to `app/tools/mcp_client.py`, uncomment it, and adapt it: open a short MCP
session per call, call the tool, return the text. Then wrap the tool for LangChain and return it from `build_tools()`:

```python
# microservices/agent-service/app/tools/__init__.py (skeleton)
from langchain_core.tools import BaseTool, StructuredTool
from app.tools.mcp_client import call_tool


async def _search_books(query: str = "", only_available: bool = False) -> str:
    """Search the library catalogue. Use it when the user asks what books exist or are available."""
    return await call_tool("search_books", {"query": query, "only_available": only_available}, delegation="")


def build_tools() -> list[BaseTool]:
    return [StructuredTool.from_function(coroutine=_search_books, name="search_books")]
```

`delegation` is empty for now. Exercise 02 fills it with the signed identity.

Inside Docker the agent reaches Django by its **service name** (`http://backend:8500/api/v1/mcp`), not by
`localhost`. Put the URL in a setting in `app/config.py`, not in the code.

### 5. Tell the agent when to use it

Add one sentence to the system prompt (`AGENT_SYSTEM_PROMPT`, see `microservices/agent-service/.env.example`):
"For questions about books, use the `search_books` tool and never invent a title."

## How to test

**Automated, no LLM.** Call the tool function directly:

```python
# backend/apps/mcp/tests/test_tools.py (skeleton)
import json
import pytest
from apps.library.models import Book
from apps.mcp.server import search_books

pytestmark = pytest.mark.django_db


def test_search_finds_a_book_by_title():
    Book.objects.create(title="Fluent Python", author="Luciano Ramalho", copies=1)
    result = json.loads(search_books(ctx=None, query="python"))
    assert [b["title"] for b in result] == ["Fluent Python"]


def test_search_is_bounded():
    Book.objects.bulk_create(Book(title=f"Book {i}", author="x") for i in range(30))
    assert len(json.loads(search_books(ctx=None))) == 20
```

Run: `make infra`, then `make test-backend` (the tests need PostgreSQL).

**In the chat.** `make seed`, then: "Which books are about Python?" then "Are any of them available?".
Add a book in the Django admin and ask again: the new title must appear.

## Success criteria

- [ ] The chat answers with titles from `seed_demo_library`, and with a book you just added in the admin.
- [ ] There is no `Book.objects` and no SQL in the tool: data goes through `services.search_books`.
- [ ] The tool returns at most 20 results.
- [ ] A test calls the tool without an LLM.

## Hints

<details><summary>The agent never calls my tool</summary>

Re-read the docstring: it is the description the model reads. Say when to use it. Test with a model that can call
tools: a very small local model often cannot (see getting started, option C).
</details>

<details><summary>The MCP server answers 404 or "Host not allowed"</summary>

The SDK can protect against DNS rebinding: declare the accepted host names (`backend:*`, `localhost:*`) in its
transport security settings. Check the current option name in the SDK docs.
</details>

<details><summary>It works natively but not in Docker</summary>

Use `http://backend:8500`, not `localhost`, from the agent container. After adding a dependency run
`docker compose restart agent-service`.
</details>

## Going further

- Add `list_my_tasks` on top of `apps.tasks.services.search_tasks(user, ...)`. What does `bob` (a reader) see? What does
  `admin` see? Why? (Read `visible_tasks`.)
- Return `structured_output` instead of JSON text. What changes for the model?
- Return a total count with the 20 rows ("20 of 134") so the model can tell the user to narrow the search.

## Official docs

- Model Context Protocol: <https://modelcontextprotocol.io> and the Python SDK <https://github.com/modelcontextprotocol/python-sdk>
- LangChain tools: <https://docs.langchain.com/oss/python/langchain/tools>

Next: [exercise 02, write tools](02-write-tool.md).
