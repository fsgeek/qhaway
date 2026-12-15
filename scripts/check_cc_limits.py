"""Compare Claude Code's MEMORY.md load caps with the ones qhaway assumes.

Usage: python scripts/check_cc_limits.py [--probe] [path-to-claude-binary]

Up to 2.1.337 the build carries its source, and the caps sit in one block next
to the file name, e.g. `cp="MEMORY.md",mF=200,Ule=25000` (2.1.304); minified
names change between builds, so the pattern anchors on the string, not the
names. From 2.1.339 the build holds only bytecode and a string pool, so the caps
can't be read. With --probe they are measured instead: `claude -p` runs against
crafted MEMORY.md files, and the transcript says how much was loaded.

Exit 0 if the caps match qhaway's, 1 if they differ, 2 if they can't be found
or measured (check by hand).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Read qhaway's constants from the source text, not by importing qhaway.cli,
# so this runs on a bare Python (the cloud watch routine has no qhaway deps).
_CLI = (Path(__file__).resolve().parent.parent / "src" / "qhaway" / "cli.py").read_text("utf-8")
LOADER_LINES = int(re.search(r"^LOADER_LINES = ([\d_]+)$", _CLI, re.M).group(1).replace("_", ""))
LOADER_CHARS = int(re.search(r"^LOADER_CHARS = ([\d_]+)$", _CLI, re.M).group(1).replace("_", ""))

_BLOCK = re.compile(rb'"MEMORY\.md",[A-Za-z_$][\w$]*=(\d+),[A-Za-z_$][\w$]*=(\d+)')

# Short lines reach the line cap first; long ones, the character cap. The long
# lines carry em dashes, so a cap counted in bytes would cut visibly earlier.
_SHORT = ["# Memory"] + [f"- [S{i:03d}](s{i:03d}.md)" for i in range(1, 300)]
_LONG = ["# Memory"] + [f"- [L{i:03d}](l{i:03d}.md) " + "—" * 30 + "x" * 250 for i in range(1, 150)]


def _js_length(text):
    return len(text.encode("utf-16-le")) // 2


_SEEN = []  # what each probe session loaded, shown when the caps don't match


def _loaded_lines(claude, lines):
    """Run one headless session against MEMORY.md made of `lines`. Return (n, why):
    how many of them the transcript says were loaded, or None and the reason."""
    projects = Path.home() / ".claude" / "projects"
    workdir = Path(tempfile.mkdtemp(prefix="qhaway-cc-probe-")).resolve()
    store = projects / re.sub(r"[^A-Za-z0-9]", "-", str(workdir))
    try:
        (store / "memory").mkdir(parents=True)
        (store / "memory" / "MEMORY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        (store / "memory" / "probe.md").write_text(
            "---\nname: probe\ntype: project\ndescription: probe\n---\nprobe\n", encoding="utf-8")
        # No user settings (so no hooks, qhaway's included) and no MCP servers.
        # Auto-memory on: cloud sandboxes (the watch routine's) turn it off.
        env = {k: v for k, v in os.environ.items()
               if k not in ("CLAUDE_CODE_DISABLE_AUTO_MEMORY", "CLAUDE_BG_AUTO_MEMORY_OFF")}
        run = subprocess.run([str(claude), "-p", "Reply with just OK.", "--model", "haiku",
                              "--setting-sources", "project,local",
                              "--settings", '{"autoMemoryEnabled": true}',
                              "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}'],
                             cwd=workdir, env=env, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, timeout=300)
        if run.returncode != 0:
            said = " ".join((run.stderr or run.stdout).split())[:200]
            return None, f"claude -p exited {run.returncode}: {said}"
        transcripts = list(store.glob("*.jsonl"))
        if not transcripts:
            return None, "claude -p wrote no transcript for the probe project"
        for transcript in transcripts:
            for row in transcript.read_text("utf-8", "replace").splitlines():
                try:
                    attachment = json.loads(row).get("attachment") or {}
                except ValueError:
                    continue
                if attachment.get("type") != "instructions":
                    continue
                for entry in attachment.get("files", []):
                    if entry.get("type") == "AutoMem":
                        _SEEN.append(entry.get("content", ""))
                        seen = set(_SEEN[-1].splitlines())
                        return sum(1 for line in lines if line in seen), ""
        return None, "the transcript shows no MEMORY.md load (is auto-memory off here?)"
    except (OSError, subprocess.SubprocessError) as error:
        return None, f"claude -p could not run: {error}"
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
        if store.parent == projects and "qhaway-cc-probe-" in store.name:
            shutil.rmtree(store, ignore_errors=True)


def _probe(claude):
    """Measure ((lines, (low, high)), why): the line cap, and the range the
    character cap must lie in, low inclusive; or None and the reason."""
    by_lines, why = _loaded_lines(claude, _SHORT)
    if not by_lines:
        return None, why or "nothing of the probe index was loaded"
    by_chars, why = _loaded_lines(claude, _LONG)
    if not by_chars:
        return None, why or "nothing of the probe index was loaded"
    if by_chars >= len(_LONG):
        return None, f"all {len(_LONG)} long lines loaded: the character cap is above the probe"

    def newline(n):  # the index of the newline that ends line n
        return _js_length("\n".join(_LONG[:n]))

    if by_chars >= by_lines:  # the line cap cut the long probe: only a lower bound
        return (by_lines, (newline(by_chars), sys.maxsize)), ""
    # Claude Code keeps a line when its newline falls at or before the cap: the
    # last kept newline is at or before it, the first dropped one after it.
    return (by_lines, (newline(by_chars), newline(by_chars + 1))), ""


def main(argv):
    args = argv[1:]
    probe = "--probe" in args
    args = [a for a in args if a != "--probe"]
    target = Path(args[0]) if args else Path(shutil.which("claude") or "")
    if not target.is_file():
        print(f"no Claude Code binary at {target!s}")
        return 2
    match = _BLOCK.search(target.resolve().read_bytes())
    if match:
        lines, chars = int(match.group(1)), int(match.group(2))
        print(f"Claude Code ({target}): {lines} lines, {chars} characters")
        matches = (lines, chars) == (LOADER_LINES, LOADER_CHARS)
    elif not probe:
        print(f"MEMORY.md caps not found in {target}; check by hand, or rerun with --probe")
        return 2
    else:
        measured, why = _probe(target)
        if measured is None:
            print(f"MEMORY.md caps not found in {target}, and the --probe run couldn't measure "
                  f"them ({why}); check by hand")
            return 2
        lines, (low, high) = measured
        print(f"Claude Code ({target}), measured: {lines} lines, {low:,} to {high - 1:,} "
              f"characters (qhaway assumes {LOADER_CHARS:,} characters)")
        matches = lines == LOADER_LINES and low <= LOADER_CHARS < high
    if not matches:
        for content in _SEEN:  # a format change looks like a tiny cap; show which
            print(f"loaded {len(content.splitlines())} lines; first 3: {content.splitlines()[:3]!r}")
        print(f"qhaway assumes {LOADER_LINES} lines, {LOADER_CHARS} characters: update "
              "LOADER_LINES/LOADER_CHARS in src/qhaway/cli.py and the README")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
