import type { Schemas } from "../api/client";

export const LOCK_REASON: Record<Schemas["LockReason"], string> = {
  STUDY_REQUIRED: "Locked — study in progress",
  CARRIED_DEBT: "Locked — yesterday's debt is owed",
  NOT_STARTED: "Unlocked — day not started",
  TARGET_MET: "Unlocked — target met",
  EMERGENCY_UNLOCK: "Unlocked — emergency window",
};

export const DAY_STATUS_TONE = {
  PENDING: "gray", ACTIVE: "blue", MET: "green", MISSED: "red",
} as const satisfies Record<Schemas["DayStatus"], string>;

export const UNLOCK_TYPE = {
  TARGET_MET: { label: "Target met", tone: "green" },
  EMERGENCY: { label: "Emergency", tone: "red" },
  FAILSAFE: { label: "Failsafe", tone: "amber" },
} as const satisfies Record<Schemas["UnlockType"], { label: string; tone: string }>;

/** How a call that came in or went out while the phone was locked is shown. */
export function callLabel(c: Pick<Schemas["CallEventOut"], "direction" | "outcome">): {
  label: string;
  tone: "gray" | "green" | "red" | "amber" | "blue";
} {
  const incoming = c.direction === "INCOMING";
  switch (c.outcome) {
    case "REJECTED":
      return incoming ? { label: "Silenced", tone: "gray" } : { label: "Call blocked", tone: "red" };
    case "RANG_THROUGH":
      return incoming ? { label: "Rang through", tone: "green" } : { label: "Called", tone: "blue" };
    case "EMERGENCY_SERVICE":
      return { label: "Emergency services", tone: "amber" };
    case "ALLOWED_UNLOCKED":
      return { label: "Unlocked", tone: "gray" };
  }
}
