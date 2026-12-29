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
    assert panes[0].label == "abc / review  ·  codex"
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


def test_codex_footer_only():
    footer = "  Context 45% used · weekly 80% left · Ready · GPT-6.1-Sol low · Standard"
    assert herdr.footer_model("GPT-6.3-Astra high\n" + footer + "\n  ← for agents") == "GPT-6.1-Sol low"
    assert herdr.footer_model(footer + "\nother\nlines\nhere") == ""
    assert herdr.footer_model("Please use GPT-6.1-Sol low") == ""
    assert herdr.footer_model("Context 42% used · private text") == ""


def test_model_tracks_pane_and_omits_unknowns():
    rows = [
        {"terminal": addr, "app": name, "status": "idle"}
        for addr, name in [("t2", "codex"), ("t3", "codex"), ("t4", "claude"), ("box/t5", "codex")]
    ]
    data = {"spaces": [{"name": "test", "tabs": [{"name": "1", "terminals": rows}]}]}
    result = subprocess.CompletedProcess([], 0, '{"text":"Context 4% used · GPT-6.3-Astra xhigh"}')
    with patch.object(herdr, "request", return_value=data), patch.object(
        subprocess, "run", side_effect=[result, OSError()]
    ) as run:
        panes = herdr.snapshot()
    assert run.call_count == 2
    assert run.call_args_list[0].args[0][1:] == ["read", "t2", "--lines", "0", "--json"]
    assert panes[0].label == "test  ·  codex  ·  GPT-6.3-Astra xhigh"
    assert [p.model for p in panes[1:]] == ["", "", ""]
    assert panes[1].label == "test  ·  codex"
