import { describe, expect, it } from "vitest";

import { displayUrl, formatLabel, formatSize, mimeFromName, previewMode } from "@/lib/document-preview";
import { parseSnippet } from "@/lib/highlight";

describe("document preview logic", () => {
  it("deduces the MIME from the name when the server gave none", () => {
    expect(mimeFromName("report.PDF")).toBe("application/pdf");
    expect(mimeFromName("noext")).toBe("application/octet-stream");
  });

  it("picks the right preview mode", () => {
    expect(previewMode({ name: "a.png", mime: "" })).toBe("image");
    expect(previewMode({ name: "a.pdf", mime: "application/pdf" })).toBe("frame");
    expect(previewMode({ name: "a.txt", mime: "text/plain" })).toBe("frame");
    expect(previewMode({ name: "a.docx", mime: "" })).toBe("word");
    expect(previewMode({ name: "a.zip", mime: "" })).toBe("none");
  });

  it("never previews an SVG as an image (it can carry scripts)", () => {
    expect(previewMode({ name: "a.svg", mime: "image/svg+xml" })).toBe("none");
  });

  it("asks the backend for inline display, but leaves blob and data URLs alone", () => {
    expect(displayUrl("/api/documents/1/file")).toBe("/api/documents/1/file?disposition=inline");
    expect(displayUrl("/x?y=1")).toBe("/x?y=1&disposition=inline");
    expect(displayUrl("blob:abc")).toBe("blob:abc");
  });

  it("formats sizes and labels", () => {
    expect(formatSize(null)).toBe("");
    expect(formatSize(512)).toBe("512 B");
    expect(formatSize(2048)).toBe("2 KB");
    expect(formatSize(3 * 1024 * 1024)).toBe("3.0 MB");
    expect(formatLabel("", "a.docx")).toBe("Word");
  });
});

describe("parseSnippet", () => {
  it("splits matches from plain text", () => {
    expect(parseSnippet("the \u27e6budget\u27e7 grew")).toEqual([
      { text: "the ", match: false },
      { text: "budget", match: true },
      { text: " grew", match: false },
    ]);
  });

  it("keeps HTML as inert text (the markers are the only syntax)", () => {
    expect(parseSnippet("<b>x</b> \u27e6y\u27e7")).toEqual([
      { text: "<b>x</b> ", match: false },
      { text: "y", match: true },
    ]);
  });

  it("survives an unclosed marker and an empty string", () => {
    expect(parseSnippet("abc \u27e6def")).toEqual([{ text: "abc def", match: false }]);
    expect(parseSnippet("")).toEqual([]);
  });
});
