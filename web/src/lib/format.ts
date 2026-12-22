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

/** "2026-12" → "December 2026" */
export function fmtMonth(month: string): string {
  return new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" })
    .format(new Date(`${month}-01T00:00:00Z`));
}

/** "2026-12", +1 → "2027-01". YYYY-MM strings also compare correctly with < and >. */
export function shiftMonth(month: string, delta: number): string {
  const [y, m] = month.split("-").map(Number) as [number, number];
  const index = y * 12 + (m - 1) + delta;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
}

/** "2026-12-14", +1 → "2026-12-15" */
export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** The calendar date of an instant in `tz`, as "2026-12-14". */
export function localDate(iso: string, tz: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: tz }).format(new Date(iso));
}

/** "10:00", or "01:30 (after midnight)" when a study day's time falls on the next morning. */
export function fmtTimeInDay(iso: string, studyDate: string, tz: string): string {
  const time = fmtTime(iso, tz);
  return localDate(iso, tz) === studyDate ? time : `${time} (after midnight)`;
}

/** The next whole hour on the clock in `tz`, as "HH:00" (a sensible default start time). */
export function nextWholeHour(tz: string, now: Date = new Date()): string {
  const hour = Number(new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit", hourCycle: "h23", timeZone: tz,
  }).format(now));
  return `${String((hour + 1) % 24).padStart(2, "0")}:00`;
}
