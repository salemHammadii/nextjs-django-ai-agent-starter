# Exercise 04: Render tool results in the chat

**Goal.** When the agent calls `search_books`, the chat shows **book cards** (and a "Borrow" button) instead of a
paragraph. When the agent asks to create a book, the confirmation card is the **same form as the page**.

**Effort.** 4 to 6 hours. **Prerequisites.** Exercises 01 and 03.

## What you will learn

- How a tool result travels from Django to a React component in the chat.
- How to register a renderer for a tool call (`useRenderTool`).
- How to choose between reusing the app's components and writing chat-specific ones (a decision guide).
- The "same form for the page and for the HITL edit card" pattern.

## How a tool result reaches the screen

```
MCP tool returns JSON text
  -> agent-service (the LangChain tool result becomes a TOOL_CALL_RESULT event in the AG-UI stream)
  -> Django relays the frame untouched
  -> Next BFF relays it
  -> CopilotKit stores the tool call (name, arguments, status, result) in the message
  -> <CopilotChat> looks for a renderer registered for that tool name, and draws it
```

A tool call has three states while it runs: arguments still **streaming** (`inProgress`, arguments may be partial),
the tool **running** (`executing`), and **done** (`complete`, `result` is the tool's output as a string).

## Provided vs what you write

| Already in the repo | You write |
|---|---|
| `frontend/components/library/book-card.tsx` (`BookCard`: pure props, no fetching, actions as a slot) | a renderer that draws `BookCard`s from a tool result |
| `frontend/components/library/book-form.tsx` (`BookForm` on `FormDialog` and `DocumentField`) | the refactor that lets a container inject `submit` |
| `frontend/components/document-preview.tsx` (`DocumentPreviewDialog`), `attachment-list.tsx` | opening a preview from a card |
| `frontend/features/assistant/` (the chat module, its README) | `ui/tool-renderers.tsx` and a registry |

## Steps

### 1. Make the tool return something renderable

Your `search_books` tool returns a JSON string. Make its shape a contract the UI can rely on. Keep the same fields
as the REST API (`id`, `title`, `author`, `year`, `copies`, `available`, `document`) so `BookCard` works on it
unchanged:

```python
# backend/apps/mcp/server.py (skeleton)
return json.dumps({"type": "books", "items": [BookSerializer(b).data for b in books], "total": total})
```

Using the existing serializer is the point: one shape for the page and for the chat (see "decision guide" below).

### 2. Register a renderer for the tool

`useRenderTool` comes from `@copilotkit/react-core/v2` (the version installed here is in `frontend/package.json`).
The documented form is:

```tsx
// frontend/features/assistant/ui/tool-renderers.tsx (skeleton)
"use client";
import { useRenderTool } from "@copilotkit/react-core/v2";
import { z } from "zod";

export function ToolRenderers() {
  useRenderTool(
    {
      name: "search_books",
      parameters: z.object({ query: z.string().optional(), only_available: z.boolean().optional() }),
      render: ({ status, parameters, result }) => {
        if (status === "inProgress") return <p className="text-sm text-muted-foreground">Preparing the search...</p>;
        if (status === "executing") return <p className="text-sm text-muted-foreground">Searching "{parameters.query}"...</p>;
        return <BookResults raw={result} />;
      },
    },
    [],
  );
  return null;
}
```

Facts from the CopilotKit source and docs: `render` receives `{ name, toolCallId, parameters, status, result }`;
`parameters` is partial while `inProgress`; `result` is a **string** and exists only when `status === "complete"`;
`name: "*"` registers a fallback renderer for tools without their own. The hook keeps the renderer after unmount so
**old messages still render** in the history.

Mount `<ToolRenderers />` once, next to the chat (the same place as `AssistantChat` in
`app/(app)/chat/page.tsx`), not inside the chat message list.

### 3. Parse defensively

`result` is a string produced by a tool. It may be an error, or empty, or not what you expect:

```tsx
function BookResults({ raw }: { raw: string }) {
  const data = parseBooks(raw);                       // returns null when the shape is wrong
  if (!data) return <p className="text-sm">The search returned something unexpected.</p>;
  if (data.items.length === 0) return <p className="text-sm">No book matches.</p>;
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {data.items.map((book) => <BookCard key={book.id} book={book} />)}
    </div>
  );
}
```

Write `parseBooks` with a small `zod` schema and give it a unit test (`vitest`, next to the file).

### 4. Do not fetch what the tool already returned

A card must draw from the tool result. Do not call `/api/library/books/<id>` for each card to "complete" it: you
double the load and the data may differ from what the agent said. The only valid extra fetch is something the tool
cannot know and the UI must not guess (for example today's loan state for a button, see below).

### 5. Actions on a card

`BookCard` has an `actions` slot. A "Borrow" button in the chat should call the **same BFF route** as the page
(`POST /api/library/books/<id>/borrow`), so the same rule runs and the same refusal comes back. Do not make the
button send a chat message "borrow it": that goes through the model and costs a run for a click.

Decide per action: **read** buttons (open a preview with `DocumentPreviewDialog`) are free. **Write** buttons go
through the same confirmation you chose for the page.

### 6. The same form for the page and for the HITL edit card

Today `BookForm` posts to the API itself. To reuse it in the confirmation card of exercise 03, change **who
submits**:

```tsx
// frontend/components/library/book-form.tsx (refactor, skeleton)
type Props = {
  book: Book | null;
  /** The container decides what "submit" means. Return an error message, or null when accepted. */
  submit: (payload: BookPayload) => Promise<string | null>;
  onClose: () => void;
};
```

- The **page** container passes a `submit` that calls `apiJson("/api/library/books", { method: "POST", json })`.
- The **chat** container (the `useInterrupt` card of exercise 03) passes a `submit` that calls
  `resolve({ decisions: [{ type: "edit", edited_action: { name: "create_book", args: payload } }] })` and returns
  `null`.

The form validates, previews files and formats errors identically in both places. A rule fixed once is fixed twice.
In the chat card, prefill the form from the tool arguments (`args`), and let the user fix them.

A file field in a chat card needs care: the upload is provisional (`DocumentField` + `useProvisionalDocuments`), and
the document id you send goes through `attachable_document` on the server, so only the user's own uploads work, even
if the model proposes an id. See [exercise 05](05-attachments-in-the-chat.md).

## Decision guide: reuse the page's components, or write chat components?

| | (a) Reuse the app's components (`BookCard`, `BookForm`, `DocumentPreviewDialog`, `DataTable`) | (b) Dedicated chat components |
|---|---|---|
| Consistency | Same look, same wording, same behavior as the page. | Can drift from the page over time. |
| Logic | Validation, formatting and permissions in one place. A fix lands everywhere. | Logic is duplicated. Two bugs to fix. |
| Fit to the chat | A big table or form can be too heavy for a narrow column. | Compact, conversational, made for streaming and partial arguments. |
| Cost | Components must be presentational and data-agnostic (props in, callbacks out). Refactoring needed once. | Quick at first, expensive later. |
| Testing | Already covered by the page's tests. | Needs its own tests. |
| Risk | Hidden coupling to the router, global state or data fetching breaks it inside the chat. | A chat card can quietly allow what the page forbids. |

**Rule of thumb.**

1. Reuse **presentational pieces and forms** (cards, fields, previews, the whole form with an injected `submit`).
2. Write a **thin chat wrapper** around them: choose the density (a card list instead of a table), handle the
   `inProgress` / `executing` / `complete` states, and add the actions.
3. Never copy a rule or a validation into a chat component.
4. Never fetch inside a chat card what the tool already returned.
5. A big component that must look different in the chat (a 12-column table) is a sign to render a **list of
   cards** and a "Open in the library" link to the page.
6. If a component needs the router, a context or a fetch to render, make it take props first (see the comment at the
   top of `book-card.tsx`: "chat-ready: pure props, no fetching, no router, no global state").

When both sides of the table seem equal, choose (a): consistency is the cheaper bug to avoid.

## How to test

- Unit: `parseBooks` with a valid result, an empty list, malformed JSON, an error object.
- Component: render `BookResults` with a fixture (`vitest` + the testing setup of the repo) and assert the titles.
- Chat: "Which books are about Python?" shows cards. "Which books are about nothing-at-all?" shows the empty message.
- Streaming: slow down the tool (sleep 2 s) and check the `executing` text appears, then the cards.
- History: reload the page. Old messages in the conversation still render the cards (this needs the persistent
  conversations of exercise 06 to survive a full reload).

## Success criteria

- [ ] The chat shows book cards for `search_books` and an empty message when nothing matches.
- [ ] A malformed result shows a readable message, not a blank or a crash.
- [ ] No fetch is made inside the card to fill data the tool returned.
- [ ] The "Borrow" button calls the same BFF route as the page.
- [ ] `BookForm` is used by the page and by the confirmation card, with an injected `submit`.

## Going further

- Render `borrow_book` as a "Loan confirmed, due on ..." card, and a refusal as a calm warning that shows the
  `error` text of the tool result.
- Add a `*` renderer that shows unknown tools as a collapsed "Used tool X" line.
- Group consecutive tool calls (the CopilotKit hooks have a `group` option; check the current docs).

## Official docs

- CopilotKit `useRenderTool`: <https://docs.copilotkit.ai/reference/v2/hooks/useRenderTool>
- CopilotKit frontend tools and rendering: <https://docs.copilotkit.ai> (search "render tool calls")
- AG-UI events (`TOOL_CALL_*`): <https://docs.ag-ui.com>

Next: [exercise 05, attachments in the chat](05-attachments-in-the-chat.md).
