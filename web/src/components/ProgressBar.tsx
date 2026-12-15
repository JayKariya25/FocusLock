import { fmtMinutes } from "../lib/format";

export function ProgressBar({ label, done, required, tone = "indigo", hint }: {
  label: string;
  done: number;
  required: number;
  tone?: "indigo" | "amber";
  hint?: string;
}) {
  const pct = required > 0 ? Math.min(100, Math.round((done / required) * 100)) : 100;
  const complete = done >= required;
  const fill = complete ? "bg-emerald-500" : tone === "amber" ? "bg-amber-500" : "bg-indigo-500";
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
        <span className="font-medium">
          {label}
          {complete && <span className="ml-2 text-emerald-600 dark:text-emerald-400">✓ done</span>}
        </span>
        <span className="tabular-nums text-slate-600 dark:text-slate-400">
          {fmtMinutes(Math.min(done, required))} / {fmtMinutes(required)}
        </span>
      </div>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={required}
        aria-valuenow={Math.min(done, required)}
        className="h-3 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800"
      >
        <div className={`h-full rounded-full transition-all ${fill}`} style={{ width: `${pct}%` }} />
      </div>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}
