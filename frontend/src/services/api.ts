/**
 * One small wrapper around fetch() for every call to the Relay API.
 *
 * - Calls go to /api/v1/... on the same origin; Next.js forwards them to FastAPI
 *   (see next.config.ts). The browser sends the sign-in cookie automatically.
 * - State-changing requests (POST/PUT/PATCH/DELETE) carry the CSRF token: the
 *   value of the `relay_csrf` cookie copied into the `X-CSRF-Token` header. If
 *   the cookie is missing it is fetched first; a rejected token is refreshed
 *   and the request retried once. (Why: docs/SECURITY.md → CSRF.)
 * - Errors become ApiError with the backend's standard shape:
 *   { error: { code, message, fields?, request_id } }
 */

export const API_BASE = "/api/v1";
const CSRF_COOKIE = "relay_csrf";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export interface ApiErrorBody {
  code: string;
  message: string;
  fields?: Record<string, string>;
  request_id?: string | null;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string>;
  readonly requestId: string | null;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.name = "ApiError";
    this.status = status;
    this.code = body.code;
    this.fields = body.fields ?? {};
    this.requestId = body.request_id ?? null;
  }
}

function isErrorEnvelope(value: unknown): value is { error: ApiErrorBody } {
  if (typeof value !== "object" || value === null || !("error" in value)) return false;
  const error = (value as { error: unknown }).error;
  return typeof error === "object" && error !== null && "code" in error && "message" in error;
}

export interface RequestOptions extends Omit<RequestInit, "body"> {
  /** Plain object, sent as JSON. */
  json?: unknown;
  /** A file sent as the raw request body (image uploads, Phase 9). */
  file?: Blob;
  /**
   * Status codes that still carry a valid JSON body to return instead of
   * throwing (e.g. the health report returns 503 with a full report).
   */
  acceptStatuses?: number[];
}

export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  for (const part of document.cookie.split(";")) {
    const [key, ...rest] = part.trim().split("=");
    if (key === name) return decodeURIComponent(rest.join("="));
  }
  return null;
}

let csrfPromise: Promise<string> | null = null;

/** Ask the API for a CSRF token (it also sets the cookie). Shared by parallel calls. */
async function fetchCsrfToken(): Promise<string> {
  csrfPromise ??= fetch(`${API_BASE}/auth/csrf`, { credentials: "same-origin" })
    .then(async (response) => {
      const data = (await response.json()) as { csrf_token: string };
      return data.csrf_token;
    })
    .finally(() => {
      csrfPromise = null;
    });
  return csrfPromise;
}

async function csrfToken(forceRefresh = false): Promise<string | null> {
  if (!forceRefresh) {
    const fromCookie = readCookie(CSRF_COOKIE);
    if (fromCookie) return fromCookie;
  }
  try {
    return await fetchCsrfToken();
  } catch {
    return null; // the request itself will then report the network problem
  }
}

async function send(
  path: string,
  options: Omit<RequestOptions, "acceptStatuses">,
  csrf: string | null,
): Promise<Response> {
  const { json, file, headers, ...init } = options;
  try {
    return await fetch(`${API_BASE}${path}`, {
      credentials: "same-origin",
      ...init,
      headers: {
        Accept: "application/json",
        ...(json !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(file ? { "Content-Type": file.type || "application/octet-stream" } : {}),
        ...(csrf ? { "X-CSRF-Token": csrf } : {}),
        ...headers,
      },
      body: json !== undefined ? JSON.stringify(json) : file,
    });
  } catch {
    // The browser could not reach the Next.js server at all.
    throw new ApiError(0, {
      code: "NETWORK_ERROR",
      message: "Can't reach Relay. Check that the app is running and try again.",
    });
  }
}

const RETRY_DELAY_MS = 400;

function pause(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function isJsonResponse(response: Response): boolean {
  return (response.headers.get("content-type") ?? "").includes("application/json");
}

async function readBody(response: Response): Promise<unknown> {
  const contentType = response.headers.get("content-type") ?? "";
  return contentType.includes("application/json") ? response.json() : null;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { acceptStatuses = [], ...requestOptions } = options;
  const method = (requestOptions.method ?? "GET").toUpperCase();
  const needsCsrf = UNSAFE_METHODS.has(method);

  let response: Response;
  try {
    response = await send(path, requestOptions, needsCsrf ? await csrfToken() : null);
  } catch (error) {
    // Reading data is safe to repeat: try once more after a short pause
    // (e.g. the API was restarting after a code change).
    if (needsCsrf) throw error;
    await pause(RETRY_DELAY_MS);
    response = await send(path, requestOptions, null);
  }
  if (!needsCsrf && response.status >= 500 && !isJsonResponse(response)) {
    // The Next.js proxy answered instead of the API (connection reset or the
    // API restarting). Only reads are retried: a POST might already have run.
    await pause(RETRY_DELAY_MS);
    response = await send(path, requestOptions, null);
  }
  let data = await readBody(response);

  if (needsCsrf && response.status === 403 && isErrorEnvelope(data) && data.error.code === "CSRF_FAILED") {
    response = await send(path, requestOptions, await csrfToken(true));
    data = await readBody(response);
  }

  if (response.ok || acceptStatuses.includes(response.status)) {
    return data as T;
  }

  if (isErrorEnvelope(data)) {
    throw new ApiError(response.status, data.error);
  }

  // Not our JSON error shape: usually the backend is not running, so the
  // Next.js proxy answered with its own error page.
  throw new ApiError(response.status, {
    code: response.status >= 500 ? "BACKEND_UNAVAILABLE" : "HTTP_ERROR",
    message:
      response.status >= 500
        ? "The Relay API didn't answer. If this keeps happening, check that the backend is running (make up) and look at `make logs-backend`."
        : `Request failed (${response.status}).`,
    request_id: response.headers.get("x-request-id"),
  });
}

/** True when the error means "you're not signed in" (send the user to Login). */
export function isUnauthenticated(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}
