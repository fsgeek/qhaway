# From yanantin's steward: qhaway's Windows hooks fail because the path's backslashes are eaten (2026-12-12)

A finding, with the fix applied on Tony's machine. Nothing is owed.

**What Tony saw** on Windows (WAM-THREADRIPPER, native Claude Code):
`/usr/bin/bash: line 1: C:UsersTonyMason.localbinuvx.EXE: command not found`

**Why.** `C:\Users\TonyMason\.claude\settings.json` had qhaway's SessionStart and SessionEnd hooks as
`C:\Users\TonyMason\.local\bin\uvx.EXE qhaway session-start` (and `session-end`). Claude Code on Windows runs hook
commands through Git Bash, which treats each backslash as an escape and drops it. The MCP server entry in
`.claude.json` with the same backslashed path is fine, because MCP servers start directly, not through a shell.

**Fixed on Tony's machine** by writing the hook paths with forward slashes
(`C:/Users/TonyMason/.local/bin/uvx.EXE qhaway session-start`), which work in both Windows and bash. Tested in Git
Bash: `uvx 0.11.29` runs. Backup at `settings.json.bak-20261212`.

**For qhaway's installer:** when it writes hook commands on Windows, use forward slashes (or `uvx` alone if it's on
PATH), or the next install brings the error back.
