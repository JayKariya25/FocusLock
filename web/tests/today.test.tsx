import { screen, within } from "@testing-library/react";
import { apiError, mockApi } from "./fakeApi";
import { status } from "./fixtures";
import { renderApp } from "./render";

describe("Today", () => {
  it("shows yesterday's debt and today's target as two separate bars", async () => {
    mockApi({ "GET /state": () => status({ verified: 90, debt: 60 }) });
    renderApp("/");
    const debt = await screen.findByRole("progressbar", { name: "Yesterday's debt" });
    const target = screen.getByRole("progressbar", { name: "Today's target" });
    expect(debt).toHaveAttribute("aria-valuenow", "60");
    expect(debt).toHaveAttribute("aria-valuemax", "60");
    expect(target).toHaveAttribute("aria-valuenow", "30");
    expect(target).toHaveAttribute("aria-valuemax", "420");
    expect(screen.queryByRole("button", { name: "Start Day" })).not.toBeInTheDocument();
  });

  it("has no debt bar without debt", async () => {
    mockApi();
    renderApp("/");
    await screen.findByRole("progressbar", { name: "Today's target" });
    expect(screen.queryByRole("progressbar", { name: "Yesterday's debt" })).not.toBeInTheDocument();
  });

  it("Start Day asks for confirmation; No does nothing, Yes starts the day", async () => {
    let current = status({ day: "PENDING", locked: true, reason: "CARRIED_DEBT", debt: 60, verified: 0 });
    const api = mockApi({
      "GET /state": () => current,
      "POST /days/current/start": () => {
        current = status({ debt: 60, verified: 0 });
        return current;
      },
    });
    const { user } = renderApp("/");
    expect(await screen.findByText(/You owe 1 h from yesterday/)).toBeInTheDocument();
    expect(screen.getByText(/Starts automatically at 08:00/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Start Day" }));
    let dialog = screen.getByRole("dialog", { name: "Are you sure you want to start the day?" });
    await user.click(within(dialog).getByRole("button", { name: "No" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(api.called("POST /days/current/start")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Start Day" }));
    dialog = screen.getByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Yes" }));
    expect(await screen.findByText("Locked — study in progress")).toBeInTheDocument();
    expect(api.called("POST /days/current/start")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: "Start Day" })).not.toBeInTheDocument();
  });

  it("explains when yesterday is still finalising", async () => {
    mockApi({
      "GET /state": () => status({ day: "PENDING", locked: false, reason: "NOT_STARTED", verified: 0 }),
      "POST /days/current/start": () =>
        apiError(409, "day_finalizing", "Busy", { retry_at: "2026-12-13T23:45:00Z" }),
    });
    const { user } = renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Start Day" }));
    await user.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Yes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("try again after 05:15");
  });

  it("celebrates a met target", async () => {
    mockApi({
      "GET /state": () =>
        status({ day: "MET", locked: false, reason: "TARGET_MET", verified: 420,
                 metAt: "2026-12-14T12:00:00Z" }),
    });
    renderApp("/");
    expect(await screen.findByText(/Target met at 17:30/)).toBeInTheDocument();
    expect(screen.getAllByText(/Unlocked — target met|Phone unlocked/).length).toBeGreaterThan(0);
  });

  it("adds and completes tasks", async () => {
    const tasks: { id: number; title: string; done: boolean; position: number }[] = [];
    const api = mockApi({
      "GET /days/current/tasks": () => tasks,
      "POST /days/current/tasks": ({ body }) => {
        const t = { id: 1, done: false, ...(body as { title: string; position: number }) };
        tasks.push(t);
        return t;
      },
      "PATCH /tasks/:id": ({ params, body }) => {
        const t = tasks.find((x) => x.id === Number(params.id))!;
        Object.assign(t, body);
        return t;
      },
    });
    const { user } = renderApp("/");
    await user.type(await screen.findByLabelText("New task"), "Graphs chapter");
    await user.click(screen.getByRole("button", { name: "Add" }));
    const box = await screen.findByRole("checkbox", { name: "Done: Graphs chapter" });
    await user.click(box);
    expect(api.called("PATCH /tasks/1")[0]?.body).toEqual({ done: true });
  });
});
