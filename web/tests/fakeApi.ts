/** A tiny in-test backend: route table → Response, stubbed in as global fetch. */
import { vi } from "vitest";
import { POLICY, report, settingsOut, status } from "./fixtures";

export interface Req {
  method: string;
  path: string;
  params: Record<string, string>;
  query: URLSearchParams;
  body: unknown;
  headers: Headers;
}
type Handler = (req: Req) => unknown;

export function json(body: unknown, statusCode = 200, headers: Record<string, string> = {}) {
  return new Response(statusCode === 204 ? null : JSON.stringify(body), {
    status: statusCode,
    headers: { "content-type": "application/json", ...headers },
  });
}

export function apiError(statusCode: number, code: string, message: string, extra = {}) {
  return json({ error: { code, message, ...extra } }, statusCode);
}

export const DEFAULT_ROUTES: Record<string, Handler> = {
  "GET /state": () => status(),
  "GET /settings": () => settingsOut(),
  "GET /settings/policy": () => POLICY,
  "GET /days/current/tasks": () => [],
  "GET /unlock-events": () => [],
  "GET /rules": () => [],
  "GET /contacts": () => [],
  "GET /call-events": () => [],
  "GET /devices": () => [],
  "GET /reports/monthly": () => report(),
};

export function mockApi(routes: Record<string, Handler> = {}) {
  const table = { ...DEFAULT_ROUTES, ...routes };
  const compiled = Object.entries(table).map(([key, handler]) => {
    const [method, pattern] = key.split(" ") as [string, string];
    const names: string[] = [];
    const re = new RegExp(
      `^${pattern.replace(/:(\w+)/g, (_, n: string) => (names.push(n), "([^/]+)"))}$`,
    );
    return { method, re, names, handler };
  });
  const calls: Req[] = [];

  const fetchMock = vi.fn(async (input: Request) => {
    const url = new URL(input.url);
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const text = input.method === "GET" ? "" : await input.text();
    for (const r of compiled) {
      const m = r.method === input.method ? r.re.exec(path) : null;
      if (!m) continue;
      const params = Object.fromEntries(r.names.map((n, i) => [n, m[i + 1] ?? ""]));
      const req: Req = {
        method: input.method, path, params, query: url.searchParams,
        body: text ? JSON.parse(text) : undefined, headers: input.headers,
      };
      calls.push(req);
      const out = await r.handler(req);
      return out instanceof Response ? out : json(out);
    }
    return apiError(404, "not_found", `${input.method} ${path}`);
  });
  vi.stubGlobal("fetch", fetchMock);

  return {
    calls,
    fetchMock,
    /** Calls to one route, e.g. api.called("POST /days/current/start"). */
    called: (key: string) => calls.filter((c) => `${c.method} ${c.path}` === key),
  };
}
