"""Tools the agent can call. EMPTY on purpose: this is where your exercises start.

Today the agent only answers questions. To let it ACT on your Django app:

Exercise 1 - read-only tool (docs/exercises/01-first-mcp-tool.md)
    1. In Django, expose a function (e.g. `list_books`) through an MCP server
       (official SDK: https://github.com/modelcontextprotocol/python-sdk).
    2. Here, open an MCP client session to that server and wrap each tool as a
       LangChain tool (https://docs.langchain.com/oss/python/langchain/tools).
    3. Return the wrappers from `build_tools()` below.

Exercise 2 - write tool acting AS the user (docs/exercises/02-write-tool.md)
    The user identity must NEVER be an argument chosen by the model. Django
    stamps it (`forwardedProps.user_id`, see backend/apps/chat/services/agui.py);
    forward it to Django (signed) and check permissions THERE.

Exercise 3 - human in the loop (docs/exercises/03-hitl.md)
    Add `HumanInTheLoopMiddleware(interrupt_on={"create_task": True})` in
    app/agent.py (https://docs.langchain.com/oss/python/langchain/human-in-the-loop),
    then render the confirmation card in the front with CopilotKit's `useInterrupt`.
"""
from langchain_core.tools import BaseTool


def build_tools() -> list[BaseTool]:
    return []
