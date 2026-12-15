import { useMemo, useState } from "react";
import { errorMessage } from "../api/client";
import {
  type SettingsOut,
  type SettingsPatch,
  type SettingsValues,
  usePatchSettings,
  usePolicy,
  useSettings,
} from "../api/hooks";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Badge, Button, Card, ErrorText, Input, Loading, Notice, PageHeader } from "../components/ui";
import { fmtDate, hhmm } from "../lib/format";
import { changeTiming, type PolicyName, type SettingValue, type Timing } from "../lib/policy";

type FieldName = keyof SettingsValues;
type FieldKind = "int" | "time" | "timezone" | "percent" | "package";

export interface FieldDef {
  name: FieldName;
  label: string;
  kind: FieldKind;
  unit?: string;
  min?: number;
  max?: number;
  help?: string;
}

// Bounds mirror the backend's SettingsPatch validation.
export const GROUPS: { title: string; fields: FieldDef[] }[] = [
  {
    title: "Study day",
    fields: [
      { name: "timezone", label: "Timezone", kind: "timezone" },
      { name: "day_reset_time", label: "Day resets at", kind: "time",
        help: "A new study day begins at this time." },
      { name: "auto_start_time", label: "Auto-start at", kind: "time",
        help: "The day starts by itself at this time if you haven't pressed Start Day." },
      { name: "late_heartbeat_grace_minutes", label: "Late-minute grace", kind: "int",
        unit: "min", min: 0, max: 60,
        help: "Minutes the Mac queued offline are still accepted this long after the reset." },
    ],
  },
  {
    title: "Daily requirement",
    fields: [
      { name: "daily_target_minutes", label: "Daily target", kind: "int", unit: "min",
        min: 30, max: 1440 },
      { name: "max_required_minutes", label: "Cap (target + debt)", kind: "int", unit: "min",
        min: 60, max: 1440, help: "Debt above this is written off so you can't be locked out forever." },
    ],
  },
  {
    title: "Emergency unlock",
    fields: [
      { name: "emergency_unlock_minutes", label: "Unlock window", kind: "int", unit: "min",
        min: 5, max: 120 },
      { name: "otp_ttl_seconds", label: "Code valid for", kind: "int", unit: "s", min: 60, max: 900 },
      { name: "otp_max_attempts", label: "Attempts per code", kind: "int", min: 1, max: 10 },
      { name: "otp_max_per_hour", label: "Codes per hour", kind: "int", min: 1, max: 10 },
    ],
  },
  {
    title: "Phone",
    fields: [
      { name: "failsafe_minutes", label: "Failsafe unlock after", kind: "int", unit: "min",
        min: 120, max: 180, help: "With no server contact for this long, the phone unlocks (logged)." },
      { name: "payment_app_package", label: "Payment app package", kind: "package",
        help: "The one app allowed while locked, e.g. a UPI app. Leave empty for none." },
    ],
  },
  {
    title: "Face detection (Mac)",
    fields: [
      { name: "face_sample_seconds", label: "Sample every", kind: "int", unit: "s", min: 5, max: 10 },
      { name: "face_presence_ratio", label: "Face present in at least", kind: "percent",
        unit: "%", min: 1, max: 100 },
      { name: "face_grace_seconds", label: "Away grace", kind: "int", unit: "s", min: 0, max: 300,
        help: "Shorter absences don't break a study session." },
    ],
  },
  {
    title: "Calls",
    fields: [
      { name: "repeat_call_window_seconds", label: "Repeat-call window", kind: "int", unit: "s",
        min: 60, max: 900 },
      { name: "repeat_call_threshold", label: "Rings through on call #", kind: "int", min: 2, max: 3 },
    ],
  },
];

const ALL_FIELDS = GROUPS.flatMap((g) => g.fields);
const label = (field: string) => ALL_FIELDS.find((d) => d.name === field)?.label ?? field;
const PACKAGE_RE = /^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$/;

/** Canonical value of a field as stored on the server (times as HH:MM). */
function current(def: FieldDef, values: SettingsValues): SettingValue {
  const v = values[def.name];
  return def.kind === "time" ? hhmm(String(v)) : (v as SettingValue);
}

function toDraft(def: FieldDef, value: SettingValue): string {
  if (value === null) return "";
  if (def.kind === "percent") return String(Math.round(Number(value) * 100));
  return String(value);
}

/** Parse a draft string; `undefined` means invalid. */
export function parseDraft(def: FieldDef, raw: string): SettingValue | undefined {
  const s = raw.trim();
  switch (def.kind) {
    case "time":
      return /^([01]\d|2[0-3]):[0-5]\d$/.test(s) ? s : undefined;
    case "timezone":
      return s || undefined;
    case "package":
      return s === "" ? null : PACKAGE_RE.test(s) ? s : undefined;
    default: {
      if (!/^\d+$/.test(s)) return undefined;
      const n = Number(s);
      if ((def.min !== undefined && n < def.min) || (def.max !== undefined && n > def.max)) {
        return undefined;
      }
      return def.kind === "percent" ? n / 100 : n;
    }
  }
}

export function display(def: FieldDef, value: unknown): string {
  if (value === null || value === undefined || value === "") return "none";
  if (def.kind === "percent") return `${Math.round(Number(value) * 100)} %`;
  if (def.kind === "time") return hhmm(String(value));
  return def.unit ? `${value} ${def.unit}` : String(value);
}

interface Change {
  def: FieldDef;
  from: SettingValue;
  to: SettingValue;
  timing: Timing;
}

export function SettingsPage() {
  const settings = useSettings();
  // Lives above the form: saving remounts the form with fresh server state.
  const [summary, setSummary] = useState<string | null>(null);
  const policy = usePolicy();
  if (settings.isPending || policy.isPending) return <Loading />;
  if (settings.isError) return <ErrorText error={errorMessage(settings.error)} />;
  if (policy.isError) return <ErrorText error={errorMessage(policy.error)} />;
  // Remount the form (fresh draft) whenever the server state changes.
  const key = JSON.stringify([settings.data.values, settings.data.pending]);
  return (
    <SettingsForm
      key={key}
      settings={settings.data}
      policy={policy.data as Record<string, PolicyName>}
      summary={summary}
      onSaved={setSummary}
    />
  );
}

function SettingsForm({ settings, policy, summary, onSaved }: {
  settings: SettingsOut;
  policy: Record<string, PolicyName>;
  summary: string | null;
  onSaved: (summary: string) => void;
}) {
  const values = settings.values;
  const dayReset = hhmm(values.day_reset_time);
  const patch = usePatchSettings();
  const [draft, setDraft] = useState<Record<string, string>>(() =>
    Object.fromEntries(ALL_FIELDS.map((d) => [d.name, toDraft(d, current(d, values))])),
  );
  const [confirming, setConfirming] = useState(false);

  const { changes, invalid } = useMemo(() => {
    const changes: Change[] = [];
    const invalid = new Set<FieldName>();
    for (const def of ALL_FIELDS) {
      const parsed = parseDraft(def, draft[def.name] ?? "");
      if (parsed === undefined) {
        invalid.add(def.name);
        continue;
      }
      const from = current(def, values);
      const timing = changeTiming(policy[def.name], from, parsed, dayReset);
      if (timing !== "unchanged") changes.push({ def, from, to: parsed, timing });
    }
    return { changes, invalid };
  }, [draft, values, policy, dayReset]);

  const byField = new Map(changes.map((c) => [c.def.name, c]));
  const pending = new Map(settings.pending.map((p) => [p.field, p]));
  const nowCount = changes.filter((c) => c.timing === "now").length;

  function save(body: SettingsPatch) {
    patch.mutate(body, {
      onSuccess: (res) => {
        const parts = [];
        if (res.applied_now.length) {
          parts.push(`Applied now: ${res.applied_now.map(label).join(", ")}.`);
        }
        const deferred = Object.entries(res.deferred);
        if (deferred.length) {
          parts.push(
            `Scheduled: ${deferred.map(([f, d]) => `${label(f)} from ${fmtDate(d)}`).join(", ")}.`,
          );
        }
        onSaved(parts.join(" ") || "Nothing changed.");
      },
      onSettled: () => setConfirming(false),
    });
  }

  const body = Object.fromEntries(changes.map((c) => [c.def.name, c.to])) as SettingsPatch;

  return (
    <>
      <PageHeader title="Settings">
        Edited only here; the Mac and phone pick up changes automatically.
      </PageHeader>
      <div className="space-y-6 pb-24">
        <Notice tone="indigo">
          <strong>Anti-cheat:</strong> changes that make the lock <em>stricter</em> apply now.
          Changes that <em>weaken</em> it (a lower target, a longer unlock window…) start with the
          next study day. Timezone and reset time always change from the next day.
        </Notice>
        {summary && <Notice tone="green">{summary}</Notice>}
        <ErrorText error={patch.error && errorMessage(patch.error)} />
        {GROUPS.map((group) => (
          <Card key={group.title} title={group.title}>
            <div className="grid gap-5 sm:grid-cols-2">
              {group.fields.map((def) => (
                <SettingField
                  key={def.name}
                  def={def}
                  value={draft[def.name] ?? ""}
                  onChange={(v) => setDraft((d) => ({ ...d, [def.name]: v }))}
                  invalid={invalid.has(def.name)}
                  change={byField.get(def.name)}
                  pending={pending.get(def.name)}
                  onCancelPending={() =>
                    save({ [def.name]: current(def, values) } as SettingsPatch)
                  }
                  busy={patch.isPending}
                />
              ))}
            </div>
          </Card>
        ))}
      </div>

      {(changes.length > 0 || invalid.size > 0) && (
        <div className="fixed inset-x-0 bottom-0 border-t border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-slate-900/95">
          <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
            <span className="text-sm">
              {invalid.size > 0 ? (
                <span className="text-rose-600">Fix the highlighted field to save.</span>
              ) : (
                <>
                  {changes.length} change{changes.length > 1 ? "s" : ""} · {nowCount} now ·{" "}
                  {changes.length - nowCount} from tomorrow
                </>
              )}
            </span>
            <div className="flex gap-2">
              <Button
                variant="ghost"
                onClick={() =>
                  setDraft(Object.fromEntries(ALL_FIELDS.map((d) => [d.name, toDraft(d, current(d, values))])))
                }
              >
                Discard
              </Button>
              <Button onClick={() => setConfirming(true)} disabled={invalid.size > 0}>
                Review & save
              </Button>
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={confirming}
        title="Save these changes?"
        confirmLabel="Save"
        cancelLabel="Cancel"
        busy={patch.isPending}
        onCancel={() => setConfirming(false)}
        onConfirm={() => save(body)}
      >
        <ul className="space-y-1.5">
          {changes.map((c) => (
            <li key={c.def.name} className="flex justify-between gap-3">
              <span>
                {c.def.label}: {display(c.def, c.from)} → <strong>{display(c.def, c.to)}</strong>
              </span>
              <TimingBadge timing={c.timing} />
            </li>
          ))}
        </ul>
      </ConfirmDialog>
    </>
  );
}

function TimingBadge({ timing }: { timing: Timing }) {
  return timing === "now" ? (
    <Badge tone="green">applies now</Badge>
  ) : (
    <Badge tone="amber">from tomorrow</Badge>
  );
}

function SettingField({ def, value, onChange, invalid, change, pending, onCancelPending, busy }: {
  def: FieldDef;
  value: string;
  onChange: (v: string) => void;
  invalid: boolean;
  change?: Change;
  pending?: SettingsOut["pending"][number];
  onCancelPending: () => void;
  busy: boolean;
}) {
  const id = `setting-${def.name}`;
  const timezones = useMemo(
    () => (def.kind === "timezone" ? Intl.supportedValuesOf("timeZone") : []),
    [def.kind],
  );
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium">{def.label}</label>
        {change && <TimingBadge timing={change.timing} />}
      </div>
      <div className="flex items-center gap-2">
        {def.kind === "timezone" ? (
          <select
            id={id}
            value={value}
            onChange={(e) => onChange(e.target.value)}
            className="w-full rounded-lg border-0 bg-white px-3 py-2 text-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 dark:bg-slate-950 dark:ring-slate-700"
          >
            {[value, ...timezones.filter((t) => t !== value)].map((tz) => (
              <option key={tz} value={tz}>{tz}</option>
            ))}
          </select>
        ) : (
          <Input
            id={id}
            type={def.kind === "time" ? "time" : def.kind === "package" ? "text" : "number"}
            inputMode={def.kind === "int" || def.kind === "percent" ? "numeric" : undefined}
            min={def.min}
            max={def.max}
            value={value}
            placeholder={def.kind === "package" ? "e.g. net.one97.paytm" : undefined}
            aria-invalid={invalid}
            onChange={(e) => onChange(e.target.value)}
            className={invalid ? "ring-rose-500" : undefined}
          />
        )}
        {def.unit && <span className="text-sm text-slate-500">{def.unit}</span>}
      </div>
      {invalid && (
        <p className="text-xs text-rose-600">
          {def.min !== undefined ? `Must be between ${def.min} and ${def.max}.` : "Invalid value."}
        </p>
      )}
      {def.help && <p className="text-xs text-slate-500">{def.help}</p>}
      {pending && (
        <p className="flex items-center gap-2 text-xs text-amber-700 dark:text-amber-400">
          Scheduled: {display(def, pending.value)} from {fmtDate(pending.effective_date)}
          <button
            type="button"
            className="underline disabled:opacity-50"
            onClick={onCancelPending}
            disabled={busy}
          >
            cancel
          </button>
        </p>
      )}
    </div>
  );
}
