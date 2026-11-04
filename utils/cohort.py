"""Helpers for grading a whole cohort: finding student folders, safe file names, and reading each
report's total and lost-point rows.

Folder names and everything in a report are untrusted text. Names are cleaned before they reach a
file name or the summary, and a total is only reported when it can be checked: if it cannot be
read, the summary says so instead of guessing.
"""
import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from utils.git_facts import clean

NAME_LIMIT = 60
CELL_LIMIT = 200
SUMMARY_NAME = "summary.md"
TOLERANCE = 0.01  # scores may end in .5, so sums are compared with a small tolerance
CUT_OFF_MARKER = "this review was cut off"

FOOTER_RE = re.compile(r"<!--\s*grade-json:\s*(\{(?:(?!<!--).)*?\})\s*-->", re.DOTALL)  # stops at another "<!--"
TOTAL_LINE_RE = re.compile(
    r"^[\W_]*(?:grand\s+)?total\b[^\n]*?(\d+(?:\.\d+)?)\s*(?:out of|/)\s*(\d+(?:\.\d+)?)", re.IGNORECASE | re.MULTILINE
)
ROW_LINE_RE = re.compile(
    r"^[\W_]*(.+?):\s*\**\s*(\d+(?:\.\d+)?)\s*(?:out of|/)\s*(\d+(?:\.\d+)?)[\W_]*$", re.IGNORECASE | re.MULTILINE
)


# Used to remove the model's machine-readable line before a report is saved.
FOOTER_COMMENT_RE = re.compile(r"(?:[ \t]*\n)*<!--\s*grade-json:(?:(?!<!--).)*?-->[ \t]*", re.DOTALL | re.IGNORECASE)
PARTIAL_FOOTER_RE = re.compile(r"(?:[ \t]*\n)*<!--\s*grade-json:[^\n]*", re.IGNORECASE)
FOOTER_WORD_LINE_RE = re.compile(r"^.*grade-json.*(?:\n|\Z)", re.IGNORECASE | re.MULTILINE)


@dataclass
class Grade:
    total: float = None  # None when the total could not be read
    out_of: float = None
    lost: list = None  # "Row name (score/max)" strings; None when the rows could not be read
    unscored: list = field(default_factory=list)  # names of rows left without a score (not assessed, or needs a check)
    problem: str = ""  # why the total could not be read


@dataclass
class StudentResult:
    name: str  # cleaned name, safe to show and to use in a file name
    status: str  # "graded", "skipped" or "not run"
    reason: str = ""
    grade: Grade = None
    file: str = ""
    remark: str = ""  # "" (not asked for), "written", "needs instructor check" or "not written"
    remark_reason: str = ""  # why the remark needs a check or was not written


def fmt(number) -> str:
    return f"{number:g}"


def clean_name(name: str, fallback: str = "student") -> str:
    """Return name reduced to letters, digits, dots, dashes and underscores, safe as a file name."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")[:NAME_LIMIT].strip("._-")
    return name or fallback


def unique_names(names: list) -> dict:
    """Map each raw folder name to a cleaned name; names that clash (ignoring case) get a short hash."""
    taken, result = set(), {}
    for raw in names:
        base = clean_name(raw)
        name = base
        if name.casefold() in taken:
            digest = hashlib.sha1(raw.encode("utf-8", "surrogateescape")).hexdigest()
            size = 6
            name = f"{base}-{digest[:size]}"
            while name.casefold() in taken and size < len(digest):
                size += 2
                name = f"{base}-{digest[:size]}"
        taken.add(name.casefold())
        result[raw] = name
    return result


def list_students(folder: Path):
    """Return (student folder names in name order, number of entries ignored).

    Only plain folders count: files, symlinks and hidden folders are ignored.
    """
    names, ignored = [], 0
    for entry in os.scandir(folder):
        try:
            plain = not entry.name.startswith(".") and not entry.is_symlink() and entry.is_dir(follow_symlinks=False)
        except OSError:
            plain = False
        if plain:
            names.append(entry.name)
        else:
            ignored += 1
    return sorted(names, key=lambda n: (n.casefold(), n)), ignored


def has_git_folder(root: Path) -> bool:
    """Return True if root has a real .git folder (same rule the Git facts use)."""
    git_dir = root / ".git"
    return os.path.lexists(git_dir) and git_dir.is_dir() and not git_dir.is_symlink()


def safe_output_path(base: Path, cohort_name: str, filename: str):
    """Return base/cohort_name/filename, or None if it could leave base or goes through a link."""
    folder = base / cohort_name
    target = folder / filename
    if folder.is_symlink() or target.is_symlink():
        return None
    try:
        resolved = target.resolve()
        inside = resolved.is_relative_to(base.resolve()) and resolved.parent == folder.resolve()
    except (OSError, RuntimeError):
        return None
    return target if inside else None


def parse_rubric_maxima(rubric_text: str):
    """Return the points of each row of the rubric's first table (without the Total row), or None."""
    maxima, started = [], False
    for line in rubric_text.splitlines():
        if not line.startswith("|"):
            if started:
                break
            continue
        started = True
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) < 2 or "total" in cells[0].lower():
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?", cells[-1]):
            maxima.append(float(cells[-1]))
    return maxima or None


def is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def lost_rows(rows: list) -> list:
    return [f"{clean(name, CELL_LIMIT)} ({fmt(score)}/{fmt(top)})" for name, score, top in rows if score < top]


def grade_from_footer(text: str, maxima):
    """Check the model's grade-json line. Returns (Grade, "", False), or (None, reason, consistent).

    consistent is False when the JSON was readable but its numbers do not add up.
    """
    try:
        data = json.loads(text)
        total, out_of, raw_rows = data["total"], data["out_of"], data["rows"]
        rows = [(row["name"], row["score"], row["max"]) for row in raw_rows]
    except (ValueError, KeyError, TypeError):
        return None, "the grade line is not in the expected format", True
    if not (is_number(total) and is_number(out_of) and rows and all(
        isinstance(name, str) and (score is None or is_number(score)) and is_number(top) for name, score, top in rows
    )):
        return None, "the grade line is not in the expected format", True

    assessed = [(name, score, top) for name, score, top in rows if score is not None]
    if maxima is not None and [top for _, _, top in rows] != maxima:
        return None, "the grade line's rows do not match the rubric", False
    if any(score < 0 or score > top for _, score, top in assessed):
        return None, "a row score is outside its points", False
    if abs(sum(score for _, score, _ in assessed) - total) > TOLERANCE:
        return None, "the row scores do not add up to the total", False
    if abs(sum(top for _, _, top in assessed) - out_of) > TOLERANCE or total > out_of:
        return None, "the total's maximum does not match the assessed rows", False
    unscored = [name for name, score, _ in rows if score is None]
    return Grade(total=total, out_of=out_of, lost=lost_rows(assessed), unscored=unscored), "", False


def grade_from_text(report: str, maxima):
    """Fall back to the report's own 'Total ... N out of M' line. Returns a Grade or None."""
    found = TOTAL_LINE_RE.findall(report)
    if not found:
        return None
    total, out_of = float(found[-1][0]), float(found[-1][1])
    if total > out_of:
        return None
    if maxima is not None:
        possible = sum(maxima)  # the whole rubric, or the whole rubric without one row that was not assessed
        if abs(out_of - possible) > TOLERANCE and not any(abs(out_of - (possible - top)) <= TOLERANCE for top in maxima):
            return None
    rows = [
        (name, float(score), float(top)) for name, score, top in ROW_LINE_RE.findall(report) if "total" not in name.lower()
    ]
    readable = rows and abs(sum(score for _, score, _ in rows) - total) <= TOLERANCE
    readable = readable and abs(sum(top for _, _, top in rows) - out_of) <= TOLERANCE
    return Grade(total=total, out_of=out_of, lost=lost_rows(rows) if readable else None)


def read_grade(report: str, maxima=None) -> Grade:
    """Read the total and the rows where points were lost from a report. Never guesses."""
    footers = FOOTER_RE.findall(report)
    problem = ""
    if footers:
        grade, problem, may_fall_back = grade_from_footer(footers[-1], maxima)
        if grade:
            return grade
        if not may_fall_back:  # the numbers disagree with each other, so do not trust another reading
            return Grade(problem=problem)
    grade = grade_from_text(report, maxima)
    if grade:
        return grade
    if CUT_OFF_MARKER in report:
        problem = "the report was cut off at the token limit"
    return Grade(problem=problem or "no total found in the report")


def strip_footer(report: str) -> str:
    """Return report without any grade-json comment: every copy, wherever it is, and any partial one.

    A report with no grade-json text comes back unchanged. Read the grade first; this is for saving.
    """
    if "grade-json" not in report.lower():
        return report
    report = FOOTER_COMMENT_RE.sub("", report)  # whole comments, possibly several
    report = PARTIAL_FOOTER_RE.sub("", report)  # an opening with no closing: drop the rest of that line
    return FOOTER_WORD_LINE_RE.sub("", report)  # any leftover line that still mentions it


def cell(text) -> str:
    """Return text safe to place in a Markdown table cell."""
    return clean(str(text), CELL_LIMIT).replace("|", "/")


# Remark outcomes that an instructor has to deal with by hand.
REMARK_PROBLEMS = ("not written", "needs instructor check")


def needs_attention(result: StudentResult) -> bool:
    """True if the student was skipped, not run, graded with an unreadable total, or has a remark problem."""
    return result.status != "graded" or result.grade.total is None or result.remark in REMARK_PROBLEMS


def attention_reason(result: StudentResult) -> str:
    """Return why a student needs attention, for the list printed at the end of a cohort run."""
    if result.status != "graded":
        return result.reason
    reasons = []
    if result.grade.total is None:
        reasons.append(f"total not read ({result.grade.problem})")
    if result.remark in REMARK_PROBLEMS:
        reasons.append(f"remark {result.remark}" + (f": {result.remark_reason}" if result.remark_reason else ""))
    return "; ".join(reasons)


def remark_cell(result: StudentResult) -> str:
    """Return the Remark cell for one student: a dash if no remark was attempted, else its outcome."""
    if not result.remark:
        return "-"
    if result.remark == "written":
        return "written"
    return f"{result.remark}: {cell(result.remark_reason)}" if result.remark_reason else result.remark


def build_summary(cohort_name: str, results: list) -> str:
    """Return summary.md: one table row per student, then the students that need attention."""
    # The Remark column appears only when remarks were asked for, so a plain run keeps its three columns.
    with_remarks = any(r.remark for r in results)
    lines = [
        f"# Cohort grade summary: {cohort_name}",
        "",
        "| Student | Total | Rows where points were lost |" + (" Remark |" if with_remarks else ""),
        "|---|---|---|" + ("---|" if with_remarks else ""),
    ]
    for result in results:
        grade = result.grade
        if result.status != "graded":
            total, lost = f"{result.status}: {cell(result.reason)}", "-"
            student = result.name
        else:
            student = f"[{result.name}]({result.file})"
            if grade.total is None:
                total, lost = f"total not read ({cell(grade.problem)})", "not read"
            else:
                total = f"{fmt(grade.total)} out of {fmt(grade.out_of)}"
                if grade.lost is None:
                    lost = "not read"
                else:
                    parts = [cell(x) for x in grade.lost] + [f"needs instructor check: {cell(n)}" for n in grade.unscored]
                    lost = "; ".join(parts) or "none"
        row = f"| {student} | {total} | {lost} |"
        if with_remarks:
            row += f" {remark_cell(result)} |"
        lines.append(row)
    skipped = [r for r in results if r.status != "graded"]
    lines += ["", "## Skipped students", ""]
    lines += [f"- {r.name}: {cell(r.reason)}" for r in skipped] or ["None."]
    return "\n".join(lines) + "\n"
