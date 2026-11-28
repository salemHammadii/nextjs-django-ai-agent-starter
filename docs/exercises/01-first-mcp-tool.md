# Exercise 1 — A first read-only MCP tool

**Goal**: the agent answers "*Which books are available?*" with **the real data** of the library instead of inventing it.

## The ideas to understand first

- A **tool** is a function the model can ask to call. The model does not run it: it sends
  `{"name": "list_books", "arguments": {...}}`, **your code** runs, and the result comes back into the conversation.
- **MCP** (Model Context Protocol) is a standard to *expose* tools: a server lists them (name, description, argument
  schema), a client calls them. Here **Django is the server** and **the agent is the client**.
- The model picks a tool **only from its description**. A bad description means a tool that is never called.

## Why an MCP server inside Django (and not the ORM inside the agent)?

Because the agent has **no database access** (see the [architecture](../architecture.md)). Tools run in Django, where
permissions and rules live.

## Global steps

1. **Read** `backend/apps/mcp/server_example.py` (commented) and `microservices/agent-service/app/tools/mcp_client_example.py`.
2. **Django side**: add the dependency (`uv add "mcp>=2.3"`), enable `apps.mcp`, rename the file to `server.py`.
   Write the `list_books` tool: it calls `apps.library.services.search_books` (the **same** function as the REST API).
3. **Mount** the server in `config/asgi.py` (the skeleton explains how) on `/api/v1/mcp`.
4. **Agent side**: write an MCP client (skeleton provided), wrap the tool for LangChain, and return it from
   `build_tools()` in `microservices/agent-service/app/tools/__init__.py`.
5. **Try it** in the chat: "Which books are about Python?" then "Are any of them available?".

## Hints

<details><summary>The agent never calls my tool</summary>

Re-read the function's **docstring**: it is the description the model reads. Say *when* to use it
("Use it whenever the user asks which books exist"). Test with a model that can call tools: a very small local model
often cannot.
</details>

<details><summary>The MCP server answers 404 or "Host not allowed"</summary>

The SDK protects against *DNS rebinding*: declare the accepted host names (`backend:*`, `localhost:*`...) in the
transport security settings.
</details>

<details><summary>It works natively but not in Docker</summary>

Inside Docker the agent reaches Django by its **service name** (`http://backend:8500`), not `localhost`.
</details>

## Success criteria

- [ ] The chat answers with the real titles of the catalogue (`seed_demo_library`).
- [ ] If you add a book in the admin, the next answer contains it.
- [ ] Data goes through `services.search_books`: **no SQL query inside the tool**.
- [ ] A test calls your tool directly (no LLM) and checks the returned JSON.

## Going further

- Add `list_my_tasks` (Tasks app): what happens when `bob` asks for it? (spoiler: think about exercise 2).
- Return `structured_output` instead of JSON text: what does it change for the model?
