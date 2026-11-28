import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/session-client", () => ({ redirectToLogin: vi.fn() }));

import { apiJson } from "@/lib/api-fetch";
import { clientIpFrom } from "@/lib/ip-client";
import { isTokenExpired, sanitizeNextPath, withSafeNext } from "@/lib/jwt-claims";
import { isCrossSiteRequest } from "@/lib/origin";
import { redirectToLogin } from "@/lib/session-client";

afterEach(() => vi.restoreAllMocks());

function jwt(payload: object): string {
  const encode = (value: object) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${encode({ alg: "HS256" })}.${encode(payload)}.sig`;
}

describe("jwt-claims", () => {
  it("treats a past exp, a missing exp and garbage as expired", () => {
    expect(isTokenExpired(jwt({ exp: 1 }))).toBe(true);
    expect(isTokenExpired(jwt({}))).toBe(true);
    expect(isTokenExpired("garbage")).toBe(true);
  });

  it("accepts a token that lives long enough, honouring the skew", () => {
    const token = jwt({ exp: Math.floor(Date.now() / 1000) + 120 });
    expect(isTokenExpired(token)).toBe(false);
    expect(isTokenExpired(token, 300)).toBe(true);
  });

  it.each(["//evil.com", "https://evil.com", "/\t/evil.com", "/a\\b", "", null])(
    "rejects the unsafe next path %j",
    (value) => expect(sanitizeNextPath(value as string | null)).toBeNull(),
  );

  it("keeps an internal path and builds the login URL", () => {
    expect(sanitizeNextPath("/chat?x=1")).toBe("/chat?x=1");
    expect(withSafeNext("/login", "/chat")).toBe("/login?next=%2Fchat");
    expect(withSafeNext("/login", "//evil.com")).toBe("/login");
  });
});

describe("clientIpFrom", () => {
  it("is unknown when no trusted proxy is declared", () => {
    expect(clientIpFrom("1.2.3.4", 0)).toBe("");
  });

  it("takes the element `hops` from the end, never the first one (client-chosen)", () => {
    expect(clientIpFrom("6.6.6.6, 203.0.113.7, 10.0.0.1", 2)).toBe("203.0.113.7");
    expect(clientIpFrom("203.0.113.7", 1)).toBe("203.0.113.7");
  });

  it("rejects anything that is not an IP", () => {
    expect(clientIpFrom("not-an-ip", 1)).toBe("");
  });
});

describe("isCrossSiteRequest", () => {
  const headers = (values: Record<string, string>) => ({ get: (name: string) => values[name] ?? null });

  it("never blocks safe methods", () => {
    expect(isCrossSiteRequest("GET", headers({ "sec-fetch-site": "cross-site" }))).toBe(false);
  });

  it("blocks a cross-site write and a foreign Origin", () => {
    expect(isCrossSiteRequest("POST", headers({ "sec-fetch-site": "cross-site" }))).toBe(true);
    expect(isCrossSiteRequest("POST", headers({ host: "app.test", origin: "https://evil.test" }))).toBe(true);
  });

  it("allows the same origin and non-browser clients", () => {
    expect(isCrossSiteRequest("POST", headers({ host: "app.test", origin: "http://app.test" }))).toBe(false);
    expect(isCrossSiteRequest("POST", headers({ host: "app.test" }))).toBe(false);
  });
});

describe("apiJson", () => {
  const reply = (body: unknown, init: ResponseInit = {}, type = "application/json") =>
    new Response(body === null ? null : JSON.stringify(body), { headers: { "content-type": type }, ...init });

  it("returns data on success", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({ id: 1 })));
    expect(await apiJson("/api/x")).toEqual({ ok: true, status: 200, data: { id: 1 } });
  });

  it("surfaces the server message, then the fallback", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({ error: "Nope" }, { status: 400 })));
    expect(await apiJson("/api/x")).toMatchObject({ ok: false, status: 400, message: "Nope" });

    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({}, { status: 500 })));
    expect(await apiJson("/api/x", { fallback: "Custom" })).toMatchObject({ message: "Custom" });
  });

  it("never throws on a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    expect(await apiJson("/api/x")).toMatchObject({ ok: false, status: 0 });
  });

  it("redirects to sign-in when the proxy answers HTML with a 200", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply(null, {}, "text/html")));
    expect(await apiJson("/api/x")).toMatchObject({ ok: false, status: 401, silent: true });
    expect(redirectToLogin).toHaveBeenCalled();
  });
});
