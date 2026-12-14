import pytest

from focuslock_agent.rules import Activity, Rule, RuleSet, Verdict, domain_matches, domain_of

RULES = RuleSet([
    Rule("APP", "ALLOW", "com.microsoft.VSCode"),
    Rule("APP", "ALLOW", "com.google.Chrome"),  # allowing a browser app must not allow sites
    Rule("APP", "BLOCK", "com.valvesoftware.steam"),
    Rule("DOMAIN", "ALLOW", "leetcode.com"),
    Rule("DOMAIN", "ALLOW", "youtube.com"),
    Rule("DOMAIN", "BLOCK", "youtube.com"),  # blocklist wins
    Rule("DOMAIN", "BLOCK", "instagram.com"),
])


def chrome(domain, readable=True):
    return Activity("com.google.Chrome", "Google Chrome", domain=domain, url_readable=readable)


@pytest.mark.parametrize("url,expected", [
    ("https://www.LeetCode.com/problems/two-sum/?x=1", "leetcode.com"),
    ("http://us.leetcode.com:8080/a", "us.leetcode.com"),
    ("chrome://newtab/", None),
    ("file:///Users/jay/notes.pdf", None),
    ("about:blank", None),
    ("", None),
    (None, None),
])
def test_domain_of(url, expected):
    assert domain_of(url) == expected


def test_domain_matches_on_label_boundary():
    assert domain_matches("leetcode.com", "leetcode.com")
    assert domain_matches("us.leetcode.com", "leetcode.com")
    assert not domain_matches("notleetcode.com", "leetcode.com")
    assert not domain_matches("leetcode.com.evil.io", "leetcode.com")


def test_allowed_app_counts():
    assert RULES.classify(Activity("com.microsoft.VSCode", "Code")).verdict is Verdict.GOOD


def test_app_matching_is_case_insensitive():
    assert RULES.classify(Activity("com.microsoft.vscode", "Code")).verdict is Verdict.GOOD


def test_unknown_app_does_not_count():
    r = RULES.classify(Activity("com.tinyspeck.slackmacgap", "Slack"))
    assert r.verdict is Verdict.NEUTRAL
    assert r.reason == "Slack isn't on the allowlist"


def test_blocked_app():
    assert RULES.classify(Activity("com.valvesoftware.steam", "Steam")).verdict is Verdict.BLOCKED


def test_browser_decided_by_domain_not_app_allowlist():
    assert RULES.classify(chrome("leetcode.com")).verdict is Verdict.GOOD
    assert RULES.classify(chrome("us.leetcode.com")).verdict is Verdict.GOOD
    assert RULES.classify(chrome("reddit.com")).verdict is Verdict.NEUTRAL


def test_blocklist_wins_over_allowlist():
    assert RULES.classify(chrome("youtube.com")).verdict is Verdict.BLOCKED
    assert RULES.classify(chrome("m.youtube.com")).verdict is Verdict.BLOCKED


def test_unreadable_url_or_non_website_fails_closed():
    assert RULES.classify(chrome(None, readable=False)).verdict is Verdict.NEUTRAL
    assert RULES.classify(chrome(None)).verdict is Verdict.NEUTRAL


def test_unsupported_browser_never_counts_even_if_allowlisted():
    rules = RuleSet([Rule("APP", "ALLOW", "org.mozilla.firefox")])
    r = rules.classify(Activity("org.mozilla.firefox", "Firefox"))
    assert r.verdict is Verdict.NEUTRAL
    assert "can't be read" in r.reason


def test_app_block_on_a_browser_applies():
    rules = RuleSet([Rule("APP", "BLOCK", "com.apple.Safari"),
                     Rule("DOMAIN", "ALLOW", "leetcode.com")])
    act = Activity("com.apple.Safari", "Safari", domain="leetcode.com")
    assert rules.classify(act).verdict is Verdict.BLOCKED


def test_screen_locked_never_counts():
    act = Activity("com.microsoft.VSCode", "Code", screen_locked=True)
    assert RULES.classify(act).verdict is Verdict.NEUTRAL


def test_from_api_roundtrip():
    payload = [{"id": 1, "kind": "DOMAIN", "action": "ALLOW", "pattern": "leetcode.com",
                "active_from": "2026-12-12", "active_until": None, "state": "ACTIVE"}]
    rules = RuleSet.from_api(payload)
    assert rules.allow_domains == {"leetcode.com"}
    assert rules.to_api() == [{"kind": "DOMAIN", "action": "ALLOW", "pattern": "leetcode.com"}]
