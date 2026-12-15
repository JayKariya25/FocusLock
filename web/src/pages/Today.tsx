import { type FormEvent, useState } from "react";
import { ApiError, errorMessage } from "../api/client";
import {
  type Status,
  useAddTask,
  useDeleteTask,
  useStartDay,
  useStatus,
  useTasks,
  useTimezone,
  useUpdateTask,
} from "../api/hooks";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { ProgressBar } from "../components/ProgressBar";
import { Badge, Button, Card, ErrorText, Input, Loading, Notice, PageHeader } from "../components/ui";
import { fmtDate, fmtMinutes, fmtTime } from "../lib/format";
import { DAY_STATUS_TONE, LOCK_REASON } from "../lib/labels";

export function TodayPage() {
  const status = useStatus();
  const tz = useTimezone();

  if (status.isPending) return <Loading />;
  if (status.isError) return <ErrorText error={errorMessage(status.error)} />;
  const s = status.data;

  return (
    <>
      <PageHeader title="Today">
        Study day {fmtDate(s.day.study_date, { weekday: true })} · resets{" "}
        {fmtTime(s.day.ends_at, tz)}
      </PageHeader>
      <div className="space-y-6">
        {s.finalizing && (
          <Notice tone="blue">
            Yesterday is still accepting late minutes from the Mac; it closes in a few minutes.
          </Notice>
        )}
        <StatusCard status={s} tz={tz} />
        <ProgressCard status={s} tz={tz} />
        <TasksCard />
      </div>
    </>
  );
}

function StatusCard({ status: s, tz }: { status: Status; tz: string }) {
  const debt = s.progress.debt.required_minutes;
  return (
    <Card
      title="Phone"
      actions={<Badge tone={DAY_STATUS_TONE[s.day.status]}>{s.day.status}</Badge>}
    >
      <p className="text-lg font-medium">{LOCK_REASON[s.lock.reason]}</p>
      {s.lock.reason === "EMERGENCY_UNLOCK" && s.lock.unlocked_until && (
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Relocks at {fmtTime(s.lock.unlocked_until, tz)}. The time is still owed.
        </p>
      )}
      {s.day.started_at && (
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
          Started at {fmtTime(s.day.started_at, tz)}
          {s.day.start_source === "AUTO" ? " (auto-start)" : ""}
        </p>
      )}
      {s.day.status === "PENDING" && (
        <div className="mt-4 space-y-3">
          {debt > 0 ? (
            <Notice tone="amber">
              You owe {fmtMinutes(debt)} from yesterday, so the phone stays locked. Minutes only
              count once the day is started.
            </Notice>
          ) : (
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Minutes count from the moment you start the day.
            </p>
          )}
          <StartDayButton autoStartAt={s.day.auto_start_at} tz={tz} />
        </div>
      )}
    </Card>
  );
}

function StartDayButton({ autoStartAt, tz }: { autoStartAt: string; tz: string }) {
  const [confirming, setConfirming] = useState(false);
  const start = useStartDay();

  let error: string | null = null;
  if (start.error) {
    const e = start.error;
    error =
      e instanceof ApiError && e.code === "day_finalizing" && typeof e.extra.retry_at === "string"
        ? `Yesterday is still being finalised — try again after ${fmtTime(e.extra.retry_at, tz)}.`
        : errorMessage(e);
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={() => setConfirming(true)} disabled={start.isPending}>
          Start Day
        </Button>
        <span className="text-sm text-slate-500">
          Starts automatically at {fmtTime(autoStartAt, tz)}
        </span>
      </div>
      <ErrorText error={error} />
      <ConfirmDialog
        open={confirming}
        title="Are you sure you want to start the day?"
        busy={start.isPending}
        onCancel={() => setConfirming(false)}
        onConfirm={() => start.mutate(undefined, { onSettled: () => setConfirming(false) })}
      >
        The phone locks until today's requirement is verified by the Mac.
      </ConfirmDialog>
    </div>
  );
}

function ProgressCard({ status: s, tz }: { status: Status; tz: string }) {
  const p = s.progress;
  const met = s.day.status === "MET";
  return (
    <Card title="Progress">
      <div className="space-y-5">
        {p.debt.required_minutes > 0 && (
          <ProgressBar
            label="Yesterday's debt"
            tone="amber"
            done={p.debt.done_minutes}
            required={p.debt.required_minutes}
            hint="Paid first, before today's target."
          />
        )}
        <ProgressBar
          label="Today's target"
          done={p.target.done_minutes}
          required={p.target.required_minutes}
        />
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
        <Stat label="Verified" value={fmtMinutes(p.verified_minutes)} />
        <Stat label="Required" value={fmtMinutes(p.required_minutes)} />
        <Stat label="Remaining" value={fmtMinutes(p.remaining_minutes)} />
      </dl>
      {p.written_off_minutes > 0 && (
        <p className="mt-4 text-xs text-slate-500">
          {fmtMinutes(p.written_off_minutes)} of debt above the daily cap was written off (kept in
          stats, not enforced).
        </p>
      )}
      {met && s.day.met_at && (
        <Notice tone="green">
          Target met at {fmtTime(s.day.met_at, tz)} 🎉 Extra minutes are recorded for stats but
          don't count toward tomorrow.
        </Notice>
      )}
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-slate-500">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
    </div>
  );
}

function TasksCard() {
  const tasks = useTasks();
  const add = useAddTask();
  const update = useUpdateTask();
  const remove = useDeleteTask();
  const [title, setTitle] = useState("");

  function submit(e: FormEvent) {
    e.preventDefault();
    const t = title.trim();
    if (!t) return;
    add.mutate({ title: t, position: tasks.data?.length ?? 0 }, { onSuccess: () => setTitle("") });
  }

  return (
    <Card title="Tasks for today">
      <p className="mb-3 text-xs text-slate-500">Informational only — they don't affect the lock.</p>
      {tasks.isPending ? (
        <Loading />
      ) : (
        <ul className="mb-4 divide-y divide-slate-100 dark:divide-slate-800">
          {tasks.data?.map((t) => (
            <li key={t.id} className="flex items-center gap-3 py-2">
              <input
                type="checkbox"
                className="size-4 accent-indigo-600"
                checked={t.done}
                aria-label={`Done: ${t.title}`}
                onChange={(e) => update.mutate({ id: t.id, done: e.target.checked })}
              />
              <span className={t.done ? "flex-1 text-slate-400 line-through" : "flex-1"}>
                {t.title}
              </span>
              <Button
                variant="ghost"
                aria-label={`Delete ${t.title}`}
                onClick={() => remove.mutate(t.id)}
              >
                ✕
              </Button>
            </li>
          ))}
          {tasks.data?.length === 0 && (
            <li className="py-2 text-sm text-slate-500">No tasks yet.</li>
          )}
        </ul>
      )}
      <form onSubmit={submit} className="flex gap-2">
        <Input
          placeholder="Add a task…"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
          aria-label="New task"
        />
        <Button type="submit" variant="secondary" disabled={add.isPending}>Add</Button>
      </form>
      <ErrorText error={add.error && errorMessage(add.error)} />
    </Card>
  );
}
