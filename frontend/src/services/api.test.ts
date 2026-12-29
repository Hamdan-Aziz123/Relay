import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiRequest, readCookie } from "./api";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function clearCookies() {
  for (const part of document.cookie.split(";")) {
    const name = part.split("=")[0]?.trim();
    if (name) document.cookie = `${name}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`;
  }
}

beforeEach(clearCookies);
afterEach(() => {
  vi.unstubAllGlobals();
  clearCookies();
});

describe("apiRequest", () => {
  it("calls /api/v1 on the same origin and returns JSON", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ status: "ok" }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiRequest("/health")).resolves.toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/health", expect.objectContaining({ credentials: "same-origin" }));
  });

  it("turns the standard error shape into ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(
          { error: { code: "VALIDATION_ERROR", message: "Some fields are invalid.", fields: { email: "bad" }, request_id: "abc123" } },
          422,
        ),
      ),
    );
    const error = await apiRequest("/leads").catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 422, code: "VALIDATION_ERROR", fields: { email: "bad" }, requestId: "abc123" });
  });

  it("explains when the backend is not running", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("Bad Gateway", { status: 502 })));
    await expect(apiRequest("/health")).rejects.toMatchObject({ code: "BACKEND_UNAVAILABLE" });
  });

  it("explains network failures", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    await expect(apiRequest("/health")).rejects.toMatchObject({ code: "NETWORK_ERROR", status: 0 });
  });

  it("retries a read once when the proxy answers instead of the API", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response("Internal Server Error", { status: 500 }))
      .mockResolvedValueOnce(jsonResponse({ status: "ok" }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiRequest("/health")).resolves.toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("never repeats a write on its own", async () => {
    document.cookie = "relay_csrf=t; path=/";
    const fetchMock = vi.fn().mockResolvedValue(new Response("Internal Server Error", { status: 500 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiRequest("/leads", { method: "POST", json: {} })).rejects.toMatchObject({ code: "BACKEND_UNAVAILABLE" });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("sends JSON bodies with the CSRF token from the cookie", async () => {
    document.cookie = "relay_csrf=token-from-cookie; path=/";
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ id: "1" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/leads", { method: "POST", json: { name: "Ahmed" } });
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Record<string, string>;
    expect(init.body).toBe(JSON.stringify({ name: "Ahmed" }));
    expect(headers["Content-Type"]).toBe("application/json");
    expect(headers["X-CSRF-Token"]).toBe("token-from-cookie");
  });

  it("fetches a CSRF token first when there is no cookie, and not for GET", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ csrf_token: "fresh-token" }))
      .mockResolvedValueOnce(jsonResponse({}, 200))
      .mockResolvedValueOnce(jsonResponse({}, 200));
    vi.stubGlobal("fetch", fetchMock);
    await apiRequest("/auth/logout", { method: "POST" });
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/auth/csrf");
    expect((fetchMock.mock.calls[1]?.[1] as RequestInit).headers).toMatchObject({ "X-CSRF-Token": "fresh-token" });
    await apiRequest("/auth/me");
    expect((fetchMock.mock.calls[2]?.[1] as RequestInit).headers).not.toHaveProperty("X-CSRF-Token");
  });

  it("refreshes a rejected CSRF token and retries once", async () => {
    document.cookie = "relay_csrf=stale; path=/";
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ error: { code: "CSRF_FAILED", message: "x" } }, 403))
      .mockResolvedValueOnce(jsonResponse({ csrf_token: "new" }))
      .mockResolvedValueOnce(jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(apiRequest("/team/invitations", { method: "POST", json: {} })).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("reads cookies by name", () => {
    document.cookie = "a=1; path=/";
    document.cookie = "relay_csrf=abc%3D; path=/";
    expect(readCookie("relay_csrf")).toBe("abc=");
    expect(readCookie("missing")).toBeNull();
  });
});
