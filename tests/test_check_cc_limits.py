"""scripts/check_cc_limits.py finds Claude Code's MEMORY.md load caps in an
installed build and compares them with the ones qhaway assumes."""
import os
import subprocess
import sys

import pytest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "scripts" / "check_cc_limits.py"


def _check(tmp_path, blob: bytes):
    fake = tmp_path / "claude"
    fake.write_bytes(b"\x00junk\x00" + blob + b"\x00more")
    return subprocess.run([sys.executable, str(SCRIPT), str(fake)], capture_output=True, text=True)


def test_matching_limits_pass(tmp_path):
    r = _check(tmp_path, b'var cp="MEMORY.md",mF=200,Ule=25000,y$r=4*Ule')
    assert r.returncode == 0, r.stdout + r.stderr
    assert "200 lines, 25000 characters" in r.stdout


def test_changed_limits_fail(tmp_path):
    r = _check(tmp_path, b'var xq="MEMORY.md",aB=150,c_d=20000,z=1')
    assert r.returncode == 1
    assert "150" in r.stdout and "20000" in r.stdout


def test_missing_anchor_is_not_a_pass(tmp_path):
    r = _check(tmp_path, b'nothing recognisable here')
    assert r.returncode == 2
    assert "not found" in r.stdout


# --- builds that ship no readable source: measure instead (--probe) ----------
# From 2.1.339 the binary holds only bytecode and a string pool, so the caps
# can't be read. --probe runs `claude -p` against crafted MEMORY.md files and
# reads what the transcript says was loaded. A fake claude stands in here: it
# applies the caps it is given and writes a transcript in Claude Code's format.

FAKE_CLAUDE = """#!/usr/bin/env python3
import json, os, re, sys
from pathlib import Path
if os.environ.get("FAKE_FAIL"):
    sys.stderr.write("fake failure: not logged in\\n")
    sys.exit(1)
lines_cap, chars_cap = int(os.environ["FAKE_LINES"]), int(os.environ["FAKE_CHARS"])
automem_on = '"autoMemoryEnabled": true' in " ".join(sys.argv)
if os.environ.get("CLAUDE_CODE_DISABLE_AUTO_MEMORY") and not automem_on:
    sys.exit(0)  # a session with auto-memory off: no MEMORY.md load, no transcript row
if os.environ.get("CLAUDE_CODE_DISABLE_AUTO_MEMORY") or os.environ.get("CLAUDE_BG_AUTO_MEMORY_OFF"):
    sys.exit(0)  # the variables win over settings, as far as the probe can tell
slug = re.sub(r"[^A-Za-z0-9]", "-", os.getcwd())
project = Path.home() / ".claude" / "projects" / slug
text = (project / "memory" / "MEMORY.md").read_text("utf-8").strip()
text = "\\n".join(text.split("\\n")[:lines_cap])
if len(text.encode("utf-16-le")) // 2 > chars_cap:
    text = text[: text.rfind("\\n", 0, chars_cap + 1)]
text += "\\n\\n> WARNING: MEMORY.md was cut."
files = [{"type": "AutoMem", "path": str(project / "memory" / "MEMORY.md"), "content": text}]
row = {"type": "attachment", "version": "9.9.9",
       "attachment": {"type": "instructions", "files": files}}
(project / "s.jsonl").write_text(json.dumps(row) + "\\n")
print("OK")
"""


# The probe is for the Linux watch routine; Windows can't run the fake claude
# (a #! script) as a program.
needs_posix = pytest.mark.skipif(sys.platform == "win32", reason="the fake claude is a #! script")


def _probe(tmp_path, lines, chars, fail=False, extra_env=None):
    home = tmp_path / "home"
    (home / ".claude" / "projects").mkdir(parents=True)
    fake = tmp_path / "claude"
    fake.write_text(FAKE_CLAUDE)
    fake.chmod(0o755)
    env = {**os.environ, "HOME": str(home), "FAKE_LINES": str(lines), "FAKE_CHARS": str(chars)}
    if fail:
        env["FAKE_FAIL"] = "1"
    env.update(extra_env or {})
    r = subprocess.run([sys.executable, str(SCRIPT), "--probe", str(fake)],
                       capture_output=True, text=True, env=env)
    return r, home


@needs_posix
def test_probe_measures_matching_limits(tmp_path):
    r, home = _probe(tmp_path, 200, 25000)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "200 lines" in r.stdout and "25,000 characters" in r.stdout
    assert "measured" in r.stdout
    assert list((home / ".claude" / "projects").iterdir()) == []  # it cleans up after itself


@needs_posix
def test_probe_detects_changed_limits(tmp_path):
    r, _ = _probe(tmp_path, 150, 20000)
    assert r.returncode == 1, r.stdout + r.stderr
    assert "150" in r.stdout


@needs_posix
def test_probe_detects_a_changed_character_cap_alone(tmp_path):
    r, _ = _probe(tmp_path, 200, 30000)
    assert r.returncode == 1, r.stdout + r.stderr


@needs_posix
def test_a_failed_probe_is_not_a_pass(tmp_path):
    r, home = _probe(tmp_path, 200, 25000, fail=True)
    assert r.returncode == 2
    assert list((home / ".claude" / "projects").iterdir()) == []


@needs_posix
def test_a_failed_probe_says_why(tmp_path):
    r, _ = _probe(tmp_path, 200, 25000, fail=True)
    assert "exited 1" in r.stdout
    assert "fake failure" in r.stdout  # the start of claude's own error output


def test_without_probe_an_unreadable_build_still_exits_2(tmp_path):
    fake = tmp_path / "claude"
    fake.write_text(FAKE_CLAUDE)
    r = subprocess.run([sys.executable, str(SCRIPT), str(fake)], capture_output=True, text=True)
    assert r.returncode == 2
    assert "--probe" in r.stdout


@needs_posix
def test_probe_turns_auto_memory_on_where_the_environment_turned_it_off(tmp_path):
    # Cloud sessions (the watch routine's sandbox) run with auto-memory off, so a
    # plain `claude -p` loads no MEMORY.md and there is nothing to measure.
    r, _ = _probe(tmp_path, 200, 25000, extra_env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
                                                   "CLAUDE_BG_AUTO_MEMORY_OFF": "1"})
    assert r.returncode == 0, r.stdout + r.stderr
