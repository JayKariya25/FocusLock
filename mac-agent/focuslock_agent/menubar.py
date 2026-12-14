"""rumps menu bar UI. Runs on the main thread; the agent's loops run in worker threads."""

import logging

import rumps
from AppKit import NSApplication, NSApplicationActivationPolicyAccessory

from focuslock_agent import permissions
from focuslock_agent.agent import Agent
from focuslock_agent.api import ApiError, Unavailable
from focuslock_agent.view import build_view

log = logging.getLogger(__name__)
INFO_SLOTS = 8


class AgentMenuApp(rumps.App):
    def __init__(self, agent: Agent, device_name: str) -> None:
        super().__init__("FocusLock Agent", title="FocusLock …", quit_button=None)
        NSApplication.sharedApplication().setActivationPolicy_(
            NSApplicationActivationPolicyAccessory)  # menu bar only, no Dock icon
        self.agent = agent
        self.device_name = device_name
        self.info = [rumps.MenuItem(f"info-{i}") for i in range(INFO_SLOTS)]  # no callback → greyed
        self.pause_item = rumps.MenuItem("Pause tracking", callback=self.toggle_pause)
        self.menu = [
            *self.info,
            None,
            self.pause_item,
            rumps.MenuItem("Pair this Mac…", callback=self.pair_dialog),
            rumps.MenuItem("Check permissions…", callback=self.permissions_dialog),
            None,
            rumps.MenuItem("Quit FocusLock Agent", callback=self.quit),
        ]
        self._first_run = rumps.Timer(self._on_first_run, 1)
        self._first_run.start()
        self._refresh_timer = rumps.Timer(self.refresh, 2)
        self._refresh_timer.start()

    def refresh(self, _=None) -> None:
        view = build_view(self.agent.snapshot())
        self.title = view.title
        for i, item in enumerate(self.info):
            text = view.lines[i] if i < len(view.lines) else ""
            item.title = text or " "
            item._menuitem.setHidden_(not text)
        self.pause_item.title = "Resume tracking" if self.agent.paused else "Pause tracking"

    def _on_first_run(self, timer) -> None:
        timer.stop()
        checks = permissions.run_checks(request=True)
        if any(c.ok is False for c in checks):
            self.permissions_dialog(checks=checks)
        if not self.agent.cfg.paired:
            self.pair_dialog()

    def toggle_pause(self, _) -> None:
        self.agent.set_paused(not self.agent.paused)
        self.refresh()

    def pair_dialog(self, _=None) -> None:
        server = rumps.Window(
            "Backend URL (the same server the dashboard uses):",
            "Pair this Mac", default_text=self.agent.cfg.server_url,
            ok="Next", cancel="Cancel", dimensions=(320, 24)).run()
        if server.clicked != 1 or not server.text.strip():
            return
        code = rumps.Window(
            "On the dashboard: Devices → Pair a Mac. Enter the 8-character code:",
            "Pair this Mac", default_text="", ok="Pair", cancel="Cancel",
            dimensions=(320, 24)).run()
        if code.clicked != 1 or not code.text.strip():
            return
        try:
            result = self.agent.pair(server.text.strip(), code.text, self.device_name)
        except (ApiError, Unavailable) as exc:
            rumps.alert("Pairing failed", getattr(exc, "message", str(exc)))
            return
        rumps.alert("Paired", f"This Mac is paired as “{result['device']['name']}”.")
        self.refresh()

    def permissions_dialog(self, _=None, checks=None) -> None:
        checks = checks or permissions.run_checks(request=True)
        failing = next((c for c in checks if c.ok is False and c.pane), None)
        text = permissions.format_checks(checks) + (
            "\n\nAfter changing a permission, quit and reopen FocusLock Agent." if failing else "")
        clicked = rumps.alert("FocusLock permissions", text, ok="OK",
                              other="Open System Settings" if failing else None)
        if failing and clicked == -1:
            permissions.open_pane(failing.pane)

    def quit(self, _) -> None:
        log.info("Quit from menu")
        self.agent.stop()
        rumps.quit_application()
