import { screen } from "@testing-library/react";
import { getSession } from "../src/auth/session";
import { apiError, mockApi } from "./fakeApi";
import { renderApp } from "./render";

describe("login", () => {
  it("redirects to the login page when logged out", async () => {
    mockApi();
    renderApp("/settings", { loggedIn: false });
    expect(await screen.findByRole("button", { name: "Log in" })).toBeInTheDocument();
  });

  it("shows the backend's error for wrong credentials", async () => {
    mockApi({
      "POST /auth/login": () => apiError(401, "invalid_credentials", "Wrong username or password"),
    });
    const { user } = renderApp("/", { loggedIn: false });
    await user.type(await screen.findByLabelText("Username"), "jay");
    await user.type(screen.getByLabelText("Password"), "nope");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Wrong username or password");
    expect(getSession()).toBeNull();
  });

  it("stores the token in sessionStorage and opens the dashboard", async () => {
    const api = mockApi({
      "POST /auth/login": () => ({
        access_token: "jwt", token_type: "bearer",
        expires_at: new Date(Date.now() + 3_600_000).toISOString(),
      }),
    });
    const { user } = renderApp("/", { loggedIn: false });
    await user.type(await screen.findByLabelText("Username"), "jay");
    await user.type(screen.getByLabelText("Password"), "correct horse battery staple");
    await user.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("heading", { name: "Today" })).toBeInTheDocument();
    expect(api.called("POST /auth/login")[0]?.body).toEqual({
      username: "jay", password: "correct horse battery staple",
    });
    expect(sessionStorage.getItem("focuslock.session")).toContain("jwt");
    expect(localStorage.length).toBe(0);
  });
});
