# `apps/mcp`: where your MCP server goes

This folder is **not** an active Django app (it is not in `INSTALLED_APPS`). It holds the skeleton for
[exercise 01](../../../docs/exercises/01-first-mcp-tool.md) and [exercise 02](../../../docs/exercises/02-write-tool.md).
`server_example.py` is entirely commented out and shows, step by step, how to:

1. expose a Django function as an **MCP tool** (exercise 01: `search_books` calls `apps.library.services.search_books`);
2. make the agent act **on behalf of the signed-in user**, never somebody else (exercise 02: a signed, short-lived
   delegation token; `borrow_book` for any user, `create_book` for admins only);
3. plug these tools into the agent (`microservices/agent-service/app/tools/__init__.py`).

## Rules for every tool you add here

- **A tool is a thin wrapper over a function of `services.py`.** No SQL, no business `if` in the tool.
- **No identity parameter.** The user comes from the verified delegation token (`user_from_context`), never from an
  argument the model chooses.
- **Permissions are inherited.** `create_book` has no `is_library_admin` check of its own: the service refuses a
  reader and the tool returns the refusal.
- **Return refusals, do not raise them:** `{"ok": false, "code": "...", "error": "..."}`. The model reads it and can
  explain it.
- **Bound the output** (for example 20 rows). A document id received as an argument goes through
  `apps.documents.provisional.attachable_document` (to attach) or `visible_documents(user)` (to read).
- **Write the docstring for the model.** It is the tool's description.
- **Test the tool function directly**, without an LLM, with at least a reader and an admin.

The same tools are reused later: pausing them for human confirmation
([exercise 03](../../../docs/exercises/03-hitl.md)), rendering their results in the chat
([exercise 04](../../../docs/exercises/04-render-tool-results.md)), reading documents
([exercise 05](../../../docs/exercises/05-attachments-in-the-chat.md)) and searching them
([exercise 07](../../../docs/exercises/07-rag-over-documents.md)).

The principles behind these rules: [`docs/system-design.md`](../../../docs/system-design.md).
