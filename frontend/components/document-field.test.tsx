// @vitest-environment jsdom
import { act, createElement, useEffect, useState } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentField } from "@/components/document-field";
import type { FieldDocument } from "@/lib/document-upload";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
const summary = { id: "d1", title: "Doc", filename: "doc.pdf", content_type: "application/pdf", size: 4 };

let container: HTMLDivElement;
let root: Root;
let latest: FieldDocument[] = [];

function Harness({ multiple }: { multiple?: boolean }) {
  const [value, setValue] = useState<FieldDocument[]>([]);
  useEffect(() => {
    latest = value;
  }, [value]);
  return createElement(DocumentField, { label: "File", value, onChange: setValue, multiple });
}

async function pick(file: File) {
  const input = container.querySelector<HTMLInputElement>('input[type="file"]')!;
  Object.defineProperty(input, "files", { value: [file], configurable: true });
  await act(async () => {
    input.dispatchEvent(new Event("change", { bubbles: true }));
  });
}

beforeEach(() => {
  container = document.createElement("div");
  document.body.appendChild(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => root.unmount());
  container.remove();
  vi.unstubAllGlobals();
});

describe("DocumentField", () => {
  it("uploads provisionally when a file is picked, then offers preview and remove", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(summary, 201));
    vi.stubGlobal("fetch", fetchMock);
    act(() => root.render(createElement(Harness)));

    await pick(new File(["data"], "doc.pdf", { type: "application/pdf" }));

    expect((fetchMock.mock.calls[0][1].body as FormData).get("provisional")).toBe("1");
    expect(latest).toMatchObject([{ id: "d1", provisional: true, state: "ready" }]);
    expect(container.querySelector('[aria-label="Preview doc.pdf"]')).not.toBeNull();
  });

  it("abandons the upload when the file is removed", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(json(summary, 201)).mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    act(() => root.render(createElement(Harness)));
    await pick(new File(["data"], "doc.pdf", { type: "application/pdf" }));

    await act(async () => container.querySelector<HTMLButtonElement>('[aria-label="Remove doc.pdf"]')!.click());

    expect(latest).toEqual([]);
    expect(fetchMock.mock.calls[1][0]).toBe("/api/documents/d1?provisional=1");
    expect(fetchMock.mock.calls[1][1].method).toBe("DELETE");
  });

  it("shows the server error and keeps the file out of the submit list", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ error: "Unsupported type.", code: "x" }, 400)));
    act(() => root.render(createElement(Harness)));
    await pick(new File(["data"], "a.exe"));
    expect(container.textContent).toContain("Unsupported type.");
    expect(latest[0]).toMatchObject({ state: "error", id: null });
  });
});
