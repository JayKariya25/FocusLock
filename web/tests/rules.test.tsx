import { screen, within } from "@testing-library/react";
import { mockApi } from "./fakeApi";
import { renderApp } from "./render";

const RULES = [
  { id: 1, kind: "DOMAIN", action: "ALLOW", pattern: "leetcode.com", active_from: "2026-12-01",
    active_until: null, state: "ACTIVE" },
  { id: 2, kind: "DOMAIN", action: "ALLOW", pattern: "coursera.org", active_from: "2026-12-15",
    active_until: null, state: "PENDING_ADD" },
  { id: 3, kind: "DOMAIN", action: "BLOCK", pattern: "youtube.com", active_from: "2026-12-01",
    active_until: null, state: "ACTIVE" },
];

describe("Rules", () => {
  it("shows when each rule takes effect", async () => {
    mockApi({ "GET /rules": () => RULES });
    renderApp("/rules");
    const pending = (await screen.findByText("coursera.org")).closest("li")!;
    expect(within(pending).getByText("from 15 Dec")).toBeInTheDocument();
    expect(within(screen.getByText("youtube.com").closest("li")!).getByText("active")).toBeInTheDocument();
  });

  it("adds an allowed website and says it starts tomorrow", async () => {
    const api = mockApi({
      "GET /rules": () => [],
      "POST /rules": ({ body }) => ({
        id: 9, ...(body as object), active_from: "2026-12-15", active_until: null,
        state: "PENDING_ADD", pattern: "leetcode.com",
      }),
    });
    const { user } = renderApp("/rules");
    await user.type(await screen.findByLabelText("Domain"), "https://www.leetcode.com/problems");
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(api.called("POST /rules")[0]?.body).toEqual({
      kind: "DOMAIN", action: "ALLOW", pattern: "https://www.leetcode.com/problems",
    });
    expect(await screen.findByText(/leetcode.com will be allowed from Tue 15 Dec/)).toBeInTheDocument();
  });

  it("quick-adds a common study app by bundle ID", async () => {
    const api = mockApi({
      "POST /rules": ({ body }) => ({ id: 5, ...(body as object), active_from: "2026-12-15",
                                      active_until: null, state: "PENDING_ADD" }),
    });
    const { user } = renderApp("/rules");
    await user.click(await screen.findByRole("button", { name: "+ VS Code" }));
    expect(api.called("POST /rules")[0]?.body).toEqual({
      kind: "APP", action: "ALLOW", pattern: "com.microsoft.VSCode",
    });
  });

  it("warns that a removed block lasts until tomorrow", async () => {
    const api = mockApi({ "GET /rules": () => RULES, "DELETE /rules/:id": () => RULES[2] });
    const { user } = renderApp("/rules");
    await user.click(await screen.findByRole("button", { name: "Remove youtube.com" }));
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent("stays blocked for the rest of today");
    await user.click(within(dialog).getByRole("button", { name: "Remove" }));
    expect(api.called("DELETE /rules/3")).toHaveLength(1);
  });
});
