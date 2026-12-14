"""Allow/blocklist matching. Pure logic — no macOS calls, fully unit-tested.

Rules come from the dashboard via `GET /rules` (the backend only sends rules that are in
effect today, so the anti-cheat "weakening changes start tomorrow" logic lives server-side).

Decisions:
  * Blocklist wins over allowlist.
  * If a browser is frontmost, only the tab's domain decides — putting Chrome itself on the
    app allowlist would otherwise allow YouTube. (An app BLOCK on a browser still applies.)
  * Domains match on label boundaries: `leetcode.com` matches `us.leetcode.com`, not
    `notleetcode.com`.
  * Fail closed: unknown app, unreadable URL, or unsupported browser → not counted.
"""

from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit


class BrowserKind(StrEnum):
    CHROMIUM = "chromium"  # Chrome, Arc, Brave, Edge — same AppleScript dictionary
    SAFARI = "safari"


SUPPORTED_BROWSERS: dict[str, BrowserKind] = {
    "com.google.chrome": BrowserKind.CHROMIUM,
    "company.thebrowser.browser": BrowserKind.CHROMIUM,  # Arc
    "com.brave.browser": BrowserKind.CHROMIUM,
    "com.microsoft.edgemac": BrowserKind.CHROMIUM,
    "com.apple.safari": BrowserKind.SAFARI,
}

# Browsers whose tab URL can't be read via AppleScript. They are never counted, even if
# someone puts them on the app allowlist, because that would allow every website.
UNSUPPORTED_BROWSERS: frozenset[str] = frozenset({
    "org.mozilla.firefox",
    "org.mozilla.firefoxdeveloperedition",
    "org.mozilla.nightly",
    "com.operasoftware.opera",
    "com.vivaldi.vivaldi",
    "app.zen-browser.zen",
    "com.kagi.kagimacos",  # Orion
    "org.chromium.chromium",
    "com.google.chrome.beta",
    "com.google.chrome.canary",
    "com.apple.safaritechnologypreview",
})


class Verdict(StrEnum):
    GOOD = "GOOD"        # allowlisted, counts toward the minute
    NEUTRAL = "NEUTRAL"  # not allowed (unknown, unreadable, screen locked) — doesn't count
    BLOCKED = "BLOCKED"  # blocklisted — voids the whole minute


@dataclass(frozen=True)
class Activity:
    """One snapshot of what's on screen. The full URL is never kept — only its domain."""

    bundle_id: str | None
    app_name: str | None
    domain: str | None = None
    url_readable: bool = True  # False when the browser's URL couldn't be read
    screen_locked: bool = False


@dataclass(frozen=True)
class Classification:
    verdict: Verdict
    reason: str


@dataclass(frozen=True)
class Rule:
    kind: str    # "APP" | "DOMAIN"
    action: str  # "ALLOW" | "BLOCK"
    pattern: str


def domain_of(url: str | None) -> str | None:
    """Host of an http(s) URL, lowercased, without `www.`. Other schemes → None."""
    if not url:
        return None
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.hostname.lower().rstrip(".").removeprefix("www.")


def domain_matches(domain: str, pattern: str) -> bool:
    return domain == pattern or domain.endswith("." + pattern)


class RuleSet:
    def __init__(self, rules: list[Rule] | None = None) -> None:
        self.rules = list(rules or [])
        by = {(k, a): set() for k in ("APP", "DOMAIN") for a in ("ALLOW", "BLOCK")}
        for r in self.rules:
            if (r.kind, r.action) in by:
                by[(r.kind, r.action)].add(r.pattern.strip().lower().removeprefix("www."))
        self.allow_apps = frozenset(by[("APP", "ALLOW")])
        self.block_apps = frozenset(by[("APP", "BLOCK")])
        self.allow_domains = frozenset(by[("DOMAIN", "ALLOW")])
        self.block_domains = frozenset(by[("DOMAIN", "BLOCK")])

    @classmethod
    def from_api(cls, payload: list[dict]) -> "RuleSet":
        return cls([Rule(r["kind"], r["action"], r["pattern"]) for r in payload])

    def to_api(self) -> list[dict]:
        return [{"kind": r.kind, "action": r.action, "pattern": r.pattern} for r in self.rules]

    def __len__(self) -> int:
        return len(self.rules)

    def classify(self, act: Activity) -> Classification:
        if act.screen_locked:
            return Classification(Verdict.NEUTRAL, "Screen is locked")
        if not act.bundle_id:
            return Classification(Verdict.NEUTRAL, "No app in front")

        bundle = act.bundle_id.lower()
        name = act.app_name or act.bundle_id
        if bundle in self.block_apps:
            return Classification(Verdict.BLOCKED, f"{name} is blocked")
        if bundle in UNSUPPORTED_BROWSERS:
            return Classification(Verdict.NEUTRAL, f"{name}: tab address can't be read")
        if bundle in SUPPORTED_BROWSERS:
            return self._classify_domain(name, act)
        if bundle in self.allow_apps:
            return Classification(Verdict.GOOD, f"{name} is allowed")
        return Classification(Verdict.NEUTRAL, f"{name} isn't on the allowlist")

    def _classify_domain(self, name: str, act: Activity) -> Classification:
        if not act.url_readable:
            return Classification(Verdict.NEUTRAL, f"{name}: couldn't read the tab address")
        if not act.domain:
            return Classification(Verdict.NEUTRAL, f"{name}: not a website")
        if any(domain_matches(act.domain, p) for p in self.block_domains):
            return Classification(Verdict.BLOCKED, f"{act.domain} is blocked")
        if any(domain_matches(act.domain, p) for p in self.allow_domains):
            return Classification(Verdict.GOOD, f"{act.domain} is allowed")
        return Classification(Verdict.NEUTRAL, f"{act.domain} isn't on the allowlist")
