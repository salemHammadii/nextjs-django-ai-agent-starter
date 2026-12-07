# Exercise 03: Human in the loop

**Goal.** When the agent wants to borrow a book (or create one), the run **stops** and the chat shows a card
"**Borrow *Fluent Python*?**" with **Approve / Edit / Reject**. Nothing is written before the click.

**Effort.** 4 to 6 hours. **Prerequisite.** Exercise 02 (you need a write tool to protect).

## What you will learn

- How a run pauses and resumes (LangChain interrupt, AG-UI `RUN_FINISHED` with an interrupt outcome).
- What each of the three layers does (agent, Django, front end), and why Django needs no change.
- How to show a decision in plain words, not as `borrow_book(book_id=3f2a...)`.
- How to test a pause with a fake model, and how to keep a trace of the decision in the chat.

## Why

A model makes mistakes, or gets tricked. Permissions (exercise 02) limit what is **possible**. A human confirmation
limits what is **done without the user knowing**. Simple rule: every write that commits or cannot be undone goes
through a confirmation. Reads do not.

## The protocol, step by step

```
1  agent    the model asks for borrow_book(book_id=...)
2  agent    HumanInTheLoopMiddleware sees the tool is in interrupt_on -> the graph PAUSES (state saved in the checkpointer)
3  agent    the AG-UI endpoint ends the stream with RUN_FINISHED { outcome: { type: "interrupt", interrupts: [...] } }
4  Django   relays the frames untouched; StreamTracker marks the run "interrupted" (a valid end, not an error)
5  front    useInterrupt receives the interrupt and renders your card
6  user     clicks Approve / Edit / Reject
7  front    resolve(...) starts a NEW run on the same thread that carries the decision
8  Django   prepare_run lets the resume through (everything else a client sends in forwardedProps is dropped)
9  agent    the middleware applies the decision: runs the tool, runs it with edited arguments, or skips it
```

## Provided vs what you write

| Already in the repo | You write |
|---|---|
| `agent-service/app/main.py`: `emit_interrupt_outcome=True`, `enable_legacy_on_interrupt_event=False` | the middleware in `app/agent.py` |
| `agent-service/app/agent.py`: an `InMemorySaver` checkpointer (a pause needs one) | an agent test with a fake model |
| `apps/chat/services/agui.py`: `RunState.interrupted`, `StreamTracker`, `allowed_forwarded_props` (keeps `command.resume`) | (nothing) |
| `features/assistant/ui/assistant-chat.tsx` | a `useInterrupt` card in `features/assistant` and its decision trace |

## Steps

### 1. Agent side: pause before the write

In `microservices/agent-service/app/agent.py` add the middleware to the list:

```python
from langchain.agents.middleware import HumanInTheLoopMiddleware

middleware=[
    CopilotKitMiddleware(),
    HumanInTheLoopMiddleware(
        interrupt_on={
            "borrow_book": {"allowed_decisions": ["approve", "edit", "reject"]},
            "create_book": {"allowed_decisions": ["approve", "edit", "reject"]},
            "search_books": False,                      # reads never pause
        },
        description_prefix="Confirm this action",
    ),
],
```

Rules from the LangChain docs: the middleware **requires a checkpointer** (the starter has one) and a stable
`thread_id` (Django already sends one per user and conversation). A decision is `approve`, `edit` (with new
arguments), `reject` (with an optional message), or `respond`.

By default the middleware pauses once per model turn for all pending tool calls. `interrupt_mode="per_call"`
pauses once per tool call, each answered by its id. Check the exact option names for your installed `langchain`
version in the LangChain docs (human-in-the-loop page): they have changed across minor versions.

Alternative: call LangGraph's `interrupt()` **inside** the tool, to send a custom payload (a form with your own
fields). The middleware is the quickest start; `interrupt()` is the flexible one.

### 2. Test the pause with a fake model

Copy the pattern of `microservices/agent-service/tests/test_agent_api.py`: a `GenericFakeChatModel` that returns an
`AIMessage` with a tool call, and assert on the SSE events.

```python
# microservices/agent-service/tests/test_hitl.py (skeleton)
from langchain_core.messages import AIMessage

def test_borrowing_pauses_the_run_and_does_not_run_the_tool(...):
    model = fake_model_calling("borrow_book", {"book_id": "b1"})     # you write this helper
    called = []                                                       # a fake tool that records calls
    client = make_client(model, tools=[recording_borrow_tool(called)])
    response = client.post(URL, json=run_input("Borrow Fluent Python"))
    last = events(response)[-1]
    assert last["type"] == "RUN_FINISHED"
    assert last["outcome"]["type"] == "interrupt"
    assert called == []                                               # nothing ran before the click
```

You need a way to give `build_agent` a fake tool: `build_agent(settings, model, checkpointer=None)` reads tools from
`build_tools()`, so either monkeypatch `app.agent.build_tools` or add an optional `tools` parameter to
`build_agent` (a small, reasonable change).

The exact keys inside `outcome` and `interrupts` come from the installed `ag-ui-langgraph`. Print the event once and
write your assertions against what you see.

### 3. Django side: nothing to change (read why)

Open `apps/chat/services/agui.py`:

- `StreamTracker._track` sets `state.interrupted = True` when it sees `RUN_FINISHED` with `outcome.type == "interrupt"`.
  `RunState.finished` counts it as a valid end, so `_incomplete_stream_frame` does not add a fake `RUN_ERROR`.
- `allowed_forwarded_props` keeps `forwardedProps.command.resume`, and `prepare_run` copies the rest of the payload
  as is. The identity (`user_id`) and the thread (`"<user id>:<thread>"`) are stamped by Django on the resumed run
  too. A user cannot resume somebody else's paused run: the thread id would not match.

So the relay passes the frames and the resume, and your approval cannot change who the user is.

### 4. Front end: the card

Add the card in `frontend/features/assistant/`, mounted **once** (one `useInterrupt` for the conversation, the way
the chat is mounted in `ui/assistant-chat.tsx`). The hook comes from `@copilotkit/react-core/v2`:

```tsx
// frontend/features/assistant/ui/validations.tsx (skeleton)
"use client";
import { useInterrupt } from "@copilotkit/react-core/v2";

export function Validations() {
  useInterrupt({
    // renderInChat defaults to true: the card appears inside <CopilotChat>
    render: ({ event, interrupt, resolve, cancel }) => {
      const request = readFirstAction(event.value);        // see the note: shape to check
      return (
        <ConfirmationCard
          title={humanTitle(request.name)}                 // "Borrow a book", not "borrow_book"
          details={humanDetails(request.name, request.args)}
          onApprove={() => resolve({ decisions: [{ type: "approve" }] })}
          onReject={() => resolve({ decisions: [{ type: "reject", message: "The user declined." }] })}
          onEdit={(args) => resolve({ decisions: [{ type: "edit", edited_action: { name: request.name, args } }] })}
        />
      );
    },
  });
  return null;
}
```

What the CopilotKit docs say about the hook (verified): `render` receives `event` (`{ name, value }`), `interrupt`
(the standard interrupt `{ id, reason, message?, toolCallId?, responseSchema?, ... }`, or `null` for custom-event
interrupts), `interrupts`, `result`, `resolve(payload, interruptId?)` and `cancel(interruptId?)`. `enabled` filters
interrupts and `renderInChat: false` gives you the element to place yourself. `event.value` may arrive as a JSON
string: parse it.

What you must **check yourself** (it depends on your installed versions):

1. The shape of the payload inside the interrupt. For LangChain's middleware it is expected to describe
   `action_requests` (name, args, description) and the allowed decisions. Log `event.value` once and read it.
2. The shape `resolve(...)` expects so the middleware gets `{"decisions": [...]}`. The LangChain side is
   `Command(resume={"decisions": [{"type": "approve"}]})`; how CopilotKit's `resolve(payload)` and `ag-ui-langgraph`
   turn your payload into that is described in the CopilotKit and AG-UI interrupt pages. Two transports exist
   (the AG-UI `resume` array in the run input, and `forwardedProps.command.resume`); Django passes both through.
   Pick the one your versions use and write a test for it.

### 5. What to show the user

A card is read in two seconds. Write for a person:

| Bad | Good |
|---|---|
| `borrow_book` `{"book_id": "3f2a9c..."}` | **Borrow a book**: *Fluent Python*, Luciano Ramalho. Due in 14 days. |
| `create_book` `{"copies": 3}` | **Add a book to the catalogue**: *Clean Code*, 3 copies. |

The card must not trust the model's text. Look the book up from the id (a read call through your BFF) and show the
title from the database, not the title the model wrote.

### 6. Keep a trace of the decision

`useInterrupt` removes the card when the resumed run starts. The user would then see nothing about what they decided.
Render a small line in the conversation ("You approved: borrow *Fluent Python*", "You rejected: add *Clean Code*").
A simple way: keep the decision in React state keyed by the interrupt id and render it with the tool result
(exercise 04 shows how to render tool calls).

## How to test

- Agent test (step 2): the stream ends with an interrupt and the tool did not run.
- Resume test: approve, then assert the tool ran once with the original arguments. Edit, then assert it ran with the
  edited ones. Reject, then assert it never ran and the next model answer receives the rejection.
- Database check by hand: chat "Borrow Fluent Python", **do not click**, then look at Loans in the admin: nothing.
  Click Approve: the loan exists. Reject: no loan.
- Two-user check: `bob` cannot approve a pause started by `admin` (different thread namespace).

## Success criteria

- [ ] Without a click, nothing is written to the database.
- [ ] Reject is visible in the conversation and the agent words it politely.
- [ ] The arguments shown are the ones that were executed (an edit is taken into account).
- [ ] The card uses plain words and data read from the database, not the model's text.
- [ ] The decision stays visible after the card disappears.
- [ ] Bonus: the mail channel already answers "this request needs your confirmation" when a run is interrupted
      (`apps/mailbox/processing.py`, `state.interrupted`). Replace it by a real confirmation by e-mail (an "OK" reply in
      the same thread from an authenticated sender, with expiry and single use).

## Pitfalls

<details><summary>A confirmation of a deletion is always a dialog</summary>

Use `ConfirmDialog` (`frontend/components/confirm-dialog.tsx`) for deletions, chat included. An inline card can fall
off screen in a long conversation. For a non-destructive approval an inline card is fine.
</details>

<details><summary>The card shows up again after a reload</summary>

The pause is part of the saved run state. Handle each interrupt id once, and keep the trace (step 6).
</details>

<details><summary>Several tools need validation in the same turn</summary>

In the default mode you get one interrupt with several actions. With `interrupt_mode="per_call"` each call has its
own interrupt id. `resolve(payload, interruptId)` lets you answer a specific one.
</details>

<details><summary>Resume does nothing</summary>

You need a checkpointer and the same thread id. After an agent restart an `InMemorySaver` has forgotten the pause:
exercise 06 makes the checkpointer persistent.
</details>

## Going further

- Make the confirmation conditional: only for books with more than N copies, or only outside office hours. In the
  middleware, `interrupt_on` takes per-tool config; for logic on the arguments call `interrupt()` inside the tool.
- Let the user edit with the same form as the page (see [exercise 04](04-render-tool-results.md), "the same form for
  the page and for the edit card").

## Official docs

- LangChain human-in-the-loop: <https://docs.langchain.com/oss/python/langchain/human-in-the-loop>
- CopilotKit `useInterrupt`: <https://docs.copilotkit.ai/reference/hooks/useInterrupt>
- AG-UI interrupts and resume: <https://docs.ag-ui.com/concepts/interrupts>

Next: [exercise 04, render tool results in the chat](04-render-tool-results.md).
