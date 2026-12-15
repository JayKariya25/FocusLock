/**
 * Mirrors the backend's anti-cheat policy (app/services/settings_policy.py) so the form can
 * say *before* saving whether a change applies now or from the next study day. The backend
 * still decides; this is only a preview.
 */

export type PolicyName =
  | "HIGHER_IS_STRICTER"
  | "LOWER_IS_STRICTER"
  | "EARLIER_IS_STRICTER"
  | "CLEARING_IS_STRICTER"
  | "NEXT_DAY_ONLY";

export type Timing = "unchanged" | "now" | "next_day";
export type SettingValue = string | number | null;

function minutesOf(time: string): number {
  const [h = "0", m = "0"] = time.split(":");
  return Number(h) * 60 + Number(m);
}

/** Minutes after the day reset, so 01:00 counts as *later* than 23:00 when reset is 05:00. */
export function offsetAfterReset(time: string, reset: string): number {
  return (minutesOf(time) - minutesOf(reset) + 1440) % 1440;
}

export function changeTiming(
  policy: PolicyName | undefined,
  current: SettingValue,
  next: SettingValue,
  dayReset: string,
): Timing {
  if (current === next) return "unchanged";
  switch (policy) {
    case "HIGHER_IS_STRICTER":
      return Number(next) > Number(current) ? "now" : "next_day";
    case "LOWER_IS_STRICTER":
      return Number(next) < Number(current) ? "now" : "next_day";
    case "EARLIER_IS_STRICTER":
      return offsetAfterReset(String(next), dayReset) < offsetAfterReset(String(current), dayReset)
        ? "now"
        : "next_day";
    case "CLEARING_IS_STRICTER":
      return next === null ? "now" : "next_day";
    default:
      return "next_day";
  }
}
