import subprocess
from unittest.mock import patch

import pytest

from coding_agent_status_bar.core.monitor import herdr


def test_inventory_and_priority():
    rows = [
        {"terminal": "t1", "status": None},
        {"terminal": "t3", "app": "codex", "status": "idle"},
        {"terminal": "t4", "app": "claude", "status": "working"},
        {"terminal": "t5", "app": "codex", "status": "blocked"},
        {"terminal": "t6", "app": "codex", "status": "done"},
    ]
    tab = {"name": "review", "terminals": rows}
    panes = herdr.parse_panes({"spaces": [{"name": "abc", "tabs": [tab, tab]}]})
    assert [p.address for p in panes] == ["t5", "t4", "t6", "t3"]
    assert panes[0].label == "abc / review  ·  codex  ·  t5"
    assert herdr.summary(panes) == ("1 blocked · 1 working", "exclamationmark.circle", True)
    assert herdr.summary(panes[1:])[0] == "1 working"
    assert herdr.summary(panes[2:])[0] == "1 done"
    assert herdr.summary(panes[3:])[0] == "1 idle"
    assert herdr.summary(())[0] == "No agents"
    assert herdr.summary(None)[0] == "Herdr offline"


@pytest.mark.parametrize("failure", [OSError(), subprocess.TimeoutExpired("ls", 2), ValueError()])
def test_offline_recovers(failure):
    with patch.object(herdr, "request", side_effect=[failure, {"spaces": []}]):
        assert herdr.snapshot() is None
        assert herdr.snapshot() == ()


def test_focus_uses_terminal_id_only():
    with patch.object(herdr, "request", return_value={"ok": True}) as call:
        assert herdr.focus("t1f")
        call.assert_called_once_with("do", "pane.focus", "--terminal", "t1f")
    with patch.object(herdr, "request", side_effect=OSError()):
        assert not herdr.focus("gone")
