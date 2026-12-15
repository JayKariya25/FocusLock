import createClient, { type Middleware } from "openapi-fetch";
import { clearSession, getSession } from "../auth/session";
import type { components, paths } from "./schema";

export type Schemas = components["schemas"];

/** Error with the backend's `{"error": {code, message, ...extra}}` shape (or a 422 detail). */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly extra: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const configured = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");
export const API_BASE = configured || window.location.origin;

const auth: Middleware = {
  onRequest({ request }) {
    const session = getSession();
    if (session) request.headers.set("Authorization", `Bearer ${session.token}`);
    return request;
  },
  onResponse({ response }) {
    // Expired / invalid session → back to the login page.
    if (response.status === 401 && getSession()) clearSession("expired");
    return response;
  },
};

export const api = createClient<paths>({
  baseUrl: API_BASE,
  fetch: (request) => globalThis.fetch(request), // resolved per call, so tests can stub it
});
api.use(auth);

interface ValidationDetail {
  loc?: (string | number)[];
  msg?: string;
}

export function toApiError(status: number, body: unknown): ApiError {
  if (body && typeof body === "object") {
    const b = body as { error?: Record<string, unknown>; detail?: unknown };
    if (b.error && typeof b.error.code === "string") {
      const { code, message, ...extra } = b.error;
      return new ApiError(status, code, String(message ?? code), extra);
    }
    if (Array.isArray(b.detail)) {
      const msg = (b.detail as ValidationDetail[])
        .map((d) => {
          const field = (d.loc ?? []).filter((p) => p !== "body").join(".");
          return field ? `${field}: ${d.msg}` : String(d.msg);
        })
        .join("; ");
      return new ApiError(status, "validation_error", msg || "Invalid input");
    }
  }
  return new ApiError(status, "http_error", `Request failed (HTTP ${status})`);
}

interface FetchResult<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Await an openapi-fetch call and return its data, or throw an ApiError. */
export async function call<T>(request: Promise<FetchResult<T>>): Promise<T> {
  let result: FetchResult<T>;
  try {
    result = await request;
  } catch {
    throw new ApiError(0, "network", "Can't reach the FocusLock server. Is it running?");
  }
  if (!result.response.ok) throw toApiError(result.response.status, result.error);
  return result.data as T;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Something went wrong";
}
