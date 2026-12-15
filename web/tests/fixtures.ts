import type { Schemas } from "../src/api/client";

export const SETTINGS: Schemas["SettingsValues"] = {
  timezone: "Asia/Kolkata",
  day_reset_time: "05:00:00",
  auto_start_time: "08:00:00",
  late_heartbeat_grace_minutes: 15,
  daily_target_minutes: 420,
  max_required_minutes: 600,
  emergency_unlock_minutes: 30,
  otp_ttl_seconds: 300,
  otp_max_attempts: 5,
  otp_max_per_hour: 3,
  failsafe_minutes: 180,
  face_sample_seconds: 8,
  face_presence_ratio: 0.7,
  face_grace_seconds: 120,
  repeat_call_window_seconds: 180,
  repeat_call_threshold: 2,
  payment_app_package: null,
};

export const POLICY: Record<string, string> = {
  timezone: "NEXT_DAY_ONLY",
  day_reset_time: "NEXT_DAY_ONLY",
  auto_start_time: "EARLIER_IS_STRICTER",
  late_heartbeat_grace_minutes: "LOWER_IS_STRICTER",
  daily_target_minutes: "HIGHER_IS_STRICTER",
  max_required_minutes: "HIGHER_IS_STRICTER",
  emergency_unlock_minutes: "LOWER_IS_STRICTER",
  otp_ttl_seconds: "LOWER_IS_STRICTER",
  otp_max_attempts: "LOWER_IS_STRICTER",
  otp_max_per_hour: "LOWER_IS_STRICTER",
  failsafe_minutes: "HIGHER_IS_STRICTER",
  face_sample_seconds: "LOWER_IS_STRICTER",
  face_presence_ratio: "HIGHER_IS_STRICTER",
  face_grace_seconds: "LOWER_IS_STRICTER",
  repeat_call_window_seconds: "LOWER_IS_STRICTER",
  repeat_call_threshold: "HIGHER_IS_STRICTER",
  payment_app_package: "CLEARING_IS_STRICTER",
};

export function settingsOut(
  values: Partial<Schemas["SettingsValues"]> = {},
  pending: Schemas["PendingChangeOut"][] = [],
): Schemas["SettingsOut"] {
  return { config_version: 1, values: { ...SETTINGS, ...values }, pending };
}

export function status({
  day = "ACTIVE" as Schemas["DayStatus"],
  locked = true,
  reason = "STUDY_REQUIRED" as Schemas["LockReason"],
  verified = 90,
  debt = 0,
  target = 420,
  unlockedUntil = null as string | null,
  metAt = null as string | null,
  startedAt = "2026-12-14T02:30:00Z" as string | null,
} = {}): Schemas["StatusOut"] {
  const required = target + debt;
  const debtDone = Math.min(verified, debt);
  return {
    server_time: "2026-12-14T06:00:00Z",
    config_version: 1,
    finalizing: false,
    day: {
      study_date: "2026-12-14",
      status: day,
      starts_at: "2026-12-13T23:30:00Z",
      ends_at: "2026-12-14T23:30:00Z",
      auto_start_at: "2026-12-14T02:30:00Z",
      started_at: day === "PENDING" ? null : startedAt,
      start_source: day === "PENDING" ? null : "MANUAL",
      met_at: metAt,
      closed_at: null,
    },
    progress: {
      verified_minutes: verified,
      required_minutes: required,
      remaining_minutes: Math.max(0, required - verified),
      carried_debt_minutes: debt,
      written_off_minutes: 0,
      debt: { required_minutes: debt, done_minutes: debtDone },
      target: { required_minutes: target, done_minutes: Math.min(target, verified - debtDone) },
    },
    lock: { locked, reason, unlocked_until: unlockedUntil },
  };
}
