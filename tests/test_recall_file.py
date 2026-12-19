"""recall(file=...) returns one memory's full text.

Asked twice, independently: Codex during the 09-30 pilot ("Codex needs
filesystem access to read those files, or qhaway needs an exact-memory read")
and QuantumOS's steward on 12-19 ("Let qhaway return a memory's full text").
recall's index stays an index; a named file comes back whole, size first, and
only if it is one of the store's topic files.
"""
from __future__ import annotations

import asyncio
from pathlib import Path

from qhaway import server

TEXT = "---\nname: arango-port\ntype: project\ndescription: which port\n---\nArango listens on 8642.\n"


def _store(tmp_path: Path) -> Path:
    (tmp_path / "arango-port.md").write_text(TEXT, encoding="utf-8")
    server.initialize_server(str(tmp_path))
    return tmp_path


def test_named_file_comes_back_whole_with_its_size_first(tmp_path):
    root = _store(tmp_path)
    for name in ("arango-port.md", "arango-port"):
        text = server.recall(memory_dir=str(root), file=name)
        first, rest = text.split("\n", 1)
        assert first == f"arango-port.md, {len(TEXT.encode('utf-8')):,} bytes, full text."
        assert rest == TEXT


def test_the_mcp_tool_takes_file(tmp_path):
    root = _store(tmp_path)
    mcp = server.build_server(str(root))
    result = asyncio.run(mcp.call_tool("recall", {"file": "arango-port.md"}))
    assert "Arango listens on 8642." in result.content[0].text


def test_only_topic_files_are_served(tmp_path):
    root = _store(tmp_path)
    (tmp_path.parent / "secret.md").write_text("---\nname: s\n---\nsecret\n", encoding="utf-8")
    (root / "MEMORY.preinstall.md").write_text("old index\n", encoding="utf-8")
    for name in ("../secret.md", str(tmp_path.parent / "secret.md"), "MEMORY.md",
                 "MEMORY.preinstall.md", "missing.md"):
        text = server.recall(memory_dir=str(root), file=name)
        assert "secret" not in text.split("\n", 1)[-1] and "old index" not in text
        assert text.startswith(f"No memory file named {name!r}")
        assert 'recall(query="...")' in text


def test_the_index_is_unchanged_without_file(tmp_path):
    root = _store(tmp_path)
    text = server.recall(memory_dir=str(root))
    assert "arango-port" in text
    assert "Arango listens on 8642." not in text  # the index never carries bodies
