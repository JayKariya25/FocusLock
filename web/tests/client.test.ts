import { api, ApiError, call, toApiError } from "../src/api/client";
import { getSession, setSession } from "../src/auth/session";
import { apiError, mockApi } from "./fakeApi";
import { status } from "./fixtures";

const future = () => new Date(Date.now() + 3_600_000).toISOString();

describe("API client", () => {
  it("parses the backend's domain error shape including extra fields", () => {
    const err = toApiError(429, {
      error: { code: "rate_limited", message: "Too many", retry_after_seconds: 1200 },
    });
    expect(err).toMatchObject({ status: 429, code: "rate_limited", message: "Too many" });
    expect(err.extra).toEqual({ retry_after_seconds: 1200 });
  });

  it("turns FastAPI validation details into a readable message", () => {
    const err = toApiError(422, {
      detail: [{ loc: ["body", "reason"], msg: "String should have at least 20 characters" }],
    });
    expect(err.code).toBe("validation_error");
    expect(err.message).toBe("reason: String should have at least 20 characters");
  });

  it("sends the session token as a bearer header", async () => {
    setSession({ token: "abc", expiresAt: future() });
    const fake = mockApi({ "GET /state": () => status() });
    await call(api.GET("/api/v1/state"));
    expect(fake.calls[0]?.headers.get("authorization")).toBe("Bearer abc");
  });

  it("drops the session on 401", async () => {
    setSession({ token: "abc", expiresAt: future() });
    mockApi({ "GET /state": () => apiError(401, "token_expired", "Session expired") });
    await expect(call(api.GET("/api/v1/state"))).rejects.toMatchObject({ code: "token_expired" });
    expect(getSession()).toBeNull();
  });

  it("an expired session reads as logged out", () => {
    setSession({ token: "abc", expiresAt: new Date(Date.now() - 1000).toISOString() });
    expect(getSession()).toBeNull();
  });

  it("reports network failures as ApiError status 0", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const err = await call(api.GET("/api/v1/state")).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 0, code: "network" });
  });
});
