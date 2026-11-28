"use client";

import { createContext, useContext, useState } from "react";
import { CopilotChatInput, type CopilotChatInputProps } from "@copilotkit/react-core/v2";
import { ChevronDown, RotateCcw, TriangleAlert, X } from "lucide-react";

import type { RunError } from "../core/run-error";

type RunErrorValue = { error: RunError | null; retry: () => void; dismiss: () => void };

export const RunErrorContext = createContext<RunErrorValue>({ error: null, retry: () => {}, dismiss: () => {} });

const TIME = new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" });

/**
 * A failed answer, INSIDE the conversation: a card right above the input (always
 * visible, no scrolling) with "Try again". The technical code stays collapsed;
 * a stack trace is never shown (browser console only).
 */
export function RunErrorCard() {
  const { error, retry, dismiss } = useContext(RunErrorContext);
  const [details, setDetails] = useState(false);
  if (!error) return null;

  return (
    <div
      role="alert"
      className="mx-auto mb-2 w-full max-w-3xl rounded-lg border border-red-300 bg-red-50 p-3 text-red-950 dark:border-red-900 dark:bg-red-950/40 dark:text-red-100"
    >
      <div className="flex items-start gap-2">
        <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium">The answer did not come through</p>
          <p className="mt-0.5 text-sm opacity-80">{error.message}</p>
          <button
            type="button"
            onClick={() => setDetails(!details)}
            aria-expanded={details}
            className="mt-1.5 inline-flex items-center gap-1 text-xs opacity-70 hover:opacity-100"
          >
            <ChevronDown aria-hidden className={`size-3 transition-transform ${details ? "rotate-180" : ""}`} />
            Details
          </button>
          {details && (
            <dl className="mt-1 grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 font-mono text-[11px] opacity-80">
              <dt>Code</dt>
              <dd>{error.code ?? "unknown"}</dd>
              <dt>Time</dt>
              <dd>{TIME.format(error.occurredAt)}</dd>
            </dl>
          )}
          {error.retryable && (
            <button
              type="button"
              onClick={retry}
              className="mt-2 inline-flex h-8 items-center gap-1.5 rounded-md border border-current/30 px-3 text-sm font-medium hover:bg-black/5 dark:hover:bg-white/10"
            >
              <RotateCcw aria-hidden className="size-3.5" />
              Try again
            </button>
          )}
        </div>
        <button
          type="button"
          onClick={dismiss}
          className="inline-flex size-6 items-center justify-center rounded-md hover:bg-black/5 dark:hover:bg-white/10"
          aria-label="Close the error message"
          title="Close"
        >
          <X aria-hidden className="size-3.5" />
        </button>
      </div>
    </div>
  );
}

/** `input` slot of the chat: the error card (if any) above the usual input. */
export function InputWithError(props: CopilotChatInputProps) {
  return (
    <>
      <RunErrorCard />
      <CopilotChatInput {...props} />
    </>
  );
}
