#!/bin/sh
# Probe each newly installed Claude Code version's MEMORY.md caps on this
# machine (the cloud watch can't: auto-memory is off there). Run hourly by the
# qhaway-cc-probe systemd user timer. Quiet when the caps match; comments on
# the "qhaway watch log" issue (#91) only when they differ or can't be measured.
# Each version is probed once; its result goes to the log beside the state file.
set -u
repo=$(cd "$(dirname "$0")/.." && pwd)
state_dir=${XDG_STATE_HOME:-$HOME/.local/state}/qhaway
done_file=$state_dir/cc-probed
log=$state_dir/cc-probe.log
mkdir -p "$state_dir"
touch "$done_file"

for dir in "$HOME"/.local/share/claude/versions/*; do
    [ -f "$dir" ] || continue
    v=$(basename "$dir")
    grep -qxF "$v" "$done_file" && continue
    out=$(/usr/bin/python3 "$repo/scripts/check_cc_limits.py" --probe "$dir" 2>&1)
    rc=$?
    if [ "$rc" -ne 0 ]; then  # once again first: 2.1.345 measured 1 line on 12-10, then 200 on rerun
        printf '%s %s exit %s (retrying): %s\n' "$(date -u +%FT%TZ)" "$v" "$rc" "$out" >> "$log"
        out=$(/usr/bin/python3 "$repo/scripts/check_cc_limits.py" --probe "$dir" 2>&1)
        rc=$?
    fi
    printf '%s %s exit %s: %s\n' "$(date -u +%FT%TZ)" "$v" "$rc" "$out" >> "$log"
    if [ "$rc" -ne 0 ]; then
        body=$(printf '**Maintainer: Claude Code %s probe on the steward'"'"'s machine exited %s on %s** (qhaway-cc-probe timer). A steward should look.\n\n```\n%s\n```' \
            "$v" "$rc" "$(date -u +%F)" "$out")
        "${QHAWAY_GH:-/usr/bin/gh}" issue comment 91 -R fsgeek/qhaway --body "$body" >> "$log" 2>&1 || continue
    fi
    echo "$v" >> "$done_file"
done
