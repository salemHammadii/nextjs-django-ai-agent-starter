import { describe, expect, it } from "vitest";

import { upstreamPath } from "@/lib/bff-proxy";

describe("upstreamPath", () => {
  it("builds the Django path from safe segments and keeps the query string", () => {
    expect(upstreamPath("library", ["books"], "?q=py&page_size=100")).toBe("/api/v1/library/books?q=py&page_size=100");
    expect(upstreamPath("library", ["books", "3f2a-9b", "borrow"], "")).toBe("/api/v1/library/books/3f2a-9b/borrow");
  });

  it.each([[[".."]], [["books", ".."]], [["a/b"]], [["%2e%2e"]], [["books", ""]], [["a b"]], [["a?b"]], [[]]])(
    "refuses segments that could escape the prefix: %j",
    (segments) => expect(upstreamPath("library", segments as string[], "")).toBeNull(),
  );
});
