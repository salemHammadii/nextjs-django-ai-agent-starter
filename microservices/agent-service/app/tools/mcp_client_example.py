# EXERCISE 1 SKELETON: entirely commented out, nothing imports this file.
# Read docs/exercises/01-first-mcp-tool.md.
#
# Goal: call the tools of the Django MCP server from the agent.
#
#   uv add "mcp>=2.3"        (official SDK: https://github.com/modelcontextprotocol/python-sdk)
#
# One short session per tool call: the Django server is "stateless" (no session to keep).
#
# import httpx
# from langchain_core.tools import StructuredTool
# from mcp.client.session import ClientSession
# from mcp.client.streamable_http import streamable_http_client
#
# from app.config import get_settings
#
#
# async def call_tool(name: str, arguments: dict, *, delegation: str) -> str:
#     """Run one MCP tool and return its text. `delegation` is the signed identity token
#     Django stamped on the run (exercise 2): it is NEVER a model-chosen argument."""
#     headers = {"X-Internal-Token": get_settings().internal_token, "X-Agent-Delegation": delegation}
#     async with httpx.AsyncClient(headers=headers, timeout=30) as http:
#         async with streamable_http_client("http://backend:8500/api/v1/mcp", http_client=http) as (read, write):
#             async with ClientSession(read, write) as session:
#                 await session.initialize()
#                 result = await session.call_tool(name, arguments)
#     return "\n".join(block.text for block in result.content if getattr(block, "text", None))
#
#
# # Wrap a tool for LangChain: the description is what the MODEL reads to pick it.
# # (`delegation` must come from the request context, e.g. a ContextVar set by a middleware.)
# def build_list_books_tool(get_delegation) -> StructuredTool:
#     async def list_books(query: str = "", only_available: bool = False) -> str:
#         """List the books of the library. Use it when the user asks what exists or what is available."""
#         return await call_tool("list_books", {"query": query, "only_available": only_available}, delegation=get_delegation())
#
#     return StructuredTool.from_function(coroutine=list_books, name="list_books")
#
#
# Then return it from `build_tools()` in app/tools/__init__.py.
