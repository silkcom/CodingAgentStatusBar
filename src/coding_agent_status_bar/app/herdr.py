"""Herdr-only installation. Use the existing menu bar, timer and native icons."""

from functools import partial

import rumps

from ..core import login_item
from ..core.apps import own_app_path
from ..core.monitor import herdr
from ..core.monitor.hooks import app_running
from ..ui.menu import forget, section_header, set_menu_symbol, truncate_with_tooltip
from ..utils.logger import info
from .core import StatusBarApp

SYMBOLS = {
    "blocked": "exclamationmark.circle",
    "working": "terminal",
    "done": "checkmark.circle",
    "idle": "moon.zzz",
}


class HerdrStatusBar(StatusBarApp):
    def _build_static_menu(self):
        self._panes = None
        self._session_items = []
        self._show = rumps.MenuItem("Show Herdr", callback=self._show_herdr)
        self._refresh_item = rumps.MenuItem("Refresh", callback=self._on_refresh)
        self._login = rumps.MenuItem("Open at Login", callback=self._toggle_login)
        self._quit_item = rumps.MenuItem("Quit", callback=rumps.quit_application, key="q")
        self._path = own_app_path()
        if self._path:
            self._login.state = login_item.login_state(self._path) == login_item.ON
        set_menu_symbol(self._show, "macwindow")
        set_menu_symbol(self._refresh_item, "arrow.clockwise")
        self.menu = [self._show, self._quit_item]

    def _toggle_login(self, item):
        if self._path:
            login_item.set_login_item(not item.state, self._path)
            item.state = login_item.login_state(self._path) == login_item.ON

    def _show_herdr(self, _):
        if not self._open("-b", herdr.BUNDLE):
            self._tell("Couldn’t open Herdr", "Check that Herdr is installed.")

    def _focus(self, address, sender):
        ok = herdr.focus(address)
        self._show_herdr(sender)
        self._wake.set()
        if not ok:
            self._tell("Couldn’t select the terminal", "The pane may have closed. Refresh and retry.")

    def _run_monitor_loop(self):
        first = True
        while self._running:
            refresh = self._wake.is_set()
            self._wake.clear()
            panes = herdr.snapshot()
            with self._state_lock:
                changed = panes != self._panes
                self._panes = panes
            if first or changed or refresh:
                first = False
                self._needs_refresh = True
                info(f"Herdr status: {herdr.summary(panes)[0]} ({len(panes or ())} agents)")
            self._wake.wait(self.POLL_INTERVAL)

    def _check_installed(self):
        # No hook-based applications to discover in this mode.
        pass

    def _build_menu(self):
        with self._state_lock:
            panes = self._panes
        self._displayed = panes
        self.menu.clear()
        forget(self._session_items)
        rows = []
        self.menu.add(self._show)
        self.menu.add(None)
        if panes is None:
            message = "Herdr unavailable" if app_running(herdr.BUNDLE) else "Herdr is closed"
            rows.append(rumps.MenuItem(message))
        elif not panes:
            rows.append(rumps.MenuItem("No agent panes in Herdr"))
        for status in herdr.PRIORITY:
            group = [p for p in panes or () if p.status == status]
            if not group:
                continue
            rows.append(section_header(f"{status.title()}  ·  {len(group)}"))
            for pane in group:
                item = truncate_with_tooltip(
                    pane.label, 72, callback=partial(self._focus, pane.address)
                )
                set_menu_symbol(item, SYMBOLS[status], attention=status == "blocked")
                rows.append(item)
        self._session_items = rows
        # Multiple panes can now share both the project and the model.
        for index, item in enumerate(rows):
            self.menu[f"herdr-row-{index}"] = item
        self.menu.add(None)
        self.menu.add(self._refresh_item)
        if self._path:
            self.menu.add(self._login)
        self.menu.add(self._quit_item)

    def _update_title(self):
        self._set_title(*herdr.summary(self._displayed))
