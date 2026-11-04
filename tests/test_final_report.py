"""Tests for utils/final_report.py (MY-60).

add_ci_and_comments takes a finished grading report, the remark text and the CI points
the instructor entered, and returns the final report: remark on top, a CI section, and a
total that includes the CI points. It is a pure function: no model call, no files.
"""
import pytest

from utils.final_report import add_ci_and_comments

# A small report in the same shape the pipeline saves: a Model line, a title, one part
# section, a Total section with the "CI is not scored" note, and a later notes section.
REPORT = """Model: profile=default, api=anthropic, deployment=claude-fable-5-1

# Tic-Tac-Toe Grading Report - abdul-shaik

## Rules: 20 out of 20

| Part | Points | Reason |
|---|---|---|
| Turns alternate | 5 / 5 | Checked. |

---

## Total: 90 out of 90

(CI row is not scored here; it is checked by the instructor on GitHub.)

## Missing or wrong required items

None found.
"""

REMARK = "Your project is complete and the grader found nothing missing."


def test_a_ci_section_is_added_with_the_points_the_instructor_entered():
    # The CI points come from the instructor, so they must appear exactly as entered.
    final = add_ci_and_comments(REPORT, REMARK, 10)
    assert "## CI: 10 out of 10" in final
    assert "Checked on GitHub" in final


def test_the_total_includes_the_ci_points():
    # 90 graded points plus 10 CI points gives 100 out of 100.
    final = add_ci_and_comments(REPORT, REMARK, 10)
    assert "## Total: 100 out of 100" in final
    assert "## Total: 90 out of 90" not in final


def test_partial_ci_points_are_added_to_a_total_that_lost_points():
    # A student who scored 85 out of 90 and earned 7 of 10 CI points ends on 92 out of 100.
    report = REPORT.replace("90 out of 90", "85 out of 90")
    final = add_ci_and_comments(report, REMARK, 7)
    assert "## CI: 7 out of 10" in final
    assert "## Total: 92 out of 100" in final


def test_half_points_are_shown_with_a_decimal_and_whole_numbers_without_one():
    # Scores may end in .5. 87.5 plus 7 is 94.5; the maximum 100 must not print as 100.0.
    report = REPORT.replace("90 out of 90", "87.5 out of 90")
    final = add_ci_and_comments(report, REMARK, 7)
    assert "## Total: 94.5 out of 100" in final


def test_zero_ci_points_are_allowed_and_the_maximum_still_counts_ci():
    # A failing CI run scores 0, but the total is still out of 100 because CI was checked.
    final = add_ci_and_comments(REPORT, REMARK, 0)
    assert "## CI: 0 out of 10" in final
    assert "## Total: 90 out of 100" in final


def test_the_remark_is_placed_under_a_comments_heading_after_the_model_line():
    # The Model line stays first so the report still says which model wrote it.
    final = add_ci_and_comments(REPORT, REMARK, 10)
    lines = final.splitlines()
    assert lines[0].startswith("Model: profile=default")
    assert "## Comments from your instructor" in final
    assert final.index("## Comments from your instructor") < final.index("# Tic-Tac-Toe Grading Report")
    assert final.index(REMARK) < final.index("# Tic-Tac-Toe Grading Report")


def test_the_note_that_ci_is_not_scored_is_removed():
    # Once CI is scored the old note would contradict the new CI section.
    final = add_ci_and_comments(REPORT, REMARK, 10)
    assert "CI row is not scored here" not in final


def test_the_rest_of_the_report_is_left_unchanged():
    # Only the comments, the CI section, the total and the note may change.
    final = add_ci_and_comments(REPORT, REMARK, 10)
    assert "| Turns alternate | 5 / 5 | Checked. |" in final
    assert "## Missing or wrong required items" in final
    assert "None found." in final


@pytest.mark.parametrize("bad_points", [-1, 10.5, 11])
def test_ci_points_outside_zero_to_the_maximum_are_refused(bad_points):
    # An impossible CI score must stop the run, never be added to a grade.
    with pytest.raises(ValueError):
        add_ci_and_comments(REPORT, REMARK, bad_points)


def test_a_report_with_no_total_line_is_refused():
    # Without a total there is nothing safe to add the CI points to, so do not guess.
    with pytest.raises(ValueError):
        add_ci_and_comments("Model: x\n\n# Report\n\nNo total here.\n", REMARK, 10)


def test_a_blank_remark_is_refused():
    # An empty Comments section would look like a finished report with nothing said.
    with pytest.raises(ValueError):
        add_ci_and_comments(REPORT, "   ", 10)
