# `apps/mcp`: where your MCP server goes

This folder is **not** an active Django app (it is not in `INSTALLED_APPS`): it is the skeleton for exercises 1 and 2.
`server_example.py` is entirely commented out and explains, step by step, how to:

1. expose a Django function (e.g. `list_books`) as an **MCP tool**;
2. make the agent act **on behalf of the signed-in user**, never somebody else;
3. plug these tools into the agent (`microservices/agent-service/app/tools/__init__.py`).

Guides: [`docs/exercises/01-first-mcp-tool.md`](../../../docs/exercises/01-first-mcp-tool.md)
and [`02-write-tool.md`](../../../docs/exercises/02-write-tool.md).
