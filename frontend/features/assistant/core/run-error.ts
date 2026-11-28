/** A failed run, as the conversation shows it. */
export type RunError = {
  /** Message for the user: no technical detail. */
  message: string;
  retryable: boolean;
  /** Machine code (`agent_error`, `timeout`...), shown in the collapsed details. */
  code?: string;
  occurredAt: Date;
};

/**
 * Turns the error of a request that failed BEFORE the stream started (HTTP
 * refusal, network down, BFF 503...) into a message for the user.
 * The BFF answers `{"error": "...", "code": "..."}`: that text wins when present.
 */
export function failedRunMessage(error: unknown): string {
  const text = error instanceof Error ? error.message : typeof error === "string" ? error : "";
  const start = text.indexOf("{");
  if (start >= 0) {
    try {
      const body = JSON.parse(text.slice(start)) as { error?: unknown };
      if (typeof body.error === "string" && body.error) return body.error;
    } catch {
      // Not JSON: generic message below.
    }
  }
  if (/\b401\b/.test(text)) return "Your session has expired. Sign in again.";
  if (/\b(502|503|504)\b/.test(text)) return "The server is not answering. Try again in a moment.";
  if (/failed to fetch|network|load failed/i.test(text)) {
    return "Cannot reach the server. Check your connection and try again.";
  }
  return "The answer failed. Try again in a moment.";
}
