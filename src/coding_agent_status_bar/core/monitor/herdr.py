"""Read Herdr's desktop inventory without reading any terminal output."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

CLI = Path.home() / ".local/bin/herdr-app"
BUNDLE = "dev.herdr.app"
PRIORITY = ("blocked", "working", "done", "idle")


@dataclass(frozen=True)
class Pane:
    address: str
    space: str
    tab: str
    agent: str
    status: str

    @property
    def label(self) -> str:
        tab = "" if self.tab == "1" else f" / {self.tab}"
        return f"{self.space}{tab}  ·  {self.agent}  ·  {self.address}"


def parse_panes(data: dict) -> tuple[Pane, ...]:
    panes = {}
    for space in data["spaces"]:
        for tab in space["tabs"]:
            for row in tab["terminals"]:
                address = row.get("terminal")
                status = row.get("status")
                if not isinstance(address, str) or not address or status not in PRIORITY:
                    continue
                pane = Pane(address, space["name"], tab["name"], row.get("app") or "Agent", status)
                panes.setdefault(address, pane)
    return tuple(sorted(panes.values(), key=lambda p: PRIORITY.index(p.status)))


def request(*args: str) -> dict:
    result = subprocess.run(
        [str(CLI), *args], capture_output=True, timeout=2, check=True
    )
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or "error" in data:
        raise ValueError("Invalid Herdr reply")
    return data


def snapshot() -> tuple[Pane, ...] | None:
    try:
        return parse_panes(request("ls"))
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        return None


def focus(address: str) -> bool:
    try:
        return request("do", "pane.focus", "--terminal", address).get("ok") is True
    except (OSError, subprocess.SubprocessError, ValueError):
        return False


def summary(panes: tuple[Pane, ...] | None) -> tuple[str, str, bool]:
    if panes is None:
        return "Herdr offline", "terminal", False
    if not panes:
        return "No agents", "terminal", False
    counts = [sum(p.status == status for p in panes) for status in PRIORITY]
    blocked, working, done, idle = counts
    if blocked:
        active = f" · {working} working" if working else ""
        return f"{blocked} blocked{active}", "exclamationmark.circle", True
    if working:
        return f"{working} working", "terminal", False
    if done:
        return f"{done} done", "checkmark.circle", False
    return f"{idle} idle", "moon.zzz", False
