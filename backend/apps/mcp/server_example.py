# EXERCISE 1-2 SKELETON. This file is entirely commented out and `apps.mcp` is NOT in
# INSTALLED_APPS: nothing here runs until you decide to. Read docs/exercises/01-first-mcp-tool.md.
#
# What an MCP server is: a small server that lists "tools" (functions with a name, a
# description and typed arguments) and executes them when a client (here: agent-service)
# asks. The model never touches your database: it asks for a tool by name, and YOUR
# Django code runs, with YOUR permission checks.
#
# Official SDK:  https://github.com/modelcontextprotocol/python-sdk
# Spec / concepts: https://modelcontextprotocol.io
#
# ---------------------------------------------------------------------------------
# Step 1 - add the dependency (in backend/):        uv add "mcp>=2.3"
# Step 2 - add "apps.mcp" to INSTALLED_APPS and rename this file to `server.py`.
# Step 3 - write the tools: thin wrappers over the SAME services the REST API uses.
# Step 4 - serve the server next to Django (config/asgi.py), see the end of this file.
# ---------------------------------------------------------------------------------
#
# import json
#
# from django.conf import settings
# from mcp.server.mcpserver import Context, MCPServer
#
# from apps.library import services as library
#
# mcp_server = MCPServer(
#     "nextjs-django-ai-agent-starter",
#     title=settings.PRODUCT_NAME,
#     instructions=(
#         "Internal server. Tools act on behalf of the user identified by the request "
#         "headers: NEVER ask the model for a user id."
#     ),
# )
#
#
# # --- A READ-ONLY tool (exercise 1) -------------------------------------------------
# #
# # The docstring and the type hints become the tool's description and schema: they
# # are what the model reads to decide when and how to call it. Write them for a model.
# def list_books(ctx: Context, query: str = "", only_available: bool = False) -> str:
#     """List the books of the library, optionally filtered by a search text.
#
#     Use it whenever the user asks what books exist or whether one is available.
#     """
#     user = user_from_context(ctx)  # see exercise 2: NEVER trust an argument for this
#     books = library.search_books(query, only_available)[:20]
#     return json.dumps(
#         [{"id": str(b.id), "title": b.title, "author": b.author, "available": b.available} for b in books]
#     )
#
#
# mcp_server.tool(name="list_books", title="List books", structured_output=False)(list_books)
#
#
# # --- A WRITE tool acting AS the user (exercise 2) ------------------------------------
# def borrow_book(ctx: Context, book_id: str) -> str:
#     """Borrow one copy of a book for the current user."""
#     user = user_from_context(ctx)
#     try:
#         loan = library.borrow_book(user, book_id)   # the SAME rules as the REST endpoint
#     except library.LibraryError as exc:
#         return json.dumps({"ok": False, "code": exc.code, "error": exc.message})
#     return json.dumps({"ok": True, "loan_id": str(loan.id), "due_at": loan.due_at.isoformat()})
#
#
# mcp_server.tool(name="borrow_book", title="Borrow a book", structured_output=False)(borrow_book)
#
#
# # --- Identity (exercise 2) ---------------------------------------------------------------
# #
# # The agent must act AS the signed-in user, and the user id must NEVER be a tool
# # argument (the model could invent one) nor a plain header (any caller could set it).
# # Django signs a short-lived token when it starts the run; the MCP server only
# # believes that token.
# #
# #   issue (apps/chat/services/agui.py, in `prepare_run`):
# #       from django.core import signing
# #       token = signing.dumps({"u": user.pk}, salt="agent-delegation")
# #       -> send it to agent-service in a header; agent-service relays it to the MCP server.
# #
# #   check (here):
# #       def user_from_context(ctx):
# #           token = ctx.headers.get("x-agent-delegation", "")
# #           try:
# #               data = signing.loads(token, salt="agent-delegation", max_age=300)
# #           except signing.BadSignature:
# #               raise PermissionError("invalid delegation")
# #           return get_user_model().objects.get(pk=data["u"], is_active=True)
# #
# # Also check `X-Internal-Token` (as agent-service does for Django) so that only
# # agent-service can reach the MCP server at all.
#
#
# # --- Serving it (Step 4) -------------------------------------------------------------------
# #
# # `config/asgi.py` already wraps Django in a Starlette app (it serves the static files).
# # Add the MCP routes BEFORE Django's catch-all `Mount("/")`, and run the MCP lifespan:
# #
# #     application = Starlette(
# #         routes=[*mcp_application.router.routes, Mount(static_prefix, ...), Mount("/", app=django_application)],
# #         lifespan=lambda _app: mcp_server.session_manager.run(),
# #     )
# #
# # and agent-service's `build_tools()` (app/tools/__init__.py) wraps each MCP tool as a
# # LangChain tool. Stateless HTTP (one call = one request) is the simplest to operate.
