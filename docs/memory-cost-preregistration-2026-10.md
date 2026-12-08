# Pre-registered expectations: what memory costs a session, before and after qhaway (#76, design A)

Written 2026-10-27, before any of the data below has been extracted or seen.
The commit that adds this file is the timestamp. The analysis is
`scripts/memory_cost_report.py`, committed with this file. Its definitions are
part of the registration, and changing them after the data arrives needs a new,
dated registration.

Why: one user reported that sharing a qhaway store between Claude Code and
Codex roughly halved their API cost (#76). This design can't test that claim.
It tests the mechanism qhaway's README describes: that getting a memory back
when it's needed costs less than carrying everything, or than hunting for it
through the files. It measures bytes of memory entering a session's context,
not dollars or total tokens.

## Data

- **Source:** khipumaq's `raw` collection, the Claude Code transcripts kept
  verbatim on every host it covers. khipumaq runs the extraction (plaza seq
  148, 187), and only per-session numbers leave it, never message text.
- **Unit:** one transcript file with `isSidechain` false (a main session).
  Subagent transcripts are extracted with their parent's id and excluded from
  every prediction below.
- **Rows:** one JSON object per session, in the fields read by
  `scripts/memory_cost_report.py`:
  `session_id, parent_session_id, host, project, model, version, start, end,
  input, cache_read, cache_write_1h, cache_write_5m, output, thinking,
  qhaway_hook, instructions_logged, carry_native, carry_hook, read_bytes,
  recall_bytes`.
- **Exposure:** `qhaway_hook` is true when the transcript contains a
  `SessionStart` hook attachment (`hook_success`) whose `command` contains
  `qhaway` and whose `exitCode` is 0. The exposure is decided by the hook
  having run, not by the session's date.
- **Carry** (memory loaded at session start): `carry_native` is the UTF-8 byte
  length of the `content` of each `instructions` attachment's file entries of
  type `AutoMem` (Claude Code's own MEMORY.md load). `carry_hook` is the UTF-8
  byte length of the qhaway hook's `content`. `instructions_logged` records
  whether the transcript has any `instructions` attachment at all. Where it
  has none, the native load can't be seen, and `carry_native` is null, not 0.
- **Retrieval** (memory fetched during the session): `read_bytes` is the byte
  length of tool results from `Read` calls, or from `Bash` calls whose command
  contains the path, for any path containing `/memory/`.
  `recall_bytes` is the byte length of tool results from tools whose name ends
  in `__recall` and belongs to qhaway (`mcp__qhaway__recall` or
  `mcp__plugin_qhaway_qhaway__recall`). Retrieval is `R = read_bytes +
  recall_bytes`.
- **In scope:** sessions in projects that have memory, meaning sessions where
  `carry_native > 0`, `carry_hook > 0`, or `R > 0`. A session in a project
  with no memory says nothing about this mechanism.
- **Arms:** exposed (`qhaway_hook` true) and unexposed (false).
- **When to evaluate:** once, when khipumaq delivers the extraction. No partial
  look by anyone beforehand. Report n for every result.

## Predictions

| # | Prediction | Threshold | Reasoning |
|---|---|---|---|
| Q1 | Exposed sessions retrieve more often. | share of sessions with R > 0: exposed ≥ unexposed | qhaway's footer says what was left out and names the call that gets it, so a gap is visible. Without qhaway, a cut index fails without telling the reader what's missing. |
| Q2 | When a session retrieves, it costs less. | among sessions with R > 0, median R exposed ≤ 0.5 × median R unexposed | A recall returns index lines, a few hundred bytes each. Hunting reads whole files: one store's single-topic hunt read 43–46 KB (README). |
| Q3 | Carry fits the caps. | 100% of exposed sessions with `instructions_logged` have carry_native + carry_hook ≤ 35,000 bytes | MEMORY.md is regenerated within 25,000 bytes, and the hook is capped at 10,000 bytes (#47). A miss is a bug. |
| Q4 | Total memory cost is lower. | median (carry_native + carry_hook + R) exposed < unexposed, over sessions with `instructions_logged` in both arms | This is the claim itself: carrying less and fetching cheaply beats carrying (or hunting for) everything. |

If either arm has fewer than 20 sessions for a prediction, that prediction
is reported as "not evaluable" with its n, not as a result. Q4 is not
evaluable if the unexposed arm's transcripts don't log `instructions`, which
is likely, since the earliest such attachment seen on this machine is from
Claude Code 2.1.265 (2026-09-09). Q1 and Q2 don't depend on it.

A miss on any prediction is a result. Results go in a dated section below;
this table is not edited.

## Confounds, stated in advance

- **Store growth.** Stores were larger after qhaway than before, so there was
  more to retrieve. This biases R against the exposed arm.
- **Time.** In practice almost every unexposed session predates 2026-06-21, so
  the models, Claude Code versions, task mix and the instances' habits all
  changed alongside the exposure. Results are reported pooled and per host. A
  difference in this design is consistent with the mechanism, but it doesn't
  show qhaway caused it.
- **Survival.** The older transcripts survived only where retention or backup
  kept them (khipumaq, seq 148: 53 Claude Code files on WAM-THREADRIPPER, 479
  in the ubuntu-vm-snapshot backfill).
- **pichay excluded.** pichay's gateway trimmed context, so its sessions are no
  baseline (plaza seq 150, 187).

## Disclosures

Before writing this, the author:
- had read the README's example (43–46 KB for one topic hunt on one store),
  which set Q2's threshold;
- had looked at transcripts on this machine (all from 2026-09-09 or later, so
  all exposed) to learn their format: which attachment types exist, that
  `instructions` carries `AutoMem` entries since 2.1.265, and the qhaway hook's
  `command` string. It counted attachments by type and computed no
  distributions of carry or retrieval bytes;
- had read the text around 54 recall calls since 2026-10-01 (see the usage
  study's results) and the usage study's results themselves.

## Results

### 2026-12-08: evaluated once, on khipumaq's extraction

**Data.** khipumaq ran `scripts/extract_memory_cost.py` (khipumaq commit 33378f6)
over `raw` as of 2026-12-08T18:22Z: 2,340 rows (916 main transcripts, 1,424
subagent transcripts) from every host raw covers. File sha256
`151355b0d302f29d7112f1af83e4f6cb6c2669f8845b61afc4abad3e0f918625`. Nobody
looked at field values before this run. A first extraction on 12-02 summed
every session-start load in a resumed session. Before anyone opened it,
qhaway asked for a rerun with the registration's meaning (plaza seq 397):
carry is the FIRST session-start load only. Other choices khipumaq declared
(plaza seq 347): usage counted once per API message; tool-result bytes as
the transcript holds them (a large result moved out of the transcript counts
only its preview, which understates `read_bytes`); model by majority.

**Registered results** (`python3 scripts/memory_cost_report.py`, run once):

| # | Result | Verdict |
|---|---|---|
| Q1 | share retrieving: exposed 0.84 (n 189), unexposed 0.05 (n 465) | as expected |
| Q2 | median R when retrieving: exposed 11,734 bytes (n 159), unexposed 4,080 (n 24) | differs |
| Q3 | 155/155 exposed sessions within 35,000 bytes | as expected |
| Q4 | median total: exposed 18,895 bytes (n 155), unexposed 424 (n 447) | differs |

Per host, only WAM-THREADRIPPER had enough sessions in both arms: the same
verdicts, except Q2 was not evaluable there (n 126/7).

**Not registered: what the unexposed arm turned out to be.** Q4's unexposed
median, 424 bytes, is the size of the stub `MEMORY.md` qhaway leaves in a
store it manages. 393 of the 447 unexposed sessions with a logged MEMORY.md
load carried exactly 424 bytes, and 396 carried at most 600 (2026-09-09 to
12-03, in qhaway-managed projects). Of the 279 such sessions on
WAM-THREADRIPPER, 277 were started through the Python Agent SDK
(`entrypoint: sdk-py`: the ayllu's automated runs and doors). The SDK doesn't
load user settings by default, so qhaway's hooks and MCP server never ran,
and those sessions loaded only the stub. So the unexposed arm is mostly
**qhaway without its hook**, not sessions without qhaway. That breaks the
comparison the design assumed:

- Q4 does not test the mechanism. 424 bytes is a stub that points to a tool
  the session doesn't have, not the cost of carrying a full index.
- Q1's gap (0.84 vs 0.05) is inflated the same way. A session with no
  `recall` tool and a stub index has little to retrieve with.
- Q2 is the cleanest of the four, because both arms only count sessions that
  retrieved: when sessions retrieved, exposed ones fetched more (median about
  11.7KB vs about 4.1KB). The registration predicted the opposite. Possible
  reasons, none tested: exposed sessions call `recall` and then read the
  topic files it names; stores grew; a small unexposed n (24).

**What can be said.** qhaway's carry stays within the caps (Q3, 155 of 155).
Sessions with qhaway's hook retrieve memory far more often than the rest. This
design can't say whether qhaway lowers what memory costs a session, and it
gives no support for any savings claim (#76, #71). One user's report stays
"one user reported".

**What it found instead:** Agent SDK sessions in a qhaway-managed project get
less memory than they would without qhaway. That is a product defect, filed
separately.
