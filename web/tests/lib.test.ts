import { fmtCountdown, fmtDate, fmtMinutes, fmtTime, hhmm } from "../src/lib/format";
import { changeTiming, offsetAfterReset } from "../src/lib/policy";

describe("format", () => {
  it("formats minutes", () => {
    expect(fmtMinutes(45)).toBe("45 min");
    expect(fmtMinutes(420)).toBe("7 h");
    expect(fmtMinutes(425)).toBe("7 h 5 min");
  });

  it("shows instants in the account timezone, not the browser's", () => {
    expect(fmtTime("2026-12-14T02:30:00Z", "Asia/Kolkata")).toBe("08:00");
    expect(fmtTime("2026-12-14T02:30:00Z", "UTC")).toBe("02:30");
  });

  it("formats calendar dates without shifting them", () => {
    expect(fmtDate("2026-12-14")).toBe("14 Dec");
    expect(fmtDate("2026-12-14", { weekday: true })).toBe("Mon 14 Dec");
  });

  it("formats countdowns and wall times", () => {
    expect(fmtCountdown(299_001)).toBe("5:00");
    expect(fmtCountdown(61_000)).toBe("1:01");
    expect(fmtCountdown(-5)).toBe("0:00");
    expect(hhmm("05:00:00")).toBe("05:00");
  });
});

describe("anti-cheat preview (mirrors backend settings_policy)", () => {
  it("higher is stricter", () => {
    expect(changeTiming("HIGHER_IS_STRICTER", 420, 480, "05:00")).toBe("now");
    expect(changeTiming("HIGHER_IS_STRICTER", 420, 360, "05:00")).toBe("next_day");
  });

  it("lower is stricter", () => {
    expect(changeTiming("LOWER_IS_STRICTER", 30, 15, "05:00")).toBe("now");
    expect(changeTiming("LOWER_IS_STRICTER", 30, 60, "05:00")).toBe("next_day");
  });

  it("earlier auto-start is stricter, measured from the day reset", () => {
    expect(changeTiming("EARLIER_IS_STRICTER", "08:00", "07:00", "05:00")).toBe("now");
    expect(changeTiming("EARLIER_IS_STRICTER", "08:00", "09:00", "05:00")).toBe("next_day");
    // 04:00 is 23 h after a 05:00 reset → much later, so weaker.
    expect(changeTiming("EARLIER_IS_STRICTER", "08:00", "04:00", "05:00")).toBe("next_day");
    expect(offsetAfterReset("04:00", "05:00")).toBe(23 * 60);
  });

  it("clearing the payment app is stricter; setting or changing it is not", () => {
    expect(changeTiming("CLEARING_IS_STRICTER", "com.upi", null, "05:00")).toBe("now");
    expect(changeTiming("CLEARING_IS_STRICTER", null, "com.upi", "05:00")).toBe("next_day");
  });

  it("timezone and reset time always wait for the next day", () => {
    expect(changeTiming("NEXT_DAY_ONLY", "Asia/Kolkata", "UTC", "05:00")).toBe("next_day");
  });

  it("unchanged values are not changes", () => {
    expect(changeTiming("HIGHER_IS_STRICTER", 420, 420, "05:00")).toBe("unchanged");
  });
});
