"""Allow/blocklist follows the same anti-cheat rule as settings."""

from tests.helpers import ist

AFTER_ROLLOVER = ist(2026, 3, 3, 5, 16)


def _add(api, kind, action, pattern):
    return api.client.post("/api/v1/rules", json={"kind": kind, "action": action,
                                                   "pattern": pattern}, headers=api.user)


def _patterns(api, headers):
    return [r["pattern"] for r in api.client.get("/api/v1/rules", headers=headers).json()]


def test_new_allow_rule_starts_tomorrow(api):
    r = _add(api, "DOMAIN", "ALLOW", "https://www.LeetCode.com/problems/two-sum")
    assert r.status_code == 201
    assert r.json()["pattern"] == "leetcode.com"
    assert r.json()["state"] == "PENDING_ADD"
    assert _patterns(api, api.mac) == []                     # agent ignores it today
    assert _patterns(api, api.user) == ["leetcode.com"]      # dashboard shows it as pending
    api.at(AFTER_ROLLOVER)
    assert _patterns(api, api.mac) == ["leetcode.com"]


def test_new_block_rule_applies_now(api):
    v0 = api.settings()["config_version"]
    r = _add(api, "DOMAIN", "BLOCK", "youtube.com")
    assert r.json()["state"] == "ACTIVE"
    assert _patterns(api, api.mac) == ["youtube.com"]
    assert api.settings()["config_version"] == v0 + 1


def test_removing_block_rule_waits_until_tomorrow(api):
    rule_id = _add(api, "DOMAIN", "BLOCK", "instagram.com").json()["id"]
    r = api.client.delete(f"/api/v1/rules/{rule_id}", headers=api.user)
    assert r.status_code == 200
    assert r.json()["state"] == "PENDING_REMOVAL"
    assert _patterns(api, api.mac) == ["instagram.com"]      # still blocked today
    api.at(AFTER_ROLLOVER)
    assert _patterns(api, api.mac) == []
    assert _patterns(api, api.user) == []


def test_re_adding_block_cancels_pending_removal(api):
    rule_id = _add(api, "DOMAIN", "BLOCK", "instagram.com").json()["id"]
    api.client.delete(f"/api/v1/rules/{rule_id}", headers=api.user)
    assert _add(api, "DOMAIN", "BLOCK", "instagram.com").json()["state"] == "ACTIVE"
    api.at(AFTER_ROLLOVER)
    assert _patterns(api, api.mac) == ["instagram.com"]


def test_removing_allow_rule_is_immediate(api):
    rule_id = _add(api, "APP", "ALLOW", "com.microsoft.VSCode").json()["id"]
    api.at(AFTER_ROLLOVER)
    assert _patterns(api, api.mac) == ["com.microsoft.VSCode"]
    assert api.client.delete(f"/api/v1/rules/{rule_id}", headers=api.user).status_code == 204
    assert _patterns(api, api.mac) == []


def test_invalid_patterns_rejected(api):
    assert _add(api, "DOMAIN", "ALLOW", "not a domain").status_code == 422
    assert _add(api, "APP", "ALLOW", "Visual Studio Code").status_code == 422


def test_devices_cannot_edit_rules(api):
    r = api.client.post("/api/v1/rules", json={"kind": "DOMAIN", "action": "ALLOW",
                                                "pattern": "youtube.com"}, headers=api.mac)
    assert r.status_code == 403
