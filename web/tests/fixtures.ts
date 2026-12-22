import type { Schemas } from "../src/api/client";

export const SETTINGS: Schemas["SettingsValues"] = {
  timezone: "Asia/Kolkata",
  day_reset_time: "05:00:00",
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
  scheduledStartAt = null as string | null,
  tomorrowStartAt = null as string | null,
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
      scheduled_start_at: scheduledStartAt,
      started_at: day === "PENDING" ? null : startedAt,
      start_source: day === "PENDING" ? null : scheduledStartAt ? "SCHEDULED" : "MANUAL",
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
    tomorrow_start_at: tomorrowStartAt,
  };
}

export function reportDay(
  study_date: string, verified: number,
  extra: Partial<Schemas["ReportDayOut"]> = {},
): Schemas["ReportDayOut"] {
  return {
    study_date, status: verified >= 420 ? "MET" : "MISSED", finished: true,
    target_minutes: 420, debt_required_minutes: 0, required_minutes: 420,
    verified_minutes: verified, debt_out_minutes: Math.max(0, 420 - verified),
    written_off_minutes: 0, emergency_unlocks: 0, failsafe_unlocks: 0, ...extra,
  };
}

export function report(extra: Partial<Schemas["MonthlyReportOut"]> = {}): Schemas["MonthlyReportOut"] {
  return {
    month: "2026-12", current_month: "2026-12", first_month: "2026-11", timezone: "Asia/Kolkata",
    study: {
      total_verified_minutes: 870, finished_days: 2, daily_average_minutes: 390,
      best_day: { study_date: "2026-12-01", verified_minutes: 420 },
      worst_day: { study_date: "2026-12-02", verified_minutes: 360 },
    },
    target: { met_days: 1, missed_days: 1 },
    debt: {
      times_carried_over: 1, new_debt_minutes: 60, paid_back_minutes: 60,
      written_off_minutes: 0, owed_minutes: 0, owed_is_current: true,
    },
    emergency_unlocks: {
      count: 1,
      events: [{ id: 7, started_at: "2026-12-02T05:30:00Z", ends_at: "2026-12-02T06:00:00Z",
                 reason: "Bank called about a blocked debit card" }],
    },
    failsafe_unlocks: { count: 0, events: [] },
    calls: {
      blocked_total: 4, incoming_silenced: 3, outgoing_blocked: 1, contacts_rang_through: 1,
      contacts_called: 0, emergency_services: 0,
    },
    top_activities: [
      { label: "Code", kind: "APP", minutes: 600 },
      { label: "leetcode.com", kind: "DOMAIN", minutes: 270 },
    ],
    days: [
      reportDay("2026-12-01", 420),
      reportDay("2026-12-02", 360, { emergency_unlocks: 1 }),
      reportDay("2026-12-03", 90, {
        status: "ACTIVE", finished: false, debt_required_minutes: 60, required_minutes: 480,
        debt_out_minutes: null,
      }),
    ],
    ...extra,
  };
}
