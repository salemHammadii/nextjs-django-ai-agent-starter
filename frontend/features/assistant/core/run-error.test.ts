import { describe, expect, it } from "vitest";

import { failedRunMessage } from "./run-error";

describe("failedRunMessage", () => {
  it("uses the message of a JSON body from the BFF", () => {
    const error = new Error('HTTP 503: {"error":"Service unavailable.","code":"upstream_unavailable"}');
    expect(failedRunMessage(error)).toBe("Service unavailable.");
  });
  it("explains an expired session", () => {
    expect(failedRunMessage(new Error("HTTP error 401"))).toMatch(/session has expired/);
  });
  it("explains a server that does not answer", () => {
    expect(failedRunMessage(new Error("HTTP error 502"))).toMatch(/not answering/);
  });
  it("explains a network failure", () => {
    expect(failedRunMessage(new TypeError("Failed to fetch"))).toMatch(/Cannot reach/);
  });
  it("falls back to a generic message", () => {
    expect(failedRunMessage(undefined)).toMatch(/failed/);
  });
});
