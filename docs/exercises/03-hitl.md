# Exercise 3 — Human in the loop

**Goal**: when the agent wants to *borrow a book* (or create a task), the run **stops** and the chat shows a card
"**Confirm borrowing *Fluent Python*?**" with **Approve / Edit / Reject**. Nothing runs before the click.

## Why

A model makes mistakes, or gets tricked. Permissions (exercise 2) limit *what is possible*; human validation limits
*what is done without the user knowing*. Simple rule: **every irreversible or committing write goes through a
confirmation**; reads do not.

## How it works (protocol)

```
agent : wants to call borrow_book(...)  ──▶  the graph PAUSES (interrupt)
Django: relays  RUN_FINISHED { outcome: { type: "interrupt", interrupts: [ {name, args} ] } }
front : useInterrupt() receives the interruption  ──▶  renders your card
user  : clicks Approve / Edit / Reject  ──▶  the front restarts the run with a "resume"
agent : continues where it stopped: runs the tool, or answers "rejected"
```

The starter is already prepared: `microservices/agent-service/app/main.py` enables `emit_interrupt_outcome=True`, and the Django
gateway treats an interruption as a **valid terminal state** (not an error) and lets `command.resume` through.
**What is missing is the middleware on the agent side and the card on the front side.**

## Global steps

1. **Agent**: in `microservices/agent-service/app/agent.py`, add `HumanInTheLoopMiddleware(interrupt_on={"borrow_book": True})` to the
   `middleware` list (LangChain docs: *human-in-the-loop*). A **checkpointer** is required to resume a paused run: the
   current `InMemorySaver` is fine for the exercise.
2. **Agent test**: with a fake model (see `microservices/agent-service/tests/test_agent_api.py`), check that the stream ends with
   `RUN_FINISHED` carrying `outcome.type == "interrupt"` and that the tool was **not** called.
3. **Front**: add the `useInterrupt` hook of `@copilotkit/react-core/v2` in the `features/assistant` module (one single
   place, mounted once per conversation). Render a card with the **human name** of the action and its readable
   arguments (never `borrow_book`, `book_id=3f2a…`).
4. **Resume**: the three buttons call `resolve(...)` with `approve` / `edit` (modified arguments) / `reject`.
5. **Test**: reject → the loan does not exist in the database; approve → it exists; edit → it is the edited version.

## Pitfalls

<details><summary>The card shows up again after a reload</summary>

The interruption is part of the run state: **handle it only once** and keep a trace in the chat of what was decided
("Loan approved"), otherwise the user no longer knows what happened.
</details>

<details><summary>Several tools to validate in the same turn</summary>

`interrupt_mode="per_call"` raises one interruption per tool call, with the `tool_call_id`: find it again to answer the
right one.
</details>

<details><summary>Confirm in a dialog, not "inline"</summary>

Every confirmation of a **deletion** is a `ConfirmDialog` (a modal), chat included: an inline confirmation can fall off
screen in a long conversation.
</details>

## Success criteria

- [ ] Without a click, **nothing** is written to the database (check it in the admin).
- [ ] The rejection is visible in the conversation, and the agent words it politely.
- [ ] The displayed arguments are the ones **actually** executed (the edit is taken into account).
- [ ] The e-mail channel cleanly refuses these requests (`apps/mailbox/processing.py`). **Bonus**: have them confirmed
      by e-mail (an "OK" reply in the same thread, from an authenticated sender, with expiry and single use).

## Going further

- Make the confirmation **conditional** (only above a threshold, or for deletions): `interrupt_on` accepts finer rules.
