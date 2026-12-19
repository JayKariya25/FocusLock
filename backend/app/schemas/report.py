from datetime import date, datetime

from pydantic import Field

from app.models import CallDirection, CallOutcome, DayStatus, RuleKind
from app.schemas.common import ApiModel
from app.services.report import Report


class ReportDayOut(ApiModel):
    study_date: date
    status: DayStatus
    finished: bool = Field(description="The day has ended. Today is not finished.")
    target_minutes: int
    debt_required_minutes: int
    required_minutes: int
    verified_minutes: int
    debt_out_minutes: int | None
    written_off_minutes: int
    emergency_unlocks: int
    failsafe_unlocks: int


class DayPointOut(ApiModel):
    study_date: date
    verified_minutes: int


class StudyStatsOut(ApiModel):
    total_verified_minutes: int = Field(description="All days of the month, today included.")
    finished_days: int
    daily_average_minutes: int | None = Field(description="Over finished days; null if none.")
    best_day: DayPointOut | None
    worst_day: DayPointOut | None


class TargetStatsOut(ApiModel):
    met_days: int = Field(description="Includes today once its target is met.")
    missed_days: int


class DebtStatsOut(ApiModel):
    times_carried_over: int = Field(description="Finished days that ended with debt.")
    new_debt_minutes: int = Field(
        description="Each day's shortfall on its own target, counted once."
    )
    paid_back_minutes: int
    written_off_minutes: int = Field(description="Debt over the cap: recorded, never enforced.")
    owed_minutes: int
    owed_is_current: bool = Field(
        description="True: owed right now (this month). False: owed at the end of the month."
    )


class ReportUnlockOut(ApiModel):
    id: int
    started_at: datetime
    ends_at: datetime | None
    reason: str | None


class UnlockStatsOut(ApiModel):
    count: int
    events: list[ReportUnlockOut]


class CallStatsOut(ApiModel):
    blocked_total: int = Field(description="incoming_silenced + outgoing_blocked")
    incoming_silenced: int
    outgoing_blocked: int
    contacts_rang_through: int = Field(description="A contact's repeat call that rang.")
    contacts_called: int = Field(description="Calls you made to a contact while locked.")
    emergency_services: int = Field(description="112 etc., either way.")


class ActivityOut(ApiModel):
    label: str = Field(description="Domain for browser minutes, otherwise the app's name.")
    kind: RuleKind
    minutes: int


class MonthlyReportOut(ApiModel):
    month: str = Field(examples=["2026-12"])
    current_month: str
    first_month: str = Field(description="The month of the first study day: the picker's limit.")
    timezone: str
    study: StudyStatsOut
    target: TargetStatsOut
    debt: DebtStatsOut
    emergency_unlocks: UnlockStatsOut
    failsafe_unlocks: UnlockStatsOut
    calls: CallStatsOut
    top_activities: list[ActivityOut]
    days: list[ReportDayOut]

    @classmethod
    def build(cls, r: Report) -> "MonthlyReportOut":
        def point(d):
            return DayPointOut(study_date=d.study_date, verified_minutes=d.verified_minutes) \
                if d else None

        def unlocks(events):
            return UnlockStatsOut(count=len(events), events=[
                ReportUnlockOut(id=e.id, started_at=e.started_at, ends_at=e.ends_at,
                                reason=e.reason)
                for e in events
            ])

        inc, out = CallDirection.INCOMING, CallDirection.OUTGOING
        silenced = r.calls[inc, CallOutcome.REJECTED]
        blocked = r.calls[out, CallOutcome.REJECTED]
        return cls(
            month=str(r.month), current_month=str(r.current_month),
            first_month=str(r.first_month), timezone=r.timezone,
            study=StudyStatsOut(
                total_verified_minutes=r.total_verified, finished_days=r.finished_days,
                daily_average_minutes=r.average, best_day=point(r.best),
                worst_day=point(r.worst),
            ),
            target=TargetStatsOut(met_days=r.met_days, missed_days=r.missed_days),
            debt=DebtStatsOut(
                times_carried_over=r.times_carried, new_debt_minutes=r.new_debt,
                paid_back_minutes=r.paid_back, written_off_minutes=r.written_off,
                owed_minutes=r.debt_owed, owed_is_current=r.debt_is_current,
            ),
            emergency_unlocks=unlocks(r.emergencies),
            failsafe_unlocks=unlocks(r.failsafes),
            calls=CallStatsOut(
                blocked_total=silenced + blocked, incoming_silenced=silenced,
                outgoing_blocked=blocked,
                contacts_rang_through=r.calls[inc, CallOutcome.RANG_THROUGH],
                contacts_called=r.calls[out, CallOutcome.RANG_THROUGH],
                emergency_services=r.calls[inc, CallOutcome.EMERGENCY_SERVICE]
                + r.calls[out, CallOutcome.EMERGENCY_SERVICE],
            ),
            top_activities=[
                ActivityOut(label=a.label, kind=RuleKind.DOMAIN if a.is_domain else RuleKind.APP,
                            minutes=a.minutes)
                for a in r.activities
            ],
            days=[
                ReportDayOut(
                    study_date=line.day.study_date, status=line.day.status,
                    finished=line.finished, target_minutes=line.day.target_minutes,
                    debt_required_minutes=line.day.debt_required_minutes,
                    required_minutes=line.day.required_minutes,
                    verified_minutes=line.day.verified_minutes,
                    debt_out_minutes=line.day.debt_out_minutes,
                    written_off_minutes=line.day.written_off_minutes,
                    emergency_unlocks=line.emergency_unlocks,
                    failsafe_unlocks=line.failsafe_unlocks,
                )
                for line in r.days
            ],
        )
