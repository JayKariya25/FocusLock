import { errorMessage } from "../api/client";
import { useDays } from "../api/hooks";
import { Badge, Card, ErrorText, Loading, PageHeader } from "../components/ui";
import { fmtDate, fmtMinutes } from "../lib/format";
import { DAY_STATUS_TONE } from "../lib/labels";

export function HistoryPage() {
  const days = useDays(60);
  return (
    <>
      <PageHeader title="History">
        The last 60 study days. Monthly charts and stats come with the report.
      </PageHeader>
      <Card>
        {days.isPending ? (
          <Loading />
        ) : days.isError ? (
          <ErrorText error={errorMessage(days.error)} />
        ) : days.data.length === 0 ? (
          <p className="text-sm text-slate-500">No days yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs text-slate-500 uppercase">
                <tr>
                  {["Day", "Status", "Target", "Debt in", "Required", "Verified", "Debt out", "Written off"].map(
                    (h) => <th key={h} className="py-2 pr-4 font-medium whitespace-nowrap">{h}</th>,
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 tabular-nums dark:divide-slate-800">
                {days.data.map((d) => (
                  <tr key={d.study_date}>
                    <td className="py-2 pr-4 whitespace-nowrap">{fmtDate(d.study_date, { weekday: true })}</td>
                    <td className="py-2 pr-4"><Badge tone={DAY_STATUS_TONE[d.status]}>{d.status}</Badge></td>
                    <td className="py-2 pr-4 whitespace-nowrap">{fmtMinutes(d.target_minutes)}</td>
                    <td className="py-2 pr-4 whitespace-nowrap">{d.debt_required_minutes ? fmtMinutes(d.debt_required_minutes) : "—"}</td>
                    <td className="py-2 pr-4 whitespace-nowrap">{fmtMinutes(d.required_minutes)}</td>
                    <td className="py-2 pr-4 whitespace-nowrap">{fmtMinutes(d.verified_minutes)}</td>
                    <td className="py-2 pr-4 whitespace-nowrap">{d.debt_out_minutes ? fmtMinutes(d.debt_out_minutes) : "—"}</td>
                    <td className="py-2 whitespace-nowrap">{d.written_off_minutes ? fmtMinutes(d.written_off_minutes) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
