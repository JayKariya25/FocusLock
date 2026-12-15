import { screen } from "@testing-library/react";
import { apiError, mockApi } from "./fakeApi";
import { status } from "./fixtures";
import { renderApp } from "./render";

const REASON = "Family emergency, need to call home";

describe("Emergency unlock", () => {
  it("requires a reason of at least 20 characters", async () => {
    const api = mockApi();
    const { user } = renderApp("/emergency");
    const button = await screen.findByRole("button", { name: "Generate code" });
    await user.type(screen.getByRole("textbox"), "too short");
    expect(button).toBeDisabled();
    await user.type(screen.getByRole("textbox"), " — but now it is long enough");
    expect(button).toBeEnabled();
    expect(api.called("POST /emergency/otp")).toHaveLength(0);
  });

  it("shows the code once with a countdown", async () => {
    const api = mockApi({
      "POST /emergency/otp": () => ({
        code: "123456", max_attempts: 5,
        expires_at: new Date(Date.now() + 300_000).toISOString(),
      }),
    });
    const { user } = renderApp("/emergency");
    await user.type(await screen.findByRole("textbox"), REASON);
    await user.click(screen.getByRole("button", { name: "Generate code" }));
    expect(await screen.findByText("123 456")).toBeInTheDocument();
    expect(screen.getByText(/Expires in/)).toHaveTextContent(/[45]:\d\d/);
    expect(api.called("POST /emergency/otp")[0]?.body).toEqual({ reason: REASON });
    await user.click(screen.getByRole("button", { name: "Done" }));
    expect(screen.queryByText("123 456")).not.toBeInTheDocument(); // never shown again
  });

  it("explains the hourly rate limit", async () => {
    mockApi({
      "POST /emergency/otp": () =>
        apiError(429, "rate_limited", "Too many codes", { retry_after_seconds: 1150 }),
    });
    const { user } = renderApp("/emergency");
    await user.type(await screen.findByRole("textbox"), REASON);
    await user.click(screen.getByRole("button", { name: "Generate code" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again in 20 min");
  });

  it("needs no code while the phone is unlocked", async () => {
    mockApi({ "GET /state": () => status({ day: "MET", locked: false, reason: "TARGET_MET" }) });
    renderApp("/emergency");
    expect(await screen.findByText(/no code needed/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Generate code" })).not.toBeInTheDocument();
  });

  it("lists the log book with reasons", async () => {
    mockApi({
      "GET /unlock-events": () => [
        { id: 2, type: "FAILSAFE", reason: "No backend contact — failsafe unlock",
          started_at: "2026-12-13T10:00:00Z", ends_at: null, device_id: 3, study_day_id: 1 },
        { id: 1, type: "EMERGENCY", reason: REASON, started_at: "2026-12-12T10:00:00Z",
          ends_at: "2026-12-12T10:30:00Z", device_id: 3, study_day_id: 1 },
      ],
    });
    renderApp("/emergency");
    expect(await screen.findByText(REASON)).toBeInTheDocument();
    expect(screen.getByText("Failsafe")).toBeInTheDocument();
    expect(screen.getByText("30 min")).toBeInTheDocument();
    expect(screen.getByText("ongoing")).toBeInTheDocument();
  });
});
