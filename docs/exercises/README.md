# The exercises

You start from an agent that **answers** but does not **act**. The six exercises turn it, step by step, into an
agent that acts on a business application, **without ever bypassing its rules or its permissions**.

| # | Exercise | You learn | Difficulty |
|---|---|---|---|
| 1 | [A first read-only MCP tool](01-first-mcp-tool.md) | What a tool is, MCP, how the agent picks one | ★★☆ |
| 2 | [A write tool](02-write-tool.md) | Acting **on behalf of the user** without ever trusting the model | ★★★ |
| 3 | [Human in the loop](03-hitl.md) | Pausing a run and asking "Confirm?" | ★★★ |
| 4 | [Memory and conversations](04-memory-and-conversations.md) | Persistence, a conversation list, a title generated in the background | ★★☆ |
| 5 | [Attachments](05-attachments.md) | Giving the agent a document to read | ★★☆ |
| 6 | [Your own application](06-your-own-app.md) | Redoing all of it on **your** domain | ★★★ |

## How to work

1. **Run the project first** (see the [README](../../README.md)) and talk to the agent: it must answer.
2. Do the exercises **in order** (3 assumes 2, which assumes 1). 4 and 5 are independent.
3. For each exercise: read the *goal*, try the *global steps* **before** opening the *hints*.
4. **Write a test**: it is the best way to know your tool respects permissions.
5. Keep one branch per exercise (`git switch -c exercise-1`).

## A thread to keep in mind

> **The model proposes, Django decides.**
> A business rule lives in `services.py`, **once**. The REST API, your agent tool and your e-mail channel all call it.
> If you catch yourself copying a rule into a tool, stop: call the service.

## Official resources

- Model Context Protocol: <https://modelcontextprotocol.io> · Python SDK: <https://github.com/modelcontextprotocol/python-sdk>
- LangChain (agents, tools, human-in-the-loop): <https://docs.langchain.com/oss/python/langchain/overview>
- LangGraph (memory, persistence): <https://docs.langchain.com/oss/python/langgraph/overview>
- CopilotKit: <https://docs.copilotkit.ai> · AG-UI protocol: <https://docs.ag-ui.com>
- LiteLLM (switching models): <https://docs.litellm.ai>
- Django REST framework: <https://www.django-rest-framework.org> · Celery: <https://docs.celeryq.dev>
