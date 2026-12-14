"""First-run permission check with plain-language instructions.

The agent needs exactly two macOS permissions (no Accessibility — window titles are never
read): Camera, and Automation for each browser it reads the tab address from.
"""

import subprocess
from dataclasses import dataclass

from AppKit import NSWorkspace

from focuslock_agent.activity import browser_url
from focuslock_agent.face import camera_authorization, request_camera_access
from focuslock_agent.rules import SUPPORTED_BROWSERS

CAMERA_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera"
AUTOMATION_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_Automation"


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool | None  # None = not checked yet (e.g. browser not running)
    detail: str
    pane: str | None = None


def check_camera(request: bool = True) -> Check:
    status = camera_authorization()
    if status == "granted":
        return Check("Camera", True, "Allowed")
    if status == "not_determined":
        if request:
            request_camera_access()
        return Check("Camera", None, "macOS will ask — click Allow", CAMERA_PANE)
    return Check("Camera", False,
                 "Denied. System Settings → Privacy & Security → Camera → turn on "
                 "“FocusLock Agent” (or Terminal, when running from a terminal).", CAMERA_PANE)


def check_browsers() -> list[Check]:
    running = {
        (app.bundleIdentifier() or ""): app.localizedName()
        for app in NSWorkspace.sharedWorkspace().runningApplications()
    }
    checks = []
    for bundle, name in running.items():
        if bundle.lower() not in SUPPORTED_BROWSERS:
            continue
        res = browser_url(bundle)  # first call triggers the macOS Automation prompt
        if res.readable:
            checks.append(Check(f"Automation: {name}", True, "Allowed"))
        elif res.denied:
            checks.append(Check(
                f"Automation: {name}", False,
                f"Denied. System Settings → Privacy & Security → Automation → under "
                f"FocusLock Agent, turn on {name}.", AUTOMATION_PANE))
        else:
            checks.append(Check(f"Automation: {name}", None,
                                "Couldn't read a tab (no window open?) — try again later"))
    if not checks:
        checks.append(Check("Automation", None,
                            "No supported browser is running. macOS will ask the first time "
                            "you study in Safari, Chrome, Arc, Brave or Edge."))
    return checks


def run_checks(request: bool = True) -> list[Check]:
    return [check_camera(request), *check_browsers()]


def format_checks(checks: list[Check]) -> str:
    mark = {True: "✅", False: "❌", None: "⏳"}
    return "\n".join(f"{mark[c.ok]} {c.name}: {c.detail}" for c in checks)


def open_pane(url: str) -> None:
    subprocess.run(["/usr/bin/open", url], check=False)
