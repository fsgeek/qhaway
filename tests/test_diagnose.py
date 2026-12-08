"""`qhaway diagnose` answers one question, read-only: does Claude Code cut this
MEMORY.md, and which entries are past the cut? Claude Code loads the first 200
lines and at most 25,000 characters (JavaScript string length, so UTF-16 units,
not bytes), cut at the last newline at or before that point."""
import os

from qhaway import cli


def _run(args, capsys):
    rc = cli.main(args)
    return rc, capsys.readouterr().out


def _memory(tmp_path, n, width=40):
    lines = ["# Memory", ""] + [
        f"- [Entry {i:03d}](entry-{i:03d}.md) — " + "x" * width for i in range(n)
    ]
    (tmp_path / "MEMORY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_within_limits_says_nothing_is_cut(tmp_path, capsys):
    _memory(tmp_path, 10)
    rc, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert rc == 0
    assert "nothing is cut" in out


def test_line_cap_names_the_entries_past_the_cut(tmp_path, capsys):
    _memory(tmp_path, 250, width=10)  # 252 lines, well under 25,000 characters
    rc, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert rc == 0
    assert "52 of 252 lines are not loaded" in out
    assert "line limit" in out
    assert "Entry 198" in out          # first entry past line 200
    assert "Entry 197" not in out      # line 200 is still loaded
    assert "52 entries are past the cut" in out  # lines 201-252 = entries 198-249


def test_character_cap_cuts_before_the_line_cap(tmp_path, capsys):
    _memory(tmp_path, 190, width=200)  # 192 lines, ~44,000 characters
    rc, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert "character limit" in out
    assert "not loaded" in out


def test_diagnose_writes_nothing(tmp_path, capsys):
    _memory(tmp_path, 300)
    before = sorted(os.listdir(tmp_path))
    _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert sorted(os.listdir(tmp_path)) == before


def test_missing_memory_file(tmp_path, capsys):
    rc, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert rc == 1
    assert "No MEMORY.md" in out


def test_limits_can_be_overridden_for_other_hosts(tmp_path, capsys):
    _memory(tmp_path, 100)  # ~6KB: fine for Claude Code, too big for a 3,500-byte reader
    rc, out = _run(["diagnose", "--dir", str(tmp_path), "--chars", "3500"], capsys)
    assert "up to 3,500 characters" in out
    assert "cut by the character limit" in out


def test_default_limits_name_their_source(tmp_path, capsys):
    _memory(tmp_path, 10)
    _, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert "Claude Code 2.1.339" in out


def test_dir_may_name_the_memory_file_itself(tmp_path, capsys):
    _memory(tmp_path, 10)
    rc, out = _run(["diagnose", "--dir", str(tmp_path / "MEMORY.md")], capsys)
    assert rc == 0
    assert "nothing is cut" in out


def test_a_cut_index_points_at_the_fix(tmp_path, capsys):
    _memory(tmp_path, 250, width=10)
    _, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert "qhaway init" in out


def test_limits_line_says_they_are_recorded_not_read_from_your_install(tmp_path, capsys):
    _memory(tmp_path, 10)
    _, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert "as recorded by qhaway" in out


# --- the cap counts characters, as Claude Code does (measured on 2.1.339) -----


def _raw(tmp_path, lines):
    # newline="\n": on Windows a translated \r\n would add a character per line.
    (tmp_path / "MEMORY.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def test_multibyte_text_is_measured_in_characters_not_bytes(tmp_path, capsys):
    # 150 lines of 160 characters, each with 40 em dashes: 24,150 characters but
    # 36,150 bytes. Claude Code loads all of it.
    _raw(tmp_path, ["- [e](e.md) " + "—" * 40 + "x" * 108 for _ in range(150)])
    assert (tmp_path / "MEMORY.md").stat().st_size > 25_000
    _, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert "nothing is cut" in out


def test_astral_characters_count_twice(tmp_path, capsys):
    # JavaScript counts a character outside the BMP as two UTF-16 units.
    _raw(tmp_path, ["- [e](e.md) " + "\U0001F600" * 100 for _ in range(130)])  # 130 x 213 units
    _, out = _run(["diagnose", "--dir", str(tmp_path)], capsys)
    assert "cut by the character limit" in out


def test_a_line_ending_exactly_at_the_cap_is_loaded(tmp_path, capsys):
    # Claude Code cuts at lastIndexOf("\n", 25000): a newline at index 25,000 is kept.
    _raw(tmp_path, ["x" * 99] * 100)  # 100 lines of 100 characters with the newline
    rc, out = _run(["diagnose", "--dir", str(tmp_path), "--chars", "9999"], capsys)
    assert "nothing is cut" in out  # the last newline sits at index 9,999


def test_bytes_flag_still_works_as_an_alias(tmp_path, capsys):
    _memory(tmp_path, 100)
    _, out = _run(["diagnose", "--dir", str(tmp_path), "--bytes", "3500"], capsys)
    assert "up to 3,500 characters" in out
