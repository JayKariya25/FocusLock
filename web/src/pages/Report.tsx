import type { ReactNode } from "react";
import { useSearchParams } from "react-router";
import { errorMessage } from "../api/client";
import { type MonthlyReport, type ReportDay, useReport } from "../api/hooks";
import { DailyChart } from "../components/DailyChart";
import { Badge, Button, Card, ErrorText, Loading, Notice, PageHeader } from "../components/ui";
import { fmtDate, fmtDateTime, fmtMinutes, fmtMonth, shiftMonth } from "../lib/format";
import { DAY_STATUS_TONE } from "../lib/labels";

/** Spec 4.8. Replaces the old History page: the day table is now per month, at the bottom. */
export function ReportPage() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month");
  const report = useReport(month);
  const r = report.data;

  const go = (m: string) => setParams(m === r?.current_month ? {} : { month: m });
  return (
    <>
      <PageHeader title="Report">
        Your month at a glance. A day runs from one reset to the next, so studying at 2 AM on the
        1st still counts for the month before.
      </PageHeader>
      {report.isPending ? (
        <Loading />
      ) : report.isError ? (
        <ErrorText error={errorMessage(report.error)} />
      ) : r ? (
        <div className="space-y-6" aria-busy={report.isFetching}>
          <MonthPicker report={r} onGo={go} />
          <Report r={r} />
        </div>
      ) : null}
    </>
  );
}

function MonthPicker({ report: r, onGo }: { report: MonthlyReport; onGo: (m: string) => void }) {
  const prev = shiftMonth(r.month, -1);
  const next = shiftMonth(r.month, 1);
  return (
    <div className="flex items-center gap-2">
      <Button variant="secondary" aria-label="Previous month" disabled={prev < r.first_month} onClick={() => onGo(prev)}>
        ‹
      </Button>
      <h2 className="min-w-40 text-center text-lg font-semibold">{fmtMonth(r.month)}</h2>
      <Button variant="secondary" aria-label="Next month" disabled={next > r.current_month} onClick={() => onGo(next)}>
        ›
      </Button>
      {r.month !== r.current_month && (
        <Button variant="ghost" onClick={() => onGo(r.current_month)}>This month</Button>
      )}
    </div>
  );
}

function Report({ r }: { r: MonthlyReport }) {
  if (r.days.length === 0) {
    return <Card><p className="text-sm text-slate-500">No study days in {fmtMonth(r.month)}.</p></Card>;
  }
  const { study, target, debt } = r;
  const tz = r.timezone;
  return (
    <>
      {r.failsafe_unlocks.count > 0 && (
        <Notice tone="amber">
          <strong>⚠️ Failsafe unlocked the phone {times(r.failsafe_unlocks.count)} this month.</strong>{" "}
          That happens when the phone can't reach the server for hours, e.g. with Wi-Fi and data off.
        </Notice>
      )}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <Stat label="Studied" value={fmtMinutes(study.total_verified_minutes)}>
          {study.daily_average_minutes !== null
            ? `${fmtMinutes(study.daily_average_minutes)} a day on average (${study.finished_days} finished ${study.finished_days === 1 ? "day" : "days"})`
            : "No finished days yet"}
        </Stat>
        <Stat label="Target met" value={`${target.met_days} / ${target.met_days + target.missed_days}`}>
          {target.missed_days} missed
        </Stat>
        <Stat label="New debt" value={fmtMinutes(debt.new_debt_minutes)}>
          Carried over {times(debt.times_carried_over)}
        </Stat>
        <Stat label="Emergency unlocks" value={String(r.emergency_unlocks.count)}>
          {r.failsafe_unlocks.count} failsafe
        </Stat>
      </div>

      <Card title="Hours per day">
        <DailyChart days={r.days} />
        {study.best_day && study.worst_day && (
          <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
            Best day {fmtDate(study.best_day.study_date, { weekday: true })} (
            {fmtMinutes(study.best_day.verified_minutes)}), worst{" "}
            {fmtDate(study.worst_day.study_date, { weekday: true })} (
            {fmtMinutes(study.worst_day.verified_minutes)}). Today isn't counted until it ends.
          </p>
        )}
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Debt">
          <dl className="space-y-2 text-sm">
            <Row label={debt.owed_is_current ? "Owed now" : "Owed at the end of the month"}>
              {fmtMinutes(debt.owed_minutes)}
            </Row>
            <Row label="New debt (each missed minute once)">{fmtMinutes(debt.new_debt_minutes)}</Row>
            <Row label="Days that ended with debt">{debt.times_carried_over}</Row>
            <Row label="Paid back">{fmtMinutes(debt.paid_back_minutes)}</Row>
            <Row label="Over the cap (not enforced)">{fmtMinutes(debt.written_off_minutes)}</Row>
          </dl>
        </Card>
        <Card title="Calls while locked">
          <dl className="space-y-2 text-sm">
            <Row label="Blocked">{r.calls.blocked_total}</Row>
            <Row label="· incoming, silenced" muted>{r.calls.incoming_silenced}</Row>
            <Row label="· outgoing, not allowed" muted>{r.calls.outgoing_blocked}</Row>
            <Row label="Contacts' repeat calls that rang">{r.calls.contacts_rang_through}</Row>
            <Row label="You called a contact">{r.calls.contacts_called}</Row>
            <Row label="Emergency services">{r.calls.emergency_services}</Row>
          </dl>
        </Card>
      </div>

      <TopActivities r={r} />
      <UnlockLog r={r} tz={tz} />
      <DayTable days={r.days} />
    </>
  );
}

function Stat({ label, value, children }: { label: string; value: string; children: ReactNode }) {
  return (
    <section className="rounded-xl bg-white p-4 shadow-sm ring-1 ring-slate-200 dark:bg-slate-900 dark:ring-slate-800">
      <h3 className="text-xs text-slate-500">{label}</h3>
      <p className="mt-1 text-xl font-semibold sm:text-2xl">{value}</p>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">{children}</p>
    </section>
  );
}

function Row({ label, muted, children }: { label: string; muted?: boolean; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className={muted ? "pl-3 text-slate-500" : "text-slate-600 dark:text-slate-400"}>{label}</dt>
      <dd className="font-medium whitespace-nowrap tabular-nums">{children}</dd>
    </div>
  );
}

function TopActivities({ r }: { r: MonthlyReport }) {
  const most = r.top_activities[0]?.minutes ?? 1;
  return (
    <Card title="Top apps and websites">
      {r.top_activities.length === 0 ? (
        <p className="text-sm text-slate-500">No verified study minutes this month.</p>
      ) : (
        <ul className="space-y-2">
          {r.top_activities.map((a) => (
            <li key={`${a.kind}:${a.label}`} className="grid grid-cols-[minmax(0,7.5rem)_1fr] sm:grid-cols-[minmax(0,12rem)_1fr] items-center gap-3 text-sm">
              <span className="truncate" title={a.label}>
                {a.label}
                <span className="ml-1.5 text-xs text-slate-500">{a.kind === "DOMAIN" ? "site" : "app"}</span>
              </span>
              <span className="flex items-center gap-2">
                <span
                  className="h-3 rounded-r bg-[#2a78d6] dark:bg-[#3987e5]"
                  style={{ width: `${Math.max(1, (a.minutes / most) * 100) * 0.8}%` }}
                />
                <span className="text-xs whitespace-nowrap text-slate-600 tabular-nums dark:text-slate-400">
                  {fmtMinutes(a.minutes)}
                </span>
              </span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function UnlockLog({ r, tz }: { r: MonthlyReport; tz: string }) {
  return (
    <div className="grid gap-6 md:grid-cols-2">
      <Card title={`Emergency unlocks (${r.emergency_unlocks.count})`}>
        {r.emergency_unlocks.events.length === 0 ? (
          <p className="text-sm text-slate-500">None this month.</p>
        ) : (
          <ul className="divide-y divide-slate-100 text-sm dark:divide-slate-800">
            {r.emergency_unlocks.events.map((e) => (
              <li key={e.id} className="py-2">
                <p className="text-xs text-slate-500 tabular-nums">
                  {fmtDateTime(e.started_at, tz)}
                  {e.ends_at && ` – ${fmtDateTime(e.ends_at, tz)}`}
                </p>
                <p className="mt-0.5">{e.reason}</p>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title={`Failsafe unlocks (${r.failsafe_unlocks.count})`}>
        {r.failsafe_unlocks.events.length === 0 ? (
          <p className="text-sm text-slate-500">None this month.</p>
        ) : (
          <ul className="divide-y divide-slate-100 text-sm tabular-nums dark:divide-slate-800">
            {r.failsafe_unlocks.events.map((e) => (
              <li key={e.id} className="py-2">
                {fmtDateTime(e.started_at, tz)} – {e.ends_at ? fmtDateTime(e.ends_at, tz) : "still unlocked"}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

function DayTable({ days }: { days: ReportDay[] }) {
  return (
    <Card title="Days">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-slate-500 uppercase">
            <tr>
              {["Day", "Status", "Target", "Debt in", "Required", "Verified", "Debt out", "Over cap", "Unlocks"].map(
                (h) => <th key={h} className="py-2 pr-4 font-medium whitespace-nowrap">{h}</th>,
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums dark:divide-slate-800">
            {[...days].reverse().map((d) => (
              <tr key={d.study_date}>
                <td className="py-2 pr-4 whitespace-nowrap">{fmtDate(d.study_date, { weekday: true })}</td>
                <td className="py-2 pr-4"><Badge tone={DAY_STATUS_TONE[d.status]}>{d.status}</Badge></td>
                <td className="py-2 pr-4 whitespace-nowrap">{fmtMinutes(d.target_minutes)}</td>
                <td className="py-2 pr-4 whitespace-nowrap">{d.debt_required_minutes ? fmtMinutes(d.debt_required_minutes) : "—"}</td>
                <td className="py-2 pr-4 whitespace-nowrap">{fmtMinutes(d.required_minutes)}</td>
                <td className="py-2 pr-4 whitespace-nowrap">{fmtMinutes(d.verified_minutes)}</td>
                <td className="py-2 pr-4 whitespace-nowrap">{d.debt_out_minutes ? fmtMinutes(d.debt_out_minutes) : "—"}</td>
                <td className="py-2 pr-4 whitespace-nowrap">{d.written_off_minutes ? fmtMinutes(d.written_off_minutes) : "—"}</td>
                <td className="py-2 whitespace-nowrap">
                  {[
                    d.emergency_unlocks && `${d.emergency_unlocks} emergency`,
                    d.failsafe_unlocks && `${d.failsafe_unlocks} failsafe`,
                  ].filter(Boolean).join(", ") || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

const times = (n: number) => (n === 1 ? "once" : `${n} times`);
