"""Tests for the Remark column of summary.md (MY-40, step 3 part A).

summary.md is the table an instructor reads after a cohort run: one row per student. When the run
asked for remarks (--remarks), the table gets a fourth column, "Remark", that says how each
student's remark turned out. When remarks were not asked for, the table must stay exactly as it is today.

A StudentResult now carries two new optional fields:
  * remark         "" (not asked for), "written", "needs instructor check" or "not written"
  * remark_reason  why the remark needs a check or was not written

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * Tests call build_summary directly with hand made results. No model, no files, no folders.
  * These tests fail on purpose right now, because StudentResult has no remark fields yet.
"""
from utils.cohort import Grade, StudentResult, build_summary

# A student who was graded with a full score, the way run_cohort would record one.
PERFECT = Grade(total=100, out_of=100, lost=[])


def graded(name, **remark_fields):
    """A graded student, optionally with remark information."""
    return StudentResult(name, "graded", grade=PERFECT, file=f"{name}-grade.md", **remark_fields)


def table_lines(summary):
    """Only the table lines of the summary: the lines that start with a pipe."""
    return [line for line in summary.splitlines() if line.startswith("|")]


def test_without_remarks_the_table_has_no_remark_column():
    # Nobody asked for remarks, so the table keeps its three columns exactly as before.
    summary = build_summary("cohort1", [graded("alice")])
    header = table_lines(summary)[0]
    assert header == "| Student | Total | Rows where points were lost |"
    assert "Remark" not in summary


def test_with_remarks_the_header_gets_a_remark_column():
    summary = build_summary("cohort1", [graded("alice", remark="written")])
    header, divider, *_ = table_lines(summary)
    assert header == "| Student | Total | Rows where points were lost | Remark |"
    assert divider == "|---|---|---|---|"


def test_a_written_remark_shows_as_written():
    summary = build_summary("cohort1", [graded("alice", remark="written")])
    row = table_lines(summary)[2]
    assert row.endswith("| written |")


def test_a_remark_that_needs_a_check_shows_its_reason():
    student = graded("alice", remark="needs instructor check", remark_reason="it used Markdown")
    row = table_lines(build_summary("cohort1", [student]))[2]
    assert row.endswith("| needs instructor check: it used Markdown |")


def test_a_remark_that_was_not_written_shows_its_reason():
    student = graded("alice", remark="not written", remark_reason="the remark was cut off at the token limit")
    row = table_lines(build_summary("cohort1", [student]))[2]
    assert row.endswith("| not written: the remark was cut off at the token limit |")


def test_a_skipped_student_has_a_dash_in_the_remark_column():
    # A student who was never graded has no report, so no remark was attempted.
    skipped = StudentResult("bob", "skipped", "no .git folder")
    summary = build_summary("cohort1", [graded("alice", remark="written"), skipped])
    bob_row = table_lines(summary)[3]
    assert bob_row.startswith("| bob |")
    assert bob_row == "| bob | skipped: no .git folder | - | - |"   # the last two cells are lost rows and remark


def test_a_reason_with_pipes_or_line_breaks_cannot_break_the_table():
    # Reasons can contain text from a model. A pipe would split a cell and a newline would end the row.
    student = graded("alice", remark="not written", remark_reason="bad | reason\nwith a second line")
    summary = build_summary("cohort1", [student])
    rows = table_lines(summary)
    assert len(rows) == 3                        # header, divider and exactly one student row
    assert "\nwith a second line" not in rows[2]
