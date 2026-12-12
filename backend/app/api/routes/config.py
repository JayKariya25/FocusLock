from fastapi import APIRouter, Response
from sqlalchemy import select

from app.api.deps import AnyPrincipal, ClockDep, DbDep, Principal, UserPrincipal
from app.models import ActivityRule, EmergencyContact
from app.schemas.activity import ContactIn, ContactOut
from app.schemas.settings import (
    PendingChangeOut,
    RuleIn,
    RuleOut,
    SettingsOut,
    SettingsPatch,
    SettingsUpdateOut,
    SettingsValues,
)
from app.services import settings_policy
from app.services.errors import DomainError
from app.services.rules import add_rule, is_effective, list_rules, remove_rule, rule_state
from app.services.settings import pending_changes, update_settings
from app.services.study_day import current_study_date, ensure_current_day, load_settings

router = APIRouter(tags=["settings"])


def _settings_out(db, principal: Principal) -> SettingsOut:
    settings = load_settings(db, principal.user_id)
    pending = []
    if principal.is_user:  # devices only ever see effective values
        pending = [
            PendingChangeOut(field=p.field, value=p.value, effective_date=p.effective_date)
            for p in pending_changes(db, principal.user_id)
        ]
    return SettingsOut(config_version=settings.config_version,
                       values=SettingsValues.model_validate(settings), pending=pending)


@router.get("/settings", response_model=SettingsOut)
def get_settings(principal: AnyPrincipal, db: DbDep, clock: ClockDep) -> SettingsOut:
    ensure_current_day(db, principal.user_id, clock.now())  # applies due pending changes
    db.commit()
    return _settings_out(db, principal)


@router.patch("/settings", response_model=SettingsUpdateOut)
def patch_settings(
    body: SettingsPatch, principal: UserPrincipal, db: DbDep, clock: ClockDep
) -> SettingsUpdateOut:
    """Stricter changes apply now; lock-weakening ones are deferred to the next study day."""
    result = update_settings(db, principal.user_id, body.changes(), clock.now())
    db.commit()
    out = _settings_out(db, principal)
    return SettingsUpdateOut(**out.model_dump(), applied_now=result.applied_now,
                             deferred=result.deferred)


@router.get("/settings/policy")
def settings_policy_table(principal: UserPrincipal) -> dict[str, str]:
    """Which direction counts as 'stricter' for each field (used by the dashboard UI)."""
    return {name: policy.name for name, policy in settings_policy.FIELD_POLICY.items()}


# --- allow / blocklist -------------------------------------------------------------

def _rule_out(rule: ActivityRule, today) -> RuleOut:
    return RuleOut(id=rule.id, kind=rule.kind, action=rule.action, pattern=rule.pattern,
                   active_from=rule.active_from, active_until=rule.active_until,
                   state=rule_state(rule, today))


@router.get("/rules", response_model=list[RuleOut])
def get_rules(principal: AnyPrincipal, db: DbDep, clock: ClockDep) -> list[RuleOut]:
    rules, today = list_rules(db, principal.user_id, clock.now())
    db.commit()
    if not principal.is_user:  # the Mac agent gets exactly what applies today
        rules = [r for r in rules if is_effective(r, today)]
    return [_rule_out(r, today) for r in rules]


@router.post("/rules", response_model=RuleOut, status_code=201)
def create_rule(body: RuleIn, principal: UserPrincipal, db: DbDep, clock: ClockDep) -> RuleOut:
    now = clock.now()
    rule = add_rule(db, principal.user_id, body.kind, body.action, body.pattern, now)
    today = current_study_date(load_settings(db, principal.user_id), now)
    db.commit()
    return _rule_out(rule, today)


@router.delete("/rules/{rule_id}", response_model=RuleOut | None)
def delete_rule(rule_id: int, principal: UserPrincipal, db: DbDep, clock: ClockDep):
    now = clock.now()
    lingering = remove_rule(db, principal.user_id, rule_id, now)
    today = current_study_date(load_settings(db, principal.user_id), now)
    db.commit()
    if lingering is None:
        return Response(status_code=204)
    return _rule_out(lingering, today)


# --- emergency contacts --------------------------------------------------------------

@router.get("/contacts", response_model=list[ContactOut])
def list_contacts(principal: AnyPrincipal, db: DbDep) -> list[EmergencyContact]:
    return list(db.scalars(
        select(EmergencyContact).where(EmergencyContact.user_id == principal.user_id)
        .order_by(EmergencyContact.name)
    ))


@router.post("/contacts", response_model=ContactOut, status_code=201)
def add_contact(body: ContactIn, principal: UserPrincipal, db: DbDep) -> EmergencyContact:
    duplicate = db.scalar(select(EmergencyContact.id).where(
        EmergencyContact.user_id == principal.user_id,
        EmergencyContact.phone_e164 == body.phone_e164,
    ))
    if duplicate is not None:
        raise DomainError("duplicate_contact", "That number is already a contact", 409)
    contact = EmergencyContact(user_id=principal.user_id, name=body.name,
                               phone_e164=body.phone_e164)
    db.add(contact)
    db.flush()
    load_settings(db, principal.user_id).config_version += 1
    db.commit()
    return contact


@router.delete("/contacts/{contact_id}", status_code=204)
def delete_contact(contact_id: int, principal: UserPrincipal, db: DbDep) -> Response:
    contact = db.get(EmergencyContact, contact_id)
    if contact is None or contact.user_id != principal.user_id:
        raise DomainError("not_found", "Contact not found", 404)
    db.delete(contact)
    load_settings(db, principal.user_id).config_version += 1
    db.commit()
    return Response(status_code=204)
