import { useSyncExternalStore } from "react";
import {
  Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import type { ReportDay } from "../api/hooks";
import { fmtDate, fmtMinutes } from "../lib/format";

/**
 * Hours studied per day (columns) against hours required (a step line).
 * Colors: categorical slots 1 (blue) and 2 (orange), validated for colour-blind separation and
 * 3:1 contrast on the card surface, stepped separately for dark mode.
 */
const COLORS = {
  light: { studied: "#2a78d6", required: "#eb6834", grid: "#e2e8f0", ink: "#64748b", cursor: "#f1f5f9" },
  dark: { studied: "#3987e5", required: "#d95926", grid: "#1e293b", ink: "#94a3b8", cursor: "#1e293b" },
};

const DARK = "(prefers-color-scheme: dark)";

function usePrefersDark(): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia?.(DARK);
      mq?.addEventListener("change", onChange);
      return () => mq?.removeEventListener("change", onChange);
    },
    () => window.matchMedia?.(DARK).matches ?? false,
  );
}

interface Row {
  date: string;
  dayOfMonth: string;
  studied: number;
  required: number;
  day: ReportDay;
}

export function DailyChart({ days }: { days: ReportDay[] }) {
  const c = usePrefersDark() ? COLORS.dark : COLORS.light;
  const rows: Row[] = days.map((d) => ({
    date: d.study_date,
    dayOfMonth: String(Number(d.study_date.slice(8))),
    studied: d.verified_minutes / 60,
    required: d.required_minutes / 60,
    day: d,
  }));
  // Even ticks every 2 h (every hour for short days), up to the tallest bar or step.
  const top = Math.max(1, ...rows.flatMap((r) => [r.studied, r.required]));
  const step = top > 4 ? 2 : 1;
  const ticks = Array.from({ length: Math.ceil(top / step) + 1 }, (_, i) => i * step);

  return (
    <figure>
      <div className="mb-3 flex gap-4 text-xs text-slate-600 dark:text-slate-400" aria-hidden>
        <span className="flex items-center gap-1.5">
          <span className="h-3 w-3 rounded-sm" style={{ background: c.studied }} /> Studied
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded" style={{ background: c.required }} /> Required
        </span>
      </div>
      <div
        className="h-64"
        role="img"
        aria-label="Hours studied per day against hours required. The same numbers are in the table below."
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: -12 }} barCategoryGap={2}>
            <CartesianGrid vertical={false} stroke={c.grid} strokeWidth={1} />
            <XAxis
              dataKey="dayOfMonth" tickLine={false} axisLine={{ stroke: c.grid }}
              tick={{ fill: c.ink, fontSize: 11 }} interval="preserveStartEnd" minTickGap={8}
            />
            <YAxis
              tickLine={false} axisLine={false} allowDecimals={false}
              domain={[0, ticks.at(-1) ?? 1]} ticks={ticks} tick={{ fill: c.ink, fontSize: 11 }}
              tickFormatter={(h: number) => `${h} h`}
            />
            <Tooltip content={<ChartTip />} cursor={{ fill: c.cursor }} isAnimationActive={false} />
            <Bar
              dataKey="studied" fill={c.studied} radius={[4, 4, 0, 0]} maxBarSize={24}
              isAnimationActive={false}
            />
            <Line
              type="step" dataKey="required" stroke={c.required} strokeWidth={2} dot={false}
              activeDot={false} strokeLinejoin="round" strokeLinecap="round" isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}

const STATUS: Record<ReportDay["status"], string> = {
  PENDING: "Not started", ACTIVE: "In progress", MET: "Target met", MISSED: "Missed",
};

function ChartTip({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  const row = active ? payload?.[0]?.payload : undefined;
  if (!row) return null;
  const d = row.day;
  return (
    <div className="rounded-lg bg-white px-3 py-2 text-xs shadow-md ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-700">
      <p className="font-medium text-slate-900 dark:text-slate-100">
        {fmtDate(d.study_date, { weekday: true })} · {d.finished ? STATUS[d.status] : `${STATUS[d.status]} (today)`}
      </p>
      <p className="mt-1 text-slate-600 tabular-nums dark:text-slate-300">
        Studied {fmtMinutes(d.verified_minutes)}{d.finished ? "" : " so far"} of {fmtMinutes(d.required_minutes)}
      </p>
    </div>
  );
}
