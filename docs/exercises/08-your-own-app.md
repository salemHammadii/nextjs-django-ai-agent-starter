# Exercise 08: Plug in your own business application

**Goal.** Replace the Library and the Tasks with **your** domain (bookings, stock, customer support, expense
reports...) and plug the agent into it, applying every practice of the [system design](../system-design.md).

**Effort.** 2 to 5 days. **Prerequisites.** Exercises 01 to 03 at least.

The Library and the Tasks are examples of the shape to follow. This page maps each practice to the file you create.

## 1. Pick a small domain

Two or three objects, **one action that matters** (the verb of your app: borrow, book, approve...) and **one rule
that can refuse** (out of stock, slot taken, amount too high). The refusals are what make the agent interesting, and
safe.

| Domain | The action | The rule that refuses |
|---|---|---|
| Room booking | `book_room(room, start, end)` | slot already taken, room closed |
| Expense reports | `submit_expense(amount, receipt)` | ceiling exceeded, receipt missing |
| Customer support | `escalate_ticket(ticket)` | already escalated, not your ticket |
| Stock | `reserve_item(sku, qty)` | not enough stock |
| Leave | `request_leave(start, end)` | not enough balance, blocked period |

Write down, before coding: who can read each object, who can change it, and what the agent may do for them.

## 2. Map the practices onto your domain

| Practice (system design) | What you create for your app |
|---|---|
| [3. One function per rule](../system-design.md#3-one-business-function-per-rule) | `backend/apps/<app>/services.py`: functions with `user` first, one error class with `code` and `message` |
| [4. One permission decision](../system-design.md#4-one-permission-decision-per-concern) | `visible_<things>(user)` and `managed_<things>(user)` querysets in `services.py`; reuse `is_library_admin` or add a role in `apps/users/roles.py` |
| [5. Never trust a client id](../system-design.md#5-never-trust-a-client-id) | every id goes through a filtered queryset (`managed_x(user).filter(pk=id).first()`), a miss is "not found" |
| [6. Provisional uploads](../system-design.md#6-provisional-uploads) | a foreign key to `documents.Document` (`related_name` readable), `attachable_document` then `confirm` in your `@transaction.atomic` service. Add your reverse relation to `apps/documents/acl.py` if the attachment should be visible to others |
| [10. Server-side search and pagination](../system-design.md#10-search-and-pagination-happen-on-the-server) | a `search_<things>(user, ...)` function returning a queryset; `EnvelopePagination` in the viewset |
| [11. The database enforces invariants](../system-design.md#11-let-the-database-enforce-the-invariants) | `UniqueConstraint`, `CheckConstraint`, `select_for_update` for the action that can race |
| [12. Background work](../system-design.md#12-background-work-celery-idempotent-one-entry-point) | a Celery task with one entry function, safe to run twice |
| [13. Tests](../system-design.md#13-tests-at-the-right-level) | `backend/apps/<app>/tests/`: services, then API, with two users |

### Backend skeleton

```
backend/apps/<app>/
  models.py        tables (inherit TimeStampedModel: UUID and dates), constraints
  services.py      THE RULES (depend on neither DRF nor HTTP)
  serializers.py   what the API shows
  views.py         thin: parse, call the service, map `code` to an HTTP status (ERROR_STATUS)
  urls.py          a SimpleRouter(trailing_slash=False)
  admin.py
  management/commands/seed_demo_<app>.py    idempotent demo data
  tests/
```

Register the app in `INSTALLED_APPS` and in `config/urls.py` (`path("api/v1/", include("apps.<app>.urls"))`), run
`makemigrations`, and write the idempotent seed. Start from `apps/library`: it is the model to follow.

For every function of `services.py` ask: "who is allowed?". The answer is in the code, never in the interface.

## 3. The interface

- One BFF route: `frontend/app/api/<app>/[...path]/route.ts` using `makeProxyHandlers` (see
  `app/api/library/[...path]/route.ts`).
- One page: `frontend/app/(app)/<app>/page.tsx`, reusing `DataTable`, `FormDialog`, `ConfirmDialog`,
  `DocumentField` and `DocumentPreviewDialog`. Look before you create: if a component exists, extend it.
- Role-aware buttons with `useRole()` (`frontend/lib/use-role.ts`). This only hides actions: Django still refuses.
- One entry in `frontend/config/navigation.ts`: it adds the page to the sidebar and to the global search.
- Presentational pieces that the chat will reuse (a card like `BookCard`, a form that takes `submit` from its
  container, see [exercise 04](04-render-tool-results.md)).

## 4. The agent

Redo exercises 01 to 04 on **your** services:

1. A read tool that calls `search_<things>`, bounded, returning the same shape as your serializer.
2. A write tool that calls your action service, with the identity from the signed delegation and no identity
   argument.
3. Human validation in front of every write that commits.
4. A renderer for each tool result, reusing your presentational components.

Update `AGENT_SYSTEM_PROMPT`: what your assistant does, what it does not do, and how to behave when a rule refuses
(explain the `error`, propose an alternative, never retry the same call).

## 5. Rename the product

`PRODUCT_NAME` (backend, agent), `NEXT_PUBLIC_PRODUCT_NAME` and `NEXT_PUBLIC_ASSISTANT_NAME` (front end), and
`frontend/config/assistant.ts` (suggestions, labels).

## "Ready to show" checklist

Use the [feature checklist](../system-design.md#checklist-for-a-new-feature), plus:

- [ ] One test per rule, including every refusal.
- [ ] Two users in the tests: one sees and changes nothing of the other's.
- [ ] The agent can do nothing the user cannot do through the interface.
- [ ] Every write goes through a confirmation.
- [ ] Errors are readable (no traceback, no key, no `snake_case`).
- [ ] `docker compose up` works from a fresh clone, and secrets are not in the repository.
- [ ] You can say in one sentence who decides what: "the model proposes, Django decides".

## Official docs

- Django: <https://docs.djangoproject.com> · Django REST framework: <https://www.django-rest-framework.org>
- The other exercises of this folder.
