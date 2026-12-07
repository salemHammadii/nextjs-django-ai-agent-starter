import { afterEach, describe, expect, it, vi } from "vitest";

import { abandonUpload, fieldDocumentFrom, provisionalIds, uploadDocument, type FieldDocument } from "@/lib/document-upload";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

const summary = { id: "d1", title: "Doc", filename: "doc.pdf", content_type: "application/pdf", size: 10 };

afterEach(() => vi.unstubAllGlobals());

describe("uploadDocument", () => {
  it("sends the file as multipart with the provisional flag by default", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(summary, 201));
    vi.stubGlobal("fetch", fetchMock);

    const result = await uploadDocument(new File(["x"], "doc.pdf", { type: "application/pdf" }));

    expect(result).toEqual({ ok: true, document: summary });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/documents");
    expect(init.method).toBe("POST");
    const form = init.body as FormData;
    expect(form.get("provisional")).toBe("1");
    expect((form.get("file") as File).name).toBe("doc.pdf");
    // The multipart boundary must be left to the browser.
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("omits the flag for a permanent upload", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(summary, 201));
    vi.stubGlobal("fetch", fetchMock);
    await uploadDocument(new File(["x"], "a.txt"), { provisional: false });
    expect((fetchMock.mock.calls[0][1].body as FormData).has("provisional")).toBe(false);
  });

  it("reports a server error instead of throwing", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ error: "Too big", code: "too_large" }, 413)));
    expect(await uploadDocument(new File(["x"], "a.txt"))).toEqual({ ok: false, message: "Too big" });
  });

  it("reports a network failure instead of throwing", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    const result = await uploadDocument(new File(["x"], "a.txt"));
    expect(result.ok).toBe(false);
  });
});

describe("abandonUpload", () => {
  it("deletes with the provisional flag", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    abandonUpload("abc");
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/documents/abc?provisional=1");
    expect(fetchMock.mock.calls[0][1].method).toBe("DELETE");
  });

  it("never throws, whatever happens", async () => {
    const unhandled = vi.fn();
    process.on("unhandledRejection", unhandled);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    expect(() => abandonUpload("abc")).not.toThrow();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ error: "nope" }, 500)));
    expect(() => abandonUpload("abc")).not.toThrow();
    await new Promise((resolve) => setTimeout(resolve, 10));
    process.off("unhandledRejection", unhandled);
    expect(unhandled).not.toHaveBeenCalled();
  });
});

describe("field documents", () => {
  it("an attached document is not provisional, so it is never sent nor abandoned", () => {
    const attached = fieldDocumentFrom(summary);
    expect(attached).toMatchObject({ id: "d1", provisional: false, state: "ready", name: "doc.pdf" });
    expect(provisionalIds([attached])).toEqual([]);
  });

  it("only finished provisional uploads are sent on submit", () => {
    const base: FieldDocument = { key: "k", id: "x", name: "n", mime: "", size: 1, provisional: true, state: "ready" };
    const docs: FieldDocument[] = [
      base,
      { ...base, key: "k2", id: null, state: "uploading" },
      { ...base, key: "k3", id: "y", state: "error" },
    ];
    expect(provisionalIds(docs)).toEqual(["x"]);
  });
});
