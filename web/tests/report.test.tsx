import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockApi } from "./fakeApi";
import { report } from "./fixtures";
import { renderApp } from "./render";

describe("Report", () => {
  it("shows the month's numbers, logs and days", async () => {
    mockApi();
    renderApp("/report");
    expect(await screen.findByRole("heading", { name: "December 2026" })).toBeInTheDocument();
    expect(screen.getByText("14 h 30 min")).toBeInTheDocument(); // studied
    expect(screen.getByText(/6 h 30 min a day on average \(2 finished days\)/)).toBeInTheDocument();
    expect(screen.getByText("1 / 2")).toBeInTheDocument(); // target met
    expect(screen.getByText(/Best day Tue 1 Dec \(7 h\), worst Wed 2 Dec \(6 h\)/)).toBeInTheDocument();
    expect(screen.getByText("Bank called about a blocked debit card")).toBeInTheDocument();
    expect(screen.getByText("leetcode.com")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /hours studied per day/i })).toBeInTheDocument();
    expect(screen.queryByText(/Failsafe unlocked the phone/)).not.toBeInTheDocument();

    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows).toHaveLength(4); // header + 3 days, newest first
    expect(rows[1]).toHaveTextContent("Thu 3 Dec");
    expect(rows[1]).toHaveTextContent("ACTIVE");
    expect(rows[2]).toHaveTextContent("1 emergency");
  });

  it("moves between months, within the months that have data", async () => {
    const api = mockApi({
      "GET /reports/monthly": (req) =>
        req.query.get("month") === "2026-11"
          ? report({ month: "2026-11", days: [], top_activities: [] })
          : report(),
    });
    const { user } = renderApp("/report");
    await screen.findByRole("heading", { name: "December 2026" });
    expect(screen.getByRole("button", { name: "Next month" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Previous month" }));
    expect(await screen.findByRole("heading", { name: "November 2026" })).toBeInTheDocument();
    expect(screen.getByText("No study days in November 2026.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous month" })).toBeDisabled(); // first month
    expect(api.called("GET /reports/monthly").at(-1)?.query.get("month")).toBe("2026-11");

    await user.click(screen.getByRole("button", { name: "This month" }));
    expect(await screen.findByRole("heading", { name: "December 2026" })).toBeInTheDocument();
  });

  it("puts failsafe unlocks up front", async () => {
    mockApi({
      "GET /reports/monthly": () =>
        report({
          failsafe_unlocks: {
            count: 2,
            events: [
              { id: 1, started_at: "2026-12-02T09:00:00Z", ends_at: "2026-12-02T10:00:00Z", reason: null },
              { id: 2, started_at: "2026-12-03T09:00:00Z", ends_at: null, reason: null },
            ],
          },
        }),
    });
    renderApp("/report");
    expect(await screen.findByText(/Failsafe unlocked the phone 2 times this month/)).toBeInTheDocument();
    expect(screen.getByText(/still unlocked/)).toBeInTheDocument();
  });

  it("is where the old History link goes", async () => {
    mockApi();
    renderApp("/history");
    expect(await screen.findByRole("heading", { name: "Report" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Report" })).toHaveAttribute("aria-current", "page");
  });
});
