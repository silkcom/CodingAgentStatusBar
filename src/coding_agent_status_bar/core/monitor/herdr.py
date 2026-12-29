"""Read Herdr pane state and the model shown in local Codex status lines."""

import json
import re
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

CLI = Path.home() / ".local/bin/herdr-app"
HC = CLI.with_name("hc")
BUNDLE = "dev.herdr.app"
PRIORITY = ("blocked", "working", "done", "idle")


@dataclass(frozen=True)
class Pane:
    address: str
    space: str
    tab: str
    agent: str
    status: str
    model: str = ""

    @property
    def label(self) -> str:
        tab = "" if self.tab == "1" else f" / {self.tab}"
        suffix = f"  ·  {self.model}" if self.model else ""
        return f"{self.space}{tab}  ·  {self.agent}{suffix}"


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


# Match a status field, never a model mentioned in an answer or typed command.
MODEL = re.compile(
    r"(?:gpt-[a-z0-9._-]+|o[1-9][a-z0-9._-]*|codex-[a-z0-9._-]+)"
    r"(?: (?:none|minimal|low|medium|high|xhigh|max))?", re.IGNORECASE
)


def footer_model(screen: str) -> str:
    for line in reversed(screen.rstrip().rsplit("\n", 3)[-3:]):
        fields = [part.strip() for part in line.split("·")]
        if not any(re.fullmatch(r"(?:context|weekly) \d+% (?:used|left)", field, re.I)
                   for field in fields):
            continue
        return next((field for field in fields if MODEL.fullmatch(field)), "")
    return ""


def codex_model(address: str) -> str:
    # Never initiate a remote read. No scrollback, screen caching or logging.
    if not re.fullmatch(r"t[a-z0-9]+", address):
        return ""
    try:
        result = subprocess.run(
            [str(HC), "read", address, "--lines", "0", "--json"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=0.4, check=True,
        )
        data = json.loads(result.stdout)
        if isinstance(data, dict) and isinstance(data.get("text"), str):
            return footer_model(data["text"])
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return ""


def snapshot() -> tuple[Pane, ...] | None:
    try:
        panes = parse_panes(request("ls"))
        return tuple(
            replace(p, model=codex_model(p.address)) if p.agent.lower() == "codex" else p
            for p in panes
        )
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
