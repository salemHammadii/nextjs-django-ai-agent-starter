# The exercises

You start from an agent that **answers** but does not **act**. The eight exercises turn it, step by step, into an
agent that acts on a business application, shows its results well, reads documents, and **never bypasses the rules or
the permissions** of the application.

Before you start, read [the system design](../system-design.md). The exercises apply it.

| # | Exercise | You learn | Effort | Difficulty |
|---|---|---|---|---|
| 01 | [A first read-only MCP tool](01-first-mcp-tool.md) | What a tool is, MCP, how the agent picks one | 2-3 h | ★★☆ |
| 02 | [Write tools with the user's permissions](02-write-tool.md) | Acting on behalf of the user without trusting the model; a tool inherits the service's rules | 3-5 h | ★★★ |
| 03 | [Human in the loop](03-hitl.md) | Pausing a run, a confirmation card, approve / edit / reject | 4-6 h | ★★★ |
| 04 | [Render tool results in the chat](04-render-tool-results.md) | Rendering a tool call, reuse the page's components or write chat ones (decision guide), one form for page and chat | 4-6 h | ★★☆ |
| 05 | [Attachments in the chat](05-attachments-in-the-chat.md) | Provisional uploads, `visible_documents` vs `attachable_document`, untrusted text | 4-6 h | ★★☆ |
| 06 | [Memory and conversations](06-memory-and-conversations.md) | Persistent memory, a conversation list, a title made in the background | 5-8 h | ★★☆ |
| 07 | [RAG over documents](07-rag-over-documents.md) | Embeddings in `DocumentChunk`, hybrid search (full text + pgvector), RRF, citations | 6-10 h | ★★★ |
| 08 | [Your own application](08-your-own-app.md) | Redoing it all on your domain, practice by practice | 2-5 days | ★★★ |

## Order and prerequisites

```
01 -> 02 -> 03 -> 04
          \-> 05 -> 07
06 (independent; makes the pauses of 03 survive a restart)
08 (after 01-03 at least)
```

- 01 to 03 are the core path. Do them in order.
- 04 needs 03 (it reuses the confirmation card). 05 and 07 need a tool (01, 02). 07 builds on 05.
- 06 is independent.

## What is provided and what you write

Every exercise has a **Provided vs what you write** table. In short, already built: authentication, roles, the
Library and Tasks apps with their `services.py`, documents (upload, provisional life cycle, chunks, full-text search,
vector columns and indexes), the async chat relay and its error handling, and reusable front-end components
(`DataTable`, `FormDialog`, `ConfirmDialog`, `DocumentField`, `DocumentPreviewDialog`, `BookCard`). You write the
agent side: tools, pauses, renderers, memory, retrieval.

## How to work

1. Run the project first ([getting started](../getting-started.md)) and talk to the agent: it must answer.
2. Do the exercises in order. For each one: read the goal, try the steps before opening the hints.
3. Write a test for every tool. It is the best way to know it respects permissions. Backend tests need PostgreSQL
   (`make infra`, then `make test-backend`).
4. Use a model that can call tools. A very small local model often cannot.
5. One branch per exercise (`git switch -c exercise-01`).

## A thread to keep in mind

> **The model proposes, Django decides.**
> A business rule lives in `services.py`, once. The REST API, the agent tool and the mail channel all call it. If you
> catch yourself copying a rule into a tool, stop and call the service.

## About the code skeletons

The skeletons name real functions of this repository (`services.borrow_book`, `visible_documents`,
`attachable_document`, `HumanInTheLoopMiddleware`...). Names that come from third-party libraries (the MCP SDK,
CopilotKit, LangChain, ag-ui-langgraph) change between releases: where a name could not be confirmed against the
installed version, the text says "check" and links to the docs. Trust the installed version over this text.

## Official resources

- Model Context Protocol: <https://modelcontextprotocol.io> and the Python SDK <https://github.com/modelcontextprotocol/python-sdk>
- LangChain (agents, tools, human-in-the-loop): <https://docs.langchain.com/oss/python/langchain/overview>
- LangGraph (memory, persistence): <https://docs.langchain.com/oss/python/langgraph/overview>
- CopilotKit: <https://docs.copilotkit.ai> and the AG-UI protocol <https://docs.ag-ui.com>
- LiteLLM: <https://docs.litellm.ai>
- pgvector: <https://github.com/pgvector/pgvector>
- Django REST framework: <https://www.django-rest-framework.org> and Celery <https://docs.celeryq.dev>
