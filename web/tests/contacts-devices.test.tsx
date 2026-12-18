import { screen } from "@testing-library/react";
import type { Schemas } from "../src/api/client";
import { normalizePhone } from "../src/pages/Contacts";
import { mockApi } from "./fakeApi";
import { renderApp } from "./render";

describe("Contacts", () => {
  it("normalises phone numbers to E.164", () => {
    expect(normalizePhone("+91 98123-45678")).toBe("+919812345678");
  });

  it("only accepts international numbers", async () => {
    const api = mockApi({
      "POST /contacts": ({ body }) => ({ id: 1, ...(body as object) }),
    });
    const { user } = renderApp("/contacts");
    await user.type(await screen.findByLabelText("Name"), "Mom");
    await user.type(screen.getByLabelText("Phone number"), "98123 45678");
    expect(screen.getByRole("button", { name: "Add" })).toBeDisabled();
    await user.clear(screen.getByLabelText("Phone number"));
    await user.type(screen.getByLabelText("Phone number"), "+91 98123 45678");
    await user.click(screen.getByRole("button", { name: "Add" }));
    expect(api.called("POST /contacts")[0]?.body).toEqual({ name: "Mom", phone_e164: "+919812345678" });
  });
});

describe("Calls while locked", () => {
  it("lists screened calls with contact names and no stranger numbers", async () => {
    const call = (id: number, extra: Partial<Schemas["CallEventOut"]>): Schemas["CallEventOut"] => ({
      id, occurred_at: "2026-12-17T04:30:00Z", direction: "INCOMING", outcome: "REJECTED",
      contact_id: null, contact_name: null, phone_number: null, device_id: 2, ...extra,
    });
    mockApi({
      "GET /call-events": () => [
        call(3, { outcome: "RANG_THROUGH", contact_id: 1, contact_name: "Mom", phone_number: "+919812345678" }),
        call(2, { direction: "OUTGOING" }),
        call(1, {}),
      ],
    });
    renderApp("/contacts");
    expect(await screen.findByText("Rang through")).toBeInTheDocument();
    expect(screen.getByText("Mom")).toBeInTheDocument();
    expect(screen.getByText("Call blocked")).toBeInTheDocument();
    expect(screen.getByText("Silenced")).toBeInTheDocument();
    expect(screen.getAllByText("Not a contact")).toHaveLength(2);
  });
});

describe("Devices", () => {
  it("creates a pairing code and notices when the device claims it", async () => {
    const devices: Schemas["DeviceOut"][] = [
      { id: 1, kind: "MAC_AGENT", name: "Old Mac", created_at: "2026-12-01T00:00:00Z",
        last_seen_at: null, revoked_at: "2026-12-02T00:00:00Z" },
    ];
    mockApi({
      "GET /devices": () => devices,
      "POST /pairing/codes": () => ({
        code: "AK3X-FY3C", device_kind: "MAC_AGENT",
        expires_at: new Date(Date.now() + 600_000).toISOString(),
      }),
    });
    const { user, queryClient } = renderApp("/devices");
    expect(await screen.findByText("revoked")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Pair a Mac" }));
    expect(await screen.findByText("AK3X-FY3C")).toBeInTheDocument();
    expect(screen.getByText(/Pair this Mac…/)).toBeInTheDocument();

    devices.push({ id: 2, kind: "MAC_AGENT", name: "Jay's MacBook",
                   created_at: new Date().toISOString(), last_seen_at: null, revoked_at: null });
    await queryClient.invalidateQueries({ queryKey: ["devices"] });
    expect(await screen.findByText(/Paired “Jay's MacBook” ✓/)).toBeInTheDocument();
  });
});
