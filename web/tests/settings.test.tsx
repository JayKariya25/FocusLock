import { screen, within } from "@testing-library/react";
import { mockApi } from "./fakeApi";
import { settingsOut } from "./fixtures";
import { renderApp } from "./render";

async function setField(user: ReturnType<typeof renderApp>["user"], label: string, value: string) {
  const input = await screen.findByLabelText(label);
  await user.clear(input);
  await user.type(input, value);
  return input;
}

describe("Settings", () => {
  it("previews weakening changes as 'from tomorrow' and stricter ones as 'applies now'", async () => {
    mockApi();
    const { user } = renderApp("/settings");
    await setField(user, "Daily target", "360");
    expect(screen.getByText("from tomorrow")).toBeInTheDocument();
    await setField(user, "Daily target", "480");
    expect(screen.getByText("applies now")).toBeInTheDocument();
    expect(screen.queryByText("from tomorrow")).not.toBeInTheDocument();
  });

  it("saves only the changed fields after confirmation and reports what was deferred", async () => {
    const api = mockApi({
      "PATCH /settings": () => ({
        ...settingsOut({}, [{ field: "daily_target_minutes", value: 360, effective_date: "2026-12-15" }]),
        applied_now: ["face_presence_ratio"],
        deferred: { daily_target_minutes: "2026-12-15" },
      }),
    });
    const { user } = renderApp("/settings");
    await setField(user, "Daily target", "360");
    await setField(user, "Face present in at least", "80");
    expect(screen.getByText(/2 changes · 1 now · 1 from tomorrow/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Review & save" }));
    const dialog = screen.getByRole("dialog", { name: "Save these changes?" });
    expect(within(dialog).getByText(/Daily target: 420 min →/)).toBeInTheDocument();
    await user.click(within(dialog).getByRole("button", { name: "Save" }));

    expect(api.called("PATCH /settings")[0]?.body).toEqual({
      daily_target_minutes: 360,
      face_presence_ratio: 0.8,
    });
    expect(await screen.findByText(/Applied now: Face present in at least\. Scheduled: Daily target from 15 Dec/)).toBeInTheDocument();
    expect(screen.getByText(/Scheduled: 360 min from 15 Dec/)).toBeInTheDocument();
  });

  it("blocks saving out-of-range values", async () => {
    mockApi();
    const { user } = renderApp("/settings");
    await setField(user, "Failsafe unlock after", "60");
    expect(screen.getByText("Must be between 120 and 180.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Review & save" })).toBeDisabled();
  });

  it("cancels a scheduled change by re-saving the current value", async () => {
    const api = mockApi({
      "GET /settings": () =>
        settingsOut({}, [{ field: "emergency_unlock_minutes", value: 60, effective_date: "2026-12-15" }]),
      "PATCH /settings": () => ({ ...settingsOut(), applied_now: [], deferred: {} }),
    });
    const { user } = renderApp("/settings");
    expect(await screen.findByText(/Scheduled: 60 min from 15 Dec/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "cancel" }));
    expect(api.called("PATCH /settings")[0]?.body).toEqual({ emergency_unlock_minutes: 30 });
  });
});
