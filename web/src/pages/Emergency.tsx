import { type FormEvent, useState } from "react";
import { ApiError, errorMessage, type Schemas } from "../api/client";
import { useRequestOtp, useSettings, useStatus, useTimezone, useUnlockEvents } from "../api/hooks";
import { Badge, Button, Card, ErrorText, Loading, Notice, PageHeader } from "../components/ui";
import { fmtCountdown, fmtDateTime, fmtMinutes } from "../lib/format";
import { UNLOCK_TYPE } from "../lib/labels";
import { useNow } from "../lib/useNow";

export const MIN_REASON = 20;

export function EmergencyPage() {
  const settings = useSettings().data?.values;
  return (
    <>
      <PageHeader title="Emergency unlock">
        Gives you a 6-digit code to type on the locked phone. It unlocks for{" "}
        {settings ? fmtMinutes(settings.emergency_unlock_minutes) : "a while"}, then relocks. The
        study time is still owed, and every unlock is logged with its reason.
      </PageHeader>
      <div className="space-y-6">
        <OtpCard />
        <LogBook />
      </div>
    </>
  );
}

function OtpCard() {
  const status = useStatus();
  const settings = useSettings().data?.values;
  const request = useRequestOtp();
  const [reason, setReason] = useState("");
  const [otp, setOtp] = useState<Schemas["OtpOut"] | null>(null);
  const trimmed = reason.trim();

  function submit(e: FormEvent) {
    e.preventDefault();
    request.mutate(trimmed, {
      onSuccess: (data) => {
        setOtp(data);
        setReason("");
      },
    });
  }

  if (otp) return <OtpDisplay otp={otp} onDone={() => setOtp(null)} />;

  const locked = status.data?.lock.locked;
  if (status.data && !locked) {
    return (
      <Card title="Request a code">
        <Notice tone="green">The phone is unlocked right now — no code needed.</Notice>
      </Card>
    );
  }

  return (
    <Card title="Request a code">
      <form onSubmit={submit} className="space-y-3">
        <label className="block space-y-1.5">
          <span className="text-sm font-medium">Why do you need the phone?</span>
          <textarea
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            rows={3}
            maxLength={1000}
            className="w-full rounded-lg border-0 bg-white px-3 py-2 text-sm ring-1 ring-slate-300 focus:ring-2 focus:ring-indigo-500 focus:outline-none dark:bg-slate-950 dark:ring-slate-700"
            placeholder="At least 20 characters — this goes into the log book."
          />
        </label>
        <div className="flex items-center justify-between gap-3">
          <span
            className={`text-xs tabular-nums ${trimmed.length < MIN_REASON ? "text-slate-500" : "text-emerald-600"}`}
          >
            {trimmed.length} / {MIN_REASON} characters minimum
          </span>
          <Button
            type="submit"
            variant="danger"
            disabled={trimmed.length < MIN_REASON || request.isPending}
          >
            {request.isPending ? "Generating…" : "Generate code"}
          </Button>
        </div>
        <ErrorText error={request.error && otpError(request.error)} />
        {settings && (
          <p className="text-xs text-slate-500">
            At most {settings.otp_max_per_hour} codes per hour. A new code cancels the previous one.
          </p>
        )}
      </form>
    </Card>
  );
}

function otpError(err: Error): string {
  if (err instanceof ApiError) {
    if (err.code === "rate_limited" && typeof err.extra.retry_after_seconds === "number") {
      return `Too many codes this hour. Try again in ${fmtMinutes(Math.ceil(err.extra.retry_after_seconds / 60))}.`;
    }
    if (err.code === "not_locked") return "The phone isn't locked — no code needed.";
  }
  return errorMessage(err);
}

function OtpDisplay({ otp, onDone }: { otp: Schemas["OtpOut"]; onDone: () => void }) {
  const now = useNow(1000);
  const left = Date.parse(otp.expires_at) - now;
  const expired = left <= 0;
  return (
    <Card title="Your code">
      {expired ? (
        <Notice tone="amber">This code has expired. Request a new one if you still need it.</Notice>
      ) : (
        <div className="text-center">
          <p
            className="font-mono text-5xl font-semibold tracking-[0.3em] tabular-nums"
            aria-label={`Code ${otp.code.split("").join(" ")}`}
          >
            {otp.code.slice(0, 3)} {otp.code.slice(3)}
          </p>
          <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
            Type it on the phone. Expires in{" "}
            <span className="font-medium tabular-nums">{fmtCountdown(left)}</span> ·{" "}
            {otp.max_attempts} attempts · single use
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Shown only once — the server stores just a hash of it.
          </p>
        </div>
      )}
      <div className="mt-4 flex justify-center">
        <Button variant="secondary" onClick={onDone}>Done</Button>
      </div>
    </Card>
  );
}

function LogBook() {
  const events = useUnlockEvents();
  const tz = useTimezone();
  return (
    <Card title="Log book">
      {events.isPending ? (
        <Loading />
      ) : events.isError ? (
        <ErrorText error={errorMessage(events.error)} />
      ) : events.data.length === 0 ? (
        <p className="text-sm text-slate-500">No unlocks yet.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-slate-500 uppercase">
              <tr>
                <th className="py-2 pr-4 font-medium">When</th>
                <th className="py-2 pr-4 font-medium">Type</th>
                <th className="py-2 pr-4 font-medium">Duration</th>
                <th className="py-2 font-medium">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {events.data.map((e) => (
                <tr key={e.id}>
                  <td className="py-2 pr-4 whitespace-nowrap tabular-nums">
                    {fmtDateTime(e.started_at, tz)}
                  </td>
                  <td className="py-2 pr-4">
                    <Badge tone={UNLOCK_TYPE[e.type].tone}>{UNLOCK_TYPE[e.type].label}</Badge>
                  </td>
                  <td className="py-2 pr-4 whitespace-nowrap tabular-nums">{duration(e)}</td>
                  <td className="py-2 text-slate-600 dark:text-slate-400">{e.reason ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

function duration(e: Schemas["UnlockEventOut"]): string {
  if (e.type === "TARGET_MET") return "rest of day";
  if (!e.ends_at) return "ongoing";
  return fmtMinutes(Math.round((Date.parse(e.ends_at) - Date.parse(e.started_at)) / 60_000));
}
