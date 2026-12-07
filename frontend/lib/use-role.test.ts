import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { isAdminRole, loadMe, resetMeCache } from "@/lib/use-role";

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

beforeEach(() => resetMeCache());
afterEach(() => vi.unstubAllGlobals());

describe("role helpers", () => {
  it("only an admin is an admin: anything unknown is a reader", () => {
    expect(isAdminRole("admin")).toBe(true);
    expect(isAdminRole("reader")).toBe(false);
    expect(isAdminRole(undefined)).toBe(false);
    expect(isAdminRole(null)).toBe(false);
  });

  it("reads /api/auth/me once and caches it", async () => {
    const fetchMock = vi.fn().mockImplementation(async () => json({ role: "admin" }));
    vi.stubGlobal("fetch", fetchMock);
    expect(await loadMe()).toEqual({ role: "admin" });
    expect(await loadMe()).toEqual({ role: "admin" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/auth/me");
  });

  it("does not cache a failure: the next call retries", async () => {
    const fetchMock = vi
      .fn()
      .mockImplementationOnce(async () => json({ error: "down" }, 503))
      .mockImplementationOnce(async () => json({ role: "reader" }));
    vi.stubGlobal("fetch", fetchMock);
    expect(await loadMe()).toBeNull();
    expect(await loadMe()).toEqual({ role: "reader" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
