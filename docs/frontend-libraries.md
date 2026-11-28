# The front-end libraries, and why they are here

| Library | Role in the project |
|---|---|
| **next** (16) | The framework: pages, API routes (`app/api/*`) that act as the BFF, and `proxy.ts` (replaces `middleware.ts`) which protects the pages. |
| **react / react-dom** (19) | The interface. |
| **@copilotkit/react-core** | Browser side: `<CopilotKit>` (provider) and `<CopilotChat>` (the chat UI), plus the hooks (`useAgent`, `useInterrupt`, `useRenderTool`...) for the exercises. |
| **@copilotkit/runtime** | Next server side: the "runtime" that receives chat requests and relays them to the agent. |
| **@ag-ui/client** | Client of the **AG-UI** protocol (an event stream between a UI and an agent). `HttpAgent` calls the Django gateway. |
| **tailwindcss** (4) + **tw-animate-css** | Utility styles and animations. |
| **radix-ui**, **class-variance-authority**, **clsx**, **tailwind-merge** | Accessible component building blocks (shadcn/ui) and CSS class merging (`cn()`). |
| **cmdk** | The list behind the **global search** in the top bar (keyboard navigation, selection). |
| **lucide-react** | Icons. |
| **react-hook-form** + **zod** + **@hookform/resolvers** | Forms (sign-in, OTP) and validation of their fields. |
| **next-themes** | Light / dark theme. |
| **sonner** | Notifications (toasts). |
| **docx-preview** | Lays out a Word (`.docx`) file in the browser for the document preview (loaded on demand, ~100 KB). |
| **vitest** (dev) | Unit tests of `lib/`. |
| **typescript**, **eslint** (dev) | Types and code rules (including the boundary of the `assistant` module). |

Everything else (table, dialogs, forms, sidebar frame) reuses the libraries above: `DataTable`, `ConfirmDialog` and
`FormDialog` are written by hand in `frontend/components`, with no extra dependency. The sidebar primitives
(`components/ui/sidebar.tsx`) come from shadcn/ui.
