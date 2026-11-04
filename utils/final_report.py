"""Turn a finished grading report into the final report an instructor sends (MY-60).

The grading program never scores CI. The instructor checks CI on GitHub and enters the
points. This module adds those points to the report, and puts the remark on top.
It is a pure function: no model call, no files, no printing.
"""
import re

from utils.cohort import TOTAL_LINE_RE, fmt

# The CI row is worth 10 points in the student rubric.
CI_MAX_POINTS = 10

# The note the grader leaves under the total when CI has not been scored yet.
CI_NOT_SCORED_NOTE_RE = re.compile(r"\n*\(CI row is not scored here[^\n]*\)[ \t]*")

COMMENTS_HEADING = "## Comments from your instructor"


def build_ci_section(ci_points: float, ci_max: float) -> str:
    """Return the markdown section that shows the CI points the instructor entered."""
    return (
        f"## CI: {fmt(ci_points)} out of {fmt(ci_max)}\n\n"
        "| Part | Points | Reason |\n"
        "|---|---|---|\n"
        f"| CI | {fmt(ci_points)} / {fmt(ci_max)} | Checked on GitHub. |\n\n"
    )


def add_ci_and_comments(report: str, remark: str, ci_points: float, ci_max: float = CI_MAX_POINTS) -> str:
    """Return report with the remark on top, a CI section, and a total that includes the CI points.

    Raises ValueError when the remark is blank, ci_points is not between 0 and ci_max,
    or the report has no total line to add the CI points to. It never guesses.
    """
    if not remark.strip():
        raise ValueError("the remark is blank")
    if not 0 <= ci_points <= ci_max:
        raise ValueError(f"CI points must be between 0 and {fmt(ci_max)}, not {fmt(ci_points)}")

    # Use the last "Total ... N out of M" line, the same one the cohort reader trusts.
    found = list(TOTAL_LINE_RE.finditer(report))
    if not found:
        raise ValueError("the report has no total line to add the CI points to")
    total_line = found[-1]
    points_start, points_end = total_line.span(1)
    out_of_start, out_of_end = total_line.span(2)
    new_points = float(total_line.group(1)) + ci_points
    new_out_of = float(total_line.group(2)) + ci_max

    # The regex may begin on an earlier blank line, so find the start of the line holding the numbers.
    line_start = report.rfind("\n", 0, points_start) + 1

    # Edit from the end of the text to the start, so earlier positions stay correct.
    final = report[:out_of_start] + fmt(new_out_of) + report[out_of_end:]
    final = final[:points_start] + fmt(new_points) + final[points_end:]
    final = final[:line_start] + build_ci_section(ci_points, ci_max) + final[line_start:]
    final = CI_NOT_SCORED_NOTE_RE.sub("", final)

    # The remark goes under the Model line when there is one, so the report still names its model.
    comments = f"{COMMENTS_HEADING}\n\n{remark.strip()}\n\n---\n\n"
    if final.startswith("Model:"):
        first_line, _, rest = final.partition("\n")
        return f"{first_line}\n\n{comments}{rest.lstrip(chr(10))}"
    return comments + final
