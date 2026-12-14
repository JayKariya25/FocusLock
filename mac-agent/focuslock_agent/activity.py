"""What's on screen: frontmost app (NSWorkspace) and, for browsers, the active tab's domain
(AppleScript via `osascript`). No window titles are read; the full URL is reduced to its
domain immediately and never stored.

Permissions: none for the frontmost app; Automation (per browser) for the tab URL.
"""

import logging
import subprocess
import threading

import Quartz
from AppKit import NSWorkspace

from focuslock_agent.rules import SUPPORTED_BROWSERS, Activity, BrowserKind, domain_of

log = logging.getLogger(__name__)

_SCRIPT = {
    BrowserKind.CHROMIUM: 'tell application id "{bid}" to if (count of windows) > 0 then '
                          "get URL of active tab of front window",
    BrowserKind.SAFARI: 'tell application id "{bid}" to if (count of windows) > 0 then '
                        "get URL of current tab of front window",
}
OSASCRIPT_TIMEOUT = 3.0
NOT_AUTHORIZED = "-1743"  # errAEEventNotPermitted: Automation permission denied


class UrlResult:
    __slots__ = ("url", "readable", "denied")

    def __init__(self, url: str | None, readable: bool, denied: bool = False) -> None:
        self.url, self.readable, self.denied = url, readable, denied


def frontmost_app() -> tuple[str | None, str | None]:
    # Safe off the main thread: the rumps run loop keeps NSWorkspace's state current.
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None, None
    return app.bundleIdentifier(), app.localizedName()


def screen_locked() -> bool:
    session = Quartz.CGSessionCopyCurrentDictionary() or {}
    if session.get("CGSSessionScreenIsLocked", 0):
        return True
    return bool(Quartz.CGDisplayIsAsleep(Quartz.CGMainDisplayID()))


def browser_url(bundle_id: str) -> UrlResult:
    kind = SUPPORTED_BROWSERS.get(bundle_id.lower())
    if kind is None:
        return UrlResult(None, readable=False)
    script = _SCRIPT[kind].format(bid=bundle_id)
    try:
        proc = subprocess.run(["/usr/bin/osascript", "-e", script], capture_output=True,
                              text=True, timeout=OSASCRIPT_TIMEOUT)
    except subprocess.TimeoutExpired:
        return UrlResult(None, readable=False)
    if proc.returncode != 0:
        return UrlResult(None, readable=False, denied=NOT_AUTHORIZED in proc.stderr)
    return UrlResult(proc.stdout.strip() or None, readable=True)


class ActivitySampler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.automation_denied: set[str] = set()  # browsers the user hasn't allowed yet

    def sample(self) -> Activity:
        locked = screen_locked()
        bundle, name = frontmost_app()
        if locked or not bundle or bundle.lower() not in SUPPORTED_BROWSERS:
            return Activity(bundle, name, screen_locked=locked)
        res = browser_url(bundle)
        with self._lock:
            if res.denied:
                if bundle not in self.automation_denied:
                    log.warning("Automation permission denied for %s", bundle)
                self.automation_denied.add(bundle)
            elif res.readable:
                self.automation_denied.discard(bundle)
        return Activity(bundle, name, domain=domain_of(res.url), url_readable=res.readable)
