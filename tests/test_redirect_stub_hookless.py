"""The redirect stub doesn't strand a hookless session (#99).

Agent SDK sessions don't load user settings by default, so qhaway's
SessionStart hook and MCP server never run there, but Claude Code still loads
MEMORY.md: the stub. It used to say only "call recall()", a tool those sessions
don't have. It now says the topic files are the memory, and how to turn qhaway
on in the SDK. (Claude Code itself tells the session where the memory
directory is, so the stub doesn't repeat the path. Checked 2026-12-16 with a
hookless `claude -p` session, which found a memory with either stub.)
"""
from qhaway import reconcile


def _stub(tmp_path):
    d = tmp_path / "memory"
    d.mkdir()
    reconcile.reconcile(str(d))
    return (d / "MEMORY.md").read_text(encoding="utf-8")


def test_stub_still_points_hooked_sessions_at_recall(tmp_path):
    assert "call `recall()` first" in _stub(tmp_path)


def test_stub_tells_hookless_sessions_the_files_are_the_memory(tmp_path):
    stub = _stub(tmp_path)
    assert "No `recall()` tool?" in stub
    assert "`.md` files in this directory" in stub
    assert "setting_sources" in stub
