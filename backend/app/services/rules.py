"""Allow/blocklist with the same anti-cheat rule as settings:
adding a BLOCK or removing an ALLOW (stricter) applies now; adding an ALLOW or removing a
BLOCK (weaker) only takes effect from the next study day."""

import re
from datetime import date, datetime, timedelta
from enum import StrEnum

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import ActivityRule, RuleAction, RuleKind
from app.services.errors import DomainError
from app.services.study_day import current_study_date, ensure_current_day, load_settings

_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_BUNDLE_RE = re.compile(r"^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$")


class RuleState(StrEnum):
    ACTIVE = "ACTIVE"
    PENDING_ADD = "PENDING_ADD"          # weakening ALLOW, active from tomorrow
    PENDING_REMOVAL = "PENDING_REMOVAL"  # weakening BLOCK removal, active until tonight


def normalize_pattern(kind: RuleKind, raw: str) -> str:
    value = raw.strip()
    if kind == RuleKind.DOMAIN:
        value = value.lower()
        value = re.sub(r"^[a-z]+://", "", value).split("/")[0].split(":")[0]
        value = value.removeprefix("www.")
        if not _DOMAIN_RE.match(value):
            raise DomainError("invalid_pattern", f"{raw!r} is not a valid domain", 422)
    elif not _BUNDLE_RE.match(value):
        raise DomainError(
            "invalid_pattern", f"{raw!r} is not a macOS bundle id (e.g. com.microsoft.VSCode)", 422
        )
    return value


def rule_state(rule: ActivityRule, today: date) -> RuleState:
    if rule.active_from > today:
        return RuleState.PENDING_ADD
    if rule.active_until is not None:
        return RuleState.PENDING_REMOVAL
    return RuleState.ACTIVE


def is_effective(rule: ActivityRule, today: date) -> bool:
    return rule.active_from <= today and (rule.active_until is None or today < rule.active_until)


def list_rules(db: Session, user_id: int, now: datetime) -> tuple[list[ActivityRule], date]:
    ensure_current_day(db, user_id, now)
    today = current_study_date(load_settings(db, user_id), now)
    rules = list(db.scalars(
        select(ActivityRule)
        .where(ActivityRule.user_id == user_id)
        .where(or_(ActivityRule.active_until.is_(None), ActivityRule.active_until > today))
        .order_by(ActivityRule.kind, ActivityRule.action, ActivityRule.pattern)
    ))
    return rules, today


def add_rule(
    db: Session, user_id: int, kind: RuleKind, action: RuleAction, raw_pattern: str,
    now: datetime,
) -> ActivityRule:
    ensure_current_day(db, user_id, now)
    settings = load_settings(db, user_id)
    today = current_study_date(settings, now)
    pattern = normalize_pattern(kind, raw_pattern)

    existing = db.scalar(select(ActivityRule).where(
        ActivityRule.user_id == user_id, ActivityRule.kind == kind,
        ActivityRule.action == action, ActivityRule.pattern == pattern,
    ))
    if action == RuleAction.BLOCK:
        if existing is None:
            existing = ActivityRule(user_id=user_id, kind=kind, action=action, pattern=pattern,
                                    active_from=today, created_at=now)
            db.add(existing)
        else:  # re-adding a block cancels a pending removal
            existing.active_until = None
            existing.active_from = min(existing.active_from, today)
        settings.config_version += 1
    elif existing is None:
        existing = ActivityRule(user_id=user_id, kind=kind, action=action, pattern=pattern,
                                active_from=today + timedelta(days=1), created_at=now)
        db.add(existing)
    db.flush()
    return existing


def remove_rule(db: Session, user_id: int, rule_id: int, now: datetime) -> ActivityRule | None:
    """Returns the rule if it lingers until tonight, None if it was deleted outright."""
    ensure_current_day(db, user_id, now)
    settings = load_settings(db, user_id)
    today = current_study_date(settings, now)
    rule = db.get(ActivityRule, rule_id)
    if rule is None or rule.user_id != user_id:
        raise DomainError("not_found", "Rule not found", 404)

    if rule.action == RuleAction.BLOCK and rule.active_from <= today:
        rule.active_until = today + timedelta(days=1)  # still blocked for the rest of today
        db.flush()
        return rule

    was_effective = is_effective(rule, today)
    db.delete(rule)  # removing an ALLOW, or a not-yet-active rule, is never weaker
    if was_effective:
        settings.config_version += 1
    db.flush()
    return None
