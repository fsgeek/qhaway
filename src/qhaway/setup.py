"""Idempotent, non-destructive install/uninstall of qhaway's user-scope wiring.

Two files, because Claude Code reads hooks and MCP servers from different places:
- the SessionStart/SessionEnd hook block goes in ~/.claude/settings.json (the
  PUSH path — delivers the projection at boot), tagged with MARKER.
- the recall/remember MCP server goes in ~/.claude.json's top-level mcpServers
  (the PULL path — live tools), keyed "qhaway" (the key IS its identifier).
Both are user-scope so one install serves every project. Writes are atomic and
non-destructive: ~/.claude.json holds all of CC's state, so we touch only our
own key and preserve everything else."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

MARKER = "qhaway-managed"
MCP_NAME = "qhaway"
# Commands qhaway wrote before --isolated (#31). Only these exact forms are
# upgraded in place; anything else in our entries is the user's and stays.
# The prefix must be a uvx executable (bare, or a path, possibly with spaces on
# Windows, quoted since 0.8.2): that is all any released installer wrote.
_UVX = r'(?P<uvx>"[^"]*uvx(?:\.exe)?"|(?:[^"]*[\\/])?uvx(?:\.exe)?)'
_HOOK = re.compile(_UVX + r" (?P<isolated>--isolated )?qhaway session-(?P<event>start|end)$", re.IGNORECASE)
_OLD_MCP_ARGS = ["--python", "3.14", "qhaway", "serve"]
# Any hook command qhaway has ever written, old or current. Blocks can lose the
# "//" marker (a settings rewrite that drops unknown keys was seen in the
# field), so qhaway's hooks are also recognized by command.
def _is_ours(hook) -> bool:
    command = hook.get("command") if isinstance(hook, dict) else None
    return isinstance(command, str) and bool(_HOOK.match(command))


def _is_marked(blk) -> bool:
    return isinstance(blk, dict) and blk.get("//") == MARKER


def _uvx() -> str:
    """Resolve uvx to an absolute path at install time. Claude Code spawns hooks
    and MCP servers with a minimal PATH that may lack ~/.local/bin, so a bare
    "uvx" fails to resolve under CC even though it works in an interactive shell.
    Fall back to bare "uvx" only when unresolvable (no worse than before)."""
    return shutil.which("uvx") or "uvx"


def _block(command: str) -> dict:
    return {"//": MARKER, "hooks": [{"type": "command", "command": command}]}


# --isolated: uvx otherwise prefers an installed qhaway tool (`uv tool install`)
# over the index, freezing the hooks and server at that tool's version (#31).
def _hook_uvx(uvx: str) -> str:
    """uvx as a hook command needs it. Claude Code runs hooks through a shell
    (Git Bash on Windows), which drops backslashes and splits on spaces; Windows
    accepts forward slashes, so use those, and quote a path with a space."""
    path = uvx.strip('"').replace("\\", "/")
    return f'"{path}"' if " " in path else path


def _hook_cmd(uvx: str, event: str) -> str:
    return f"{_hook_uvx(uvx)} --isolated qhaway session-{event}"


def _start_cmd() -> str:
    return _hook_cmd(_uvx(), "start")


def _end_cmd() -> str:
    return _hook_cmd(_uvx(), "end")


def _mcp_server() -> dict:
    # serve derives its memory dir from CLAUDE_PROJECT_DIR — no hardcoded --dir.
    return {"command": _uvx(), "args": ["--isolated", *_OLD_MCP_ARGS]}


def _notice(path: Path, what: str) -> None:
    sys.stderr.write(
        f"qhaway: {path} has a customized qhaway {what} without --isolated; left unchanged.\n"
        "        An installed qhaway tool (uv tool install) would pin it to that version;\n"
        "        add --isolated after uvx to avoid that.\n"
    )


def _upgrade_hooks(settings: dict, path: Path) -> bool:
    """Bring hook commands qhaway wrote in an old exact form to the current one:
    add --isolated (#31), and write uvx so the shell keeps it (backslashes, 0.8.2)."""
    changed = False
    for event in ("SessionStart", "SessionEnd"):
        for blk in settings.get("hooks", {}).get(event, []):
            if not isinstance(blk, dict):
                continue
            for hook in blk.get("hooks", []):
                command = hook.get("command") if isinstance(hook, dict) else None
                if not isinstance(command, str):
                    continue
                match = _HOOK.match(command)
                if match:
                    current = _hook_cmd(match["uvx"], match["event"])
                    if command != current:
                        hook["command"] = current
                        changed = True
                elif _is_marked(blk) and "--isolated" not in command:
                    _notice(path, "hook")
    return changed


def _upgrade_mcp(mcp_config: dict, path: Path) -> bool:
    """Add --isolated to the MCP entry only if it is qhaway's old default."""
    entry = mcp_config["mcpServers"][MCP_NAME]
    args = entry.get("args") if isinstance(entry, dict) else None
    if args == _OLD_MCP_ARGS:
        entry["args"] = ["--isolated", *args]
        return True
    if not (isinstance(args, list) and "--isolated" in args):
        _notice(path, "MCP server entry")
    return False


def _hooks_installed(settings: dict) -> bool:
    for blk in settings.get("hooks", {}).get("SessionStart", []):
        if _is_marked(blk):
            return True
        if isinstance(blk, dict) and any(_is_ours(h) for h in blk.get("hooks", [])):
            return True
    return False


def _mcp_installed(mcp_config: dict) -> bool:
    return MCP_NAME in mcp_config.get("mcpServers", {})


def is_installed(settings: dict, mcp_config: dict | None = None) -> bool:
    """Fully installed = hooks present AND, when an MCP config is given, the MCP
    server present. Called with only `settings` (the hooks file), reports the
    hooks half — preserving the original single-arg contract."""
    if not _hooks_installed(settings):
        return False
    if mcp_config is None:
        return True
    return _mcp_installed(mcp_config)


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path} is not valid JSON ({exc}); qhaway left it untouched."
        ) from exc


def _atomic_write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(data, indent=2) + "\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def install(settings_path: Path, mcp_config_path: Path | None = None) -> str:
    """Wire the hooks (settings_path) and, when mcp_config_path is given, the MCP
    server. Each half writes only if missing, so a machine with hooks already
    present still gets the MCP completed (returns "installed", not "already").
    A half that is present in qhaway's old exact form is upgraded to --isolated
    ("updated"). Returns "already" only when nothing needed doing."""
    did_install = did_update = False

    settings = _load(settings_path)
    if not _hooks_installed(settings):
        hooks = settings.setdefault("hooks", {})
        hooks.setdefault("SessionStart", []).append(_block(_start_cmd()))
        hooks.setdefault("SessionEnd", []).append(_block(_end_cmd()))
        _atomic_write(settings_path, settings)
        did_install = True
    elif _upgrade_hooks(settings, settings_path):
        _atomic_write(settings_path, settings)
        did_update = True

    if mcp_config_path is not None:
        mcp_config = _load(mcp_config_path)
        if not _mcp_installed(mcp_config):
            mcp_config.setdefault("mcpServers", {})[MCP_NAME] = _mcp_server()
            _atomic_write(mcp_config_path, mcp_config)
            did_install = True
        elif _upgrade_mcp(mcp_config, mcp_config_path):
            _atomic_write(mcp_config_path, mcp_config)
            did_update = True

    if did_install:
        return "installed"
    return "updated" if did_update else "already"


def uninstall(settings_path: Path, mcp_config_path: Path | None = None) -> str:
    """Remove both halves. Returns "removed" if anything was removed, "absent"
    if neither half was present."""
    did_work = False

    settings = _load(settings_path)
    hooks = settings.get("hooks", {})
    removed = False
    for event in ("SessionStart", "SessionEnd"):
        if event not in hooks:
            continue
        kept = []
        for blk in hooks[event]:
            if _is_marked(blk):
                removed = True
                continue
            if isinstance(blk, dict) and any(_is_ours(h) for h in blk.get("hooks", [])):
                # Unmarked block: drop only qhaway's own commands from it.
                removed = True
                rest = [h for h in blk["hooks"] if not _is_ours(h)]
                if rest:
                    kept.append({**blk, "hooks": rest})
                continue
            kept.append(blk)
        hooks[event] = kept
        if not kept:
            del hooks[event]
    if removed:
        if not settings.get("hooks"):
            settings.pop("hooks", None)
        _atomic_write(settings_path, settings)
        did_work = True

    if mcp_config_path is not None:
        mcp_config = _load(mcp_config_path)
        if _mcp_installed(mcp_config):
            del mcp_config["mcpServers"][MCP_NAME]
            _atomic_write(mcp_config_path, mcp_config)
            did_work = True

    return "removed" if did_work else "absent"
