import { afterEach, describe, expect, it, vi } from "vitest";
import { jsonResponse } from "@/test/render";
import { ApiError, buildQuery, request, UNAUTHORIZED_EVENT } from "./client";

afterEach(() => vi.restoreAllMocks());

describe("buildQuery", () => {
  it("drops empty values", () => {
    expect(buildQuery({ q: "grace", page: 2, favourite: true, key: "", folder_id: undefined, x: null })).toBe(
      "?q=grace&page=2&favourite=true",
    );
    expect(buildQuery()).toBe("");
  });
});

describe("request", () => {
  it("sends JSON to the same-origin /api path", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ ok: 1 }));
    const res = await request<{ ok: number }>("/projects", { method: "POST", body: { title: "A" } });
    expect(res).toEqual({ ok: 1 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/projects");
    expect(init?.method).toBe("POST");
    expect(init?.credentials).toBe("same-origin");
    expect(init?.body).toBe(JSON.stringify({ title: "A" }));
  });

  it("returns undefined for 204", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await expect(request("/projects/1", { method: "DELETE" })).resolves.toBeUndefined();
  });

  it("maps structured errors and field errors", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse(
        {
          error: {
            code: "validation_error",
            message: "Request validation failed",
            details: [{ field: "password", message: "Value error, must contain at least one letter and one number" }],
          },
        },
        422,
      ),
    );
    const err = (await request("/auth/register", { method: "POST", body: {} }).catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(err.fieldErrors).toEqual({ password: "must contain at least one letter and one number" });
  });

  it("announces 401s outside the auth endpoints", async () => {
    const listener = vi.fn();
    window.addEventListener(UNAUTHORIZED_EVENT, listener);
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      jsonResponse({ error: { code: "unauthorized", message: "Authentication required", details: null } }, 401),
    );
    await expect(request("/dashboard")).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);
    await expect(request("/auth/login", { method: "POST", body: {} })).rejects.toMatchObject({ status: 401 });
    expect(listener).toHaveBeenCalledTimes(1);
    window.removeEventListener(UNAUTHORIZED_EVENT, listener);
  });

  it("gives a friendly message for server errors without a body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("oops", { status: 502 }));
    await expect(request("/dashboard")).rejects.toMatchObject({ code: "http_error", message: "The server had a problem. Please try again." });
  });
});
