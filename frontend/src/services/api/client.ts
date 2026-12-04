import type { ApiErrorBody } from "@/types/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** Field-level messages from a 422 validation error, keyed by field name. */
  get fieldErrors(): Record<string, string> {
    if (this.code !== "validation_error" || !Array.isArray(this.details)) return {};
    const out: Record<string, string> = {};
    for (const d of this.details as { field?: string; message?: string }[]) {
      if (d.field && d.message && !out[d.field]) out[d.field] = d.message.replace(/^Value error, /, "");
    }
    return out;
  }
}

type Query = Record<string, string | number | boolean | undefined | null>;

export function buildQuery(params?: Query): string {
  if (!params) return "";
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

/** Fired when any request comes back 401, so the app can return to the login screen. */
export const UNAUTHORIZED_EVENT = "ams:unauthorized";

/** Parse a fetch/XHR response body into data or an ApiError (shared by fetch and XHR paths). */
export function toApiError(status: number, statusText: string, data: unknown): ApiError {
  const err = (data as ApiErrorBody | null)?.error;
  return new ApiError(
    status,
    err?.code ?? "http_error",
    err?.message ?? (status >= 500 ? "The server had a problem. Please try again." : statusText || "Request failed"),
    err?.details ?? null,
  );
}

export async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; query?: Query; signal?: AbortSignal } = {},
): Promise<T> {
  const res = await fetch(`/api${path}${buildQuery(options.query)}`, {
    method: options.method ?? "GET",
    credentials: "same-origin",
    headers: options.body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: options.signal,
  });

  if (res.status === 204) return undefined as T;

  let data: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw toApiError(res.status, res.statusText, data);
  }
  return data as T;
}
