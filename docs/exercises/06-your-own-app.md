# Exercise 6 — Plug in your own business application

**Goal**: replace the Library and the Tasks with **your** domain (bookings, stock, customer support, expense reports...)
and plug the agent into it, applying everything you learned.

The starter is made for that: the Library and the Tasks are only *examples* of the shape to follow.

## 1. Pick a **small** domain

Two or three objects, **one action that matters** (the "verb" of your app: borrow, book, approve...) and **one rule that
can refuse** (out of stock, slot taken, amount too high). These refusals are what make the agent interesting, and safe.

## 2. Model and rules (`backend/apps/<your_app>/`)

```
models.py      the tables (inherit from TimeStampedModel: UUID + dates)
services.py    THE RULES. Functions taking `user` as first argument. They raise a business error with a stable
               `code`. They depend on neither DRF nor HTTP.
serializers.py / views.py / urls.py    the API, which calls services.py
tests/         test services.py first (fast, no HTTP), then the API (permissions, 404 vs 403)
```

Copy the structure of `apps/library`: it is the model to follow. For **every function of `services.py`** ask yourself:
*"who is allowed?"*. The answer is in the code, never in the interface.

Register the app in `INSTALLED_APPS` and `config/urls.py`, create the migrations (`makemigrations`), write an
idempotent `seed_demo_<your_app>`.

## 3. The interface (`frontend/`)

- One route: `app/api/<your_app>/[...path]/route.ts` in **3 lines** (`makeProxyHandlers("<your_app>")`, see
  `lib/bff-proxy.ts`).
- One page: `app/(app)/<your_app>/page.tsx`, reusing `DataTable`, `FormDialog`, `ConfirmDialog`,
  `DocumentPreviewDialog`. **Look before you create**: if a component exists, extend it.
- One entry in `config/navigation.ts`: it adds the page to the **sidebar** and to the **global search**.
- Optional: one source in `components/global-search.tsx` (`SOURCES`) so your objects show up in the top-bar search.

## 4. The agent

Redo exercises 1 to 3 on **your** service: a read tool, a write tool with the delegated identity, a human validation
before the write. Update the **system prompt** (`AGENT_SYSTEM_PROMPT`): what your assistant does, what it does not do,
how it behaves when a rule refuses.

## 5. Rename the product

`PRODUCT_NAME` (backend, agent), `NEXT_PUBLIC_PRODUCT_NAME` and `NEXT_PUBLIC_ASSISTANT_NAME` (front),
`frontend/config/assistant.ts` (suggestions, labels).

## "Ready to show" checklist

- [ ] **One test per rule**, including every refusal.
- [ ] **Two users** in the tests: one sees and changes nothing of the other's.
- [ ] The agent can do **nothing** the user cannot do through the interface.
- [ ] Every write goes through a **confirmation**.
- [ ] Errors are **readable** (no traceback, no key, no `snake_case`).
- [ ] `docker compose up` works from a fresh clone; secrets are **not** in the repository.
- [ ] You can explain, in one sentence, **who decides what**: "the model proposes, Django decides".

## Domain ideas

| Domain | The action | The rule that refuses |
|---|---|---|
| Room booking | `book_room(room, start, end)` | slot already taken, room closed |
| Expense reports | `submit_expense(amount, receipt)` | ceiling exceeded, receipt missing |
| Customer support | `escalate_ticket(ticket)` | already escalated, not your ticket |
| Stock | `reserve_item(sku, qty)` | not enough stock |
| Leave | `request_leave(start, end)` | not enough balance, blocked period |
