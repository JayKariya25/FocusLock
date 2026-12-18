"""Offline event sync from the phone: failsafe unlocks and call-screening log."""

import uuid

from sqlalchemy import select

from app.models import CallEvent
from tests.helpers import iso, ist, parse


def _sync(api, **body):
    return api.client.post("/api/v1/events/sync", json=body, headers=api.android)


def test_failsafe_sync_is_idempotent_and_does_not_cancel_requirement(api):
    api.at(ist(2026, 3, 2, 7, 0)).start()
    event_id = str(uuid.uuid4())
    api.at(ist(2026, 3, 2, 12, 0))
    ongoing = {"client_event_id": event_id, "started_at": iso(ist(2026, 3, 2, 9, 0))}
    assert _sync(api, failsafe_unlocks=[ongoing]).json()["failsafe_upserted"] == 1
    ended = ongoing | {"ended_at": iso(ist(2026, 3, 2, 11, 0))}
    _sync(api, failsafe_unlocks=[ended])
    _sync(api, failsafe_unlocks=[ongoing])           # stale resync must not erase the end

    [event] = api.client.get("/api/v1/unlock-events", headers=api.user).json()
    assert event["type"] == "FAILSAFE"
    assert parse(event["ends_at"]) == ist(2026, 3, 2, 11, 0)
    assert event["study_day_id"] is not None

    s = api.state()
    assert s["lock"]["locked"] is True                # server still requires the time
    assert s["progress"]["remaining_minutes"] == 420


def test_call_events_dedupe_and_match_contacts(api, db):
    api.client.post("/api/v1/contacts", json={"name": "Mom", "phone_e164": "+919812345678"},
                    headers=api.user)
    calls = [
        {"client_event_id": str(uuid.uuid4()), "occurred_at": iso(ist(2026, 3, 2, 5, 30)),
         "direction": "INCOMING", "outcome": "REJECTED", "phone_number": "+919812345678"},
        {"client_event_id": str(uuid.uuid4()), "occurred_at": iso(ist(2026, 3, 2, 5, 40)),
         "direction": "INCOMING", "outcome": "REJECTED", "phone_number": None},
    ]
    assert _sync(api, calls=calls).json()["calls_inserted"] == 2
    assert _sync(api, calls=calls).json()["calls_duplicate"] == 2
    rows = db.scalars(select(CallEvent).order_by(CallEvent.occurred_at)).all()
    assert rows[0].contact_id is not None
    assert rows[1].contact_id is None


def test_future_events_rejected(api):
    r = _sync(api, failsafe_unlocks=[
        {"client_event_id": str(uuid.uuid4()), "started_at": iso(ist(2026, 3, 2, 7, 0))}
    ])
    assert r.status_code == 422


def test_only_the_phone_syncs_events(api):
    r = api.client.post("/api/v1/events/sync", json={}, headers=api.mac)
    assert r.status_code == 403


def test_contacts_crud(api):
    r = api.client.post("/api/v1/contacts", json={"name": "Dad", "phone_e164": "+919800000001"},
                        headers=api.user)
    assert r.status_code == 201
    dup = api.client.post("/api/v1/contacts", json={"name": "Dad", "phone_e164": "+919800000001"},
                          headers=api.user)
    assert dup.status_code == 409
    bad = api.client.post("/api/v1/contacts", json={"name": "X", "phone_e164": "98000"},
                          headers=api.user)
    assert bad.status_code == 422
    assert len(api.client.get("/api/v1/contacts", headers=api.android).json()) == 1
    assert api.client.delete(f"/api/v1/contacts/{r.json()['id']}",
                             headers=api.user).status_code == 204


def _call(when, outcome="REJECTED", number=None, direction="INCOMING"):
    return {"client_event_id": str(uuid.uuid4()), "occurred_at": iso(when),
            "direction": direction, "outcome": outcome, "phone_number": number}


def test_strangers_numbers_are_never_stored(api, db):
    api.client.post("/api/v1/contacts", json={"name": "Mom", "phone_e164": "+919812345678"},
                    headers=api.user)
    api.at(ist(2026, 3, 2, 9, 0))
    _sync(api, calls=[_call(ist(2026, 3, 2, 8, 0), number="+919999999999"),
                      _call(ist(2026, 3, 2, 8, 1), number="+919812345678")])
    stranger, mom = db.scalars(select(CallEvent).order_by(CallEvent.occurred_at)).all()
    assert stranger.phone_number is None and stranger.contact_id is None
    assert mom.phone_number == "+919812345678" and mom.contact_id is not None


def test_call_log_for_the_dashboard(api):
    mom = api.client.post("/api/v1/contacts", json={"name": "Mom", "phone_e164": "+919812345678"},
                          headers=api.user).json()
    api.at(ist(2026, 3, 2, 9, 0))
    _sync(api, calls=[
        _call(ist(2026, 3, 2, 8, 0)),
        _call(ist(2026, 3, 2, 8, 1), number="+919812345678"),
        _call(ist(2026, 3, 2, 8, 2), "RANG_THROUGH", "+919812345678"),
        _call(ist(2026, 3, 2, 8, 3), "REJECTED", None, "OUTGOING"),
    ])
    log = api.client.get("/api/v1/call-events", headers=api.user).json()
    assert [(c["direction"], c["outcome"], c["contact_name"]) for c in log] == [
        ("OUTGOING", "REJECTED", None),
        ("INCOMING", "RANG_THROUGH", "Mom"),
        ("INCOMING", "REJECTED", "Mom"),
        ("INCOMING", "REJECTED", None),
    ]
    assert log[1]["contact_id"] == mom["id"]
    assert len(api.client.get("/api/v1/call-events?limit=2", headers=api.user).json()) == 2
    # Removing the contact keeps the history, without the name.
    api.client.delete(f"/api/v1/contacts/{mom['id']}", headers=api.user)
    assert api.client.get("/api/v1/call-events", headers=api.user).json()[1]["contact_name"] is None


def test_call_log_is_dashboard_only(api):
    assert api.client.get("/api/v1/call-events", headers=api.android).status_code == 403
