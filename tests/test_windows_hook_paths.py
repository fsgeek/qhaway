"""Hook commands survive the shell Claude Code runs them in.

On Windows, Claude Code runs hook commands through Git Bash, which reads each
backslash as an escape and drops it: `C:\\Users\\T\\.local\\bin\\uvx.EXE` became
`C:UsersT.localbinuvx.EXE: command not found` on 2026-12-12 (yanantin's note,
docs/requests/2026-12-12-from-yanantin-windows-hook-paths.md). So hook commands
carry uvx with forward slashes, quoted when the path has a space; the MCP entry
is spawned without a shell and keeps the native path. shlex.split splits a
command the way bash does, so it stands in for Git Bash here.
"""
import json
import shlex
from pathlib import Path

import pytest

from qhaway import setup

WIN = r"C:\Users\John Smith\.local\bin\uvx.EXE"
WIN_NOSPACE = r"C:\Users\TonyMason\.local\bin\uvx.EXE"


def _read(p):
    return json.loads(Path(p).read_text())


def _hook(settings, event="SessionStart"):
    return settings["hooks"][event][0]["hooks"][0]["command"]


def _settings(command_start, command_end, marked=True):
    def blk(c):
        b: dict = {"hooks": [{"type": "command", "command": c}]}
        if marked:
            b["//"] = setup.MARKER
        return b
    return {"hooks": {"SessionStart": [blk(command_start)], "SessionEnd": [blk(command_end)]}}


@pytest.mark.parametrize("uvx", [WIN, WIN_NOSPACE])
def test_fresh_install_hooks_survive_bash_and_mcp_keeps_the_native_path(tmp_path, monkeypatch, uvx):
    monkeypatch.setattr(setup.shutil, "which", lambda cmd: uvx)
    s, m = tmp_path / "settings.json", tmp_path / ".claude.json"

    setup.install(s, mcp_config_path=m)

    for event, verb in (("SessionStart", "session-start"), ("SessionEnd", "session-end")):
        assert shlex.split(_hook(_read(s), event)) == [
            uvx.replace("\\", "/"), "--isolated", "qhaway", verb]
    assert _read(m)["mcpServers"]["qhaway"]["command"] == uvx


@pytest.mark.parametrize("old", [
    f"{WIN_NOSPACE} qhaway session-start",            # before --isolated (0.7.0)
    f"{WIN_NOSPACE} --isolated qhaway session-start",  # 0.7.1 to 0.8.1
    f"{WIN} --isolated qhaway session-start",
])
def test_init_repairs_backslashed_hooks_it_wrote(tmp_path, monkeypatch, old):
    monkeypatch.setattr(setup.shutil, "which", lambda cmd: WIN_NOSPACE)
    s = tmp_path / "settings.json"
    uvx = old.split(" qhaway")[0].replace(" --isolated", "")
    s.write_text(json.dumps(_settings(old, old.replace("start", "end"))))

    assert setup.install(s) == "updated"

    assert shlex.split(_hook(_read(s))) == [uvx.replace("\\", "/"), "--isolated", "qhaway", "session-start"]
    assert shlex.split(_hook(_read(s), "SessionEnd"))[-1] == "session-end"


def test_repaired_hooks_are_recognized_and_left_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda cmd: WIN)
    s = tmp_path / "settings.json"
    setup.install(s)
    first = s.read_text()

    assert setup.install(s) == "already"
    assert s.read_text() == first
    # Recognized even without the marker, so uninstall finds them.
    unmarked = _settings(_hook(_read(s)), _hook(_read(s), "SessionEnd"), marked=False)
    assert setup.is_installed(unmarked)
    s.write_text(json.dumps(unmarked))
    assert setup.uninstall(s) == "removed"
    assert "qhaway" not in s.read_text()


def test_posix_hooks_are_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(setup.shutil, "which", lambda cmd: "/home/u/.local/bin/uvx")
    s = tmp_path / "settings.json"
    setup.install(s)
    assert _hook(_read(s)) == "/home/u/.local/bin/uvx --isolated qhaway session-start"
    assert setup.install(s) == "already"
