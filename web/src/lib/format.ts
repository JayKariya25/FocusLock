/** Formatting helpers. All instants are shown in the account's timezone, not the browser's. */

export function fmtMinutes(total: number): string {
  if (total < 60) return `${total} min`;
  const h = Math.floor(total / 60);
  const m = total % 60;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export function fmtTime(iso: string, tz: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: tz,
  }).format(new Date(iso));
}

export function fmtDateTime(iso: string, tz: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
    timeZone: tz,
  }).format(new Date(iso));
}

/** A calendar date like "2026-12-14" (no timezone involved). */
export function fmtDate(isoDate: string, opts: { weekday?: boolean } = {}): string {
  return new Intl.DateTimeFormat("en-GB", {
    weekday: opts.weekday ? "short" : undefined, day: "numeric", month: "short", timeZone: "UTC",
  }).format(new Date(`${isoDate}T00:00:00Z`));
}

export function fmtCountdown(ms: number): string {
  const s = Math.max(0, Math.ceil(ms / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

/** "05:00:00" or "05:00" → "05:00" */
export function hhmm(value: string): string {
  return value.slice(0, 5);
}
