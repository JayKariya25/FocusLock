from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.deps import AnyPrincipal, ClockDep, DbDep, Principal
from app.models import DeviceKind
from app.schemas.report import MonthlyReportOut
from app.services.errors import DomainError
from app.services.report import Month, build_report

router = APIRouter(tags=["report"])


def _dashboard_or_phone(principal: AnyPrincipal) -> Principal:
    """The phone shows the report too (spec 4.8: web + app). The Mac agent has no use for it."""
    if principal.device is not None and principal.device.kind != DeviceKind.ANDROID:
        raise DomainError("forbidden", "Only the dashboard and the phone can read the report", 403)
    return principal


@router.get("/reports/monthly", response_model=MonthlyReportOut)
def monthly_report(
    principal: Annotated[Principal, Depends(_dashboard_or_phone)],
    db: DbDep,
    clock: ClockDep,
    month: Annotated[str | None, Query(
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="YYYY-MM, by study date. Defaults to the current month.",
    )] = None,
) -> MonthlyReportOut:
    report = build_report(
        db, principal.user_id, clock.now(), Month.parse(month) if month else None
    )
    db.commit()  # rollover may have closed/opened days
    return MonthlyReportOut.build(report)
