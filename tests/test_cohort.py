import io
import json
import re
import sys
from pathlib import Path

import pytest
import requests
from foundry_client.config import Profile

from agents import code_reviewer
from utils.cohort import (
    Grade, StudentResult, build_summary, clean_name, fmt, has_git_folder, list_students, parse_rubric_maxima,
    read_grade, safe_output_path, strip_footer, unique_names,
)

RUBRIC_PATH = Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md"
RUBRIC = RUBRIC_PATH.read_text(encoding="utf-8")
ROWS = [
    ("Classic mode", 15), ("Input validation", 10), ("Difficulty levels", 15), ("Time challenge", 15),
    ("Code readability", 10), ("Test plan", 15), ("Git workflow", 15), ("Environment and README", 5),
]
MAXIMA = [float(top) for _, top in ROWS]
HEADER = "Model: profile=default, api=anthropic, deployment=claude-dep"


def footer_for(lost=None, git=True, total_shift=0, out_of_shift=0):
    lost = lost or {}
    rows = []
    for name, top in ROWS:
        score = None if (name == "Git workflow" and not git) else lost.get(name, top)
        rows.append({"name": name, "score": score, "max": top})
    total = sum(r["score"] for r in rows if r["score"] is not None)
    out_of = sum(r["max"] for r in rows if r["score"] is not None)
    data = {"total": total + total_shift, "out_of": out_of + out_of_shift, "rows": rows}
    return "<!-- grade-json: " + json.dumps(data) + " -->", total, out_of, rows


def good_report(lost=None, git=True, footer=True, text=True):
    line, total, out_of, rows = footer_for(lost, git)
    parts = ["Scored with the rubric's Scoring guide", ""]
    if text:
        parts += [f"{r['name']}: {fmt(r['score'])} out of {r['max']}" for r in rows if r["score"] is not None]
        parts += ["", f"Total: {fmt(total)} out of {fmt(out_of)}"]
    if footer:
        parts += ["", line]
    return "\n".join(parts)


# --- helpers ---

def test_list_students_keeps_only_plain_folders_in_name_order(tmp_path):
    (tmp_path / "carol").mkdir()
    (tmp_path / "Bob").mkdir()
    (tmp_path / "alice").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    (tmp_path / "linked").symlink_to(tmp_path / "alice")
    names, ignored = list_students(tmp_path)
    assert names == ["alice", "Bob", "carol"]
    assert ignored == 3


@pytest.mark.parametrize("raw", ["../evil", "..", "a|b", "x" * 300, "", "///", "tab\there", "\x1b[31mred", "naïve", ".hidden", "CON "])
def test_clean_name_is_always_a_safe_file_name(raw, tmp_path):
    name = clean_name(raw)
    assert re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name) or name == "student"
    assert len(name) <= 60
    target = (tmp_path / f"{name}-grade.md").resolve()
    assert target.parent == tmp_path.resolve()


def test_unique_names_separates_clashes_ignoring_case():
    result = unique_names(["Bob", "bob", "b ob", "b_ob"])
    assert len({v.casefold() for v in result.values()}) == 4
    assert result["Bob"] == "Bob"


def test_safe_output_path_refuses_links(tmp_path):
    base = tmp_path / "reviews"
    base.mkdir()
    assert safe_output_path(base, "cohort", "a-grade.md") == base / "cohort" / "a-grade.md"
    outside = tmp_path / "outside"
    outside.mkdir()
    (base / "linked").symlink_to(outside)
    assert safe_output_path(base, "linked", "a-grade.md") is None
    (base / "real").mkdir()
    (base / "real" / "b-grade.md").symlink_to(outside / "stolen.md")
    assert safe_output_path(base, "real", "b-grade.md") is None


def test_has_git_folder(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    assert not has_git_folder(plain)
    (plain / ".git").mkdir()
    assert has_git_folder(plain)
    other = tmp_path / "other"
    other.mkdir()
    (other / ".git").write_text("gitdir: elsewhere", encoding="utf-8")
    assert not has_git_folder(other)


def test_parse_rubric_maxima_reads_the_first_table_without_the_total_row():
    assert parse_rubric_maxima(RUBRIC) == MAXIMA
    assert parse_rubric_maxima("no table here") is None


# --- reading the grade ---

def test_footer_gives_total_and_lost_rows():
    grade = read_grade(good_report({"Classic mode": 11, "Test plan": 12.5}), MAXIMA)
    assert grade.total == 96 - 2.5 and grade.out_of == 100
    assert grade.lost == ["Classic mode (11/15)", "Test plan (12.5/15)"]
    assert grade.problem == ""


def test_footer_with_git_not_assessed_is_out_of_85():
    grade = read_grade(good_report({"Time challenge": 10}, git=False), MAXIMA)
    assert (grade.total, grade.out_of) == (80, 85)
    assert grade.lost == ["Time challenge (10/15)"]


def test_perfect_score_has_no_lost_rows():
    assert read_grade(good_report(), MAXIMA).lost == []


def test_footer_whose_rows_do_not_add_up_is_not_trusted():
    line, *_ = footer_for(total_shift=3)
    text = "Total: 100 out of 100\n" + line
    grade = read_grade(text, MAXIMA)
    assert grade.total is None and "do not add up" in grade.problem  # and the text total is not used


def test_footer_with_wrong_out_of_is_rejected():
    line, *_ = footer_for(out_of_shift=5)
    assert read_grade(line, MAXIMA).total is None


def test_footer_rows_must_match_the_rubric():
    line, *_ = footer_for()
    data = json.loads(line[len("<!-- grade-json: "):-len(" -->")])
    data["rows"][0]["max"] = 14
    bad = "<!-- grade-json: " + json.dumps(data) + " -->"
    grade = read_grade(bad, MAXIMA)
    assert grade.total is None and "do not match the rubric" in grade.problem
    assert read_grade(bad, None).total is None  # still fails: the row sum no longer matches out_of


def test_score_above_its_points_is_rejected():
    line, *_ = footer_for()
    data = json.loads(line[len("<!-- grade-json: "):-len(" -->")])
    data["rows"][0]["score"] = 99
    assert read_grade("<!-- grade-json: " + json.dumps(data) + " -->", MAXIMA).total is None


def test_malformed_footer_falls_back_to_the_total_line_and_row_lines():
    text = good_report({"Classic mode": 11}, footer=False) + "\n<!-- grade-json: {not json} -->"
    grade = read_grade(text, MAXIMA)
    assert grade.total == 96 and grade.out_of == 100
    assert grade.lost == ["Classic mode (11/15)"]


def test_missing_footer_falls_back_to_the_last_total_line():
    text = "Total: 5 out of 100\n\n" + good_report({"Classic mode": 11}, footer=False)
    grade = read_grade(text, MAXIMA)
    assert grade.total == 96


def test_fallback_without_readable_rows_still_gives_the_total_but_not_the_rows():
    grade = read_grade("Grand total: 70 out of 85", MAXIMA)
    assert (grade.total, grade.out_of, grade.lost) == (70, 85, None)


def test_fallback_rejects_an_implausible_maximum():
    assert read_grade("Total: 50 out of 7", MAXIMA).total is None
    assert read_grade("Total: 120 out of 100", MAXIMA).total is None


def test_report_without_a_total_is_not_read():
    grade = read_grade("Looks fine to me.", MAXIMA)
    assert grade.total is None and grade.problem == "no total found in the report"


def test_cut_off_report_says_so():
    grade = read_grade("Classic mode: 11 out of 15\n\n> **Warning:** this review was cut off at the 12000-token output limit", MAXIMA)
    assert grade.total is None and "cut off" in grade.problem


def test_summary_table_and_skipped_list():
    results = [
        StudentResult("alice", "graded", grade=read_grade(good_report({"Classic mode": 11}), MAXIMA), file="alice-grade.md"),
        StudentResult("bob", "graded", grade=Grade(problem="no total found in the report"), file="bob-grade.md"),
        StudentResult("carl", "skipped", "no .git folder"),
        StudentResult("dee", "skipped", "bad | pipe\nand newline"),
        StudentResult("eve", "not run", "the run was interrupted"),
    ]
    text = build_summary("cohort1", results)
    assert "| [alice](alice-grade.md) | 96 out of 100 | Classic mode (11/15) |" in text
    assert "| [bob](bob-grade.md) | total not read (no total found in the report) | not read |" in text
    assert "| carl | skipped: no .git folder | - |" in text
    assert "bad / pipe and newline" in text
    assert "| eve | not run: the run was interrupted | - |" in text
    skipped = text.split("## Skipped students")[1]
    assert "- carl: no .git folder" in skipped and "alice" not in skipped and "bob" not in skipped


# --- running a cohort through main ---

class FakeResponse:
    status_code = 200
    text = ""

    def __init__(self, text):
        self._data = {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


PROFILE = Profile(name="default", endpoint="https://example.test", deployment="claude-dep", keys=[("K", "sk-FAKE-1234")], api="anthropic")


@pytest.fixture
def lab(monkeypatch, tmp_path):
    """A project root in tmp_path, a mocked requests.post, and a way to run main()."""
    class Lab:
        root = tmp_path / "project"
        cohort = tmp_path / "cohort1"
        calls = []
        replies = {}  # student folder name -> report text, or an exception to raise
        selections = 0

        def run(self, *argv):
            monkeypatch.setattr(sys, "argv", ["code_reviewer", *argv])
            return code_reviewer.main()

        def student(self, name, git=True):
            folder = self.cohort / name
            folder.mkdir(parents=True)
            (folder / "guess.py").write_text("print('hi')\n", encoding="utf-8")
            if git:
                (folder / ".git").mkdir()
            return folder

        @property
        def reviews(self):
            return self.root / "reviews" / self.cohort.name

    lab = Lab()
    lab.root.mkdir()
    lab.cohort.mkdir()
    lab.calls = []
    lab.replies = {}

    def fake_select(profiles, name=None, interactive=False, **kwargs):
        lab.selections += 1
        return PROFILE, 0, ""

    def fake_post(url, headers=None, json=None, timeout=None):
        content = json["messages"][0]["content"]
        match = re.search(r"Folder tree:\n([^\n]*)/\n", content)
        student = match.group(1) if match else None
        lab.calls.append({"student": student, "headers": headers, "body": json})
        reply = lab.replies.get(student, good_report())
        if isinstance(reply, BaseException):
            raise reply
        return FakeResponse(reply)

    monkeypatch.setattr(code_reviewer, "PROJECT_ROOT", lab.root)
    monkeypatch.setattr(code_reviewer, "load_profiles", lambda: {"default": PROFILE})
    monkeypatch.setattr(code_reviewer, "select_profile", fake_select)
    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    return lab


def test_cohort_grades_each_student_and_writes_the_summary(lab, capsys):
    for name in ("carol", "alice", "Bob"):
        lab.student(name)
    (lab.cohort / "readme.txt").write_text("x", encoding="utf-8")
    lab.replies["alice"] = good_report({"Classic mode": 11})
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 0
    captured = capsys.readouterr()
    assert captured.out == ""
    err = captured.err.splitlines()
    assert err[0] == "3 students found"
    progress = [line for line in err if line.startswith("[")]
    assert progress == ["[1/3] Grading alice", "[2/3] Grading Bob", "[3/3] Grading carol"]
    assert [c["student"] for c in lab.calls] == ["alice", "Bob", "carol"]
    for name in ("alice", "Bob", "carol"):
        saved = (lab.reviews / f"{name}-grade.md").read_text(encoding="utf-8")
        assert saved.startswith(HEADER + "\n\n")
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert "| [alice](alice-grade.md) | 96 out of 100 | Classic mode (11/15) |" in summary
    assert "| [carol](carol-grade.md) | 100 out of 100 | none |" in summary
    assert err[-1] == f"Saved summary to {lab.reviews / 'summary.md'}"


def test_cohort_chooses_the_profile_once_and_uses_one_key(lab):
    for name in ("a", "b", "c"):
        lab.student(name)
    lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH), "--profile", "default")
    assert lab.selections == 1
    assert len(lab.calls) == 3
    assert {c["headers"]["x-api-key"] for c in lab.calls} == {"sk-FAKE-1234"}


def test_cohort_requests_ask_for_the_grade_line(lab):
    lab.student("a")
    lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH))
    assert "grade-json" in lab.calls[0]["body"]["system"]


def test_failures_are_skipped_and_the_run_continues(lab, capsys):
    lab.student("a_ok")
    lab.student("b_down")
    lab.student("c_nogit", git=False)
    lab.student("d_empty")
    lab.student("e_ok")
    lab.replies["b_down"] = requests.ConnectionError("boom")
    lab.replies["d_empty"] = ""
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 1
    err = capsys.readouterr().err
    assert "c_nogit" not in [c["student"] for c in lab.calls]
    assert (lab.reviews / "a_ok-grade.md").exists() and (lab.reviews / "e_ok-grade.md").exists()
    assert not (lab.reviews / "b_down-grade.md").exists()
    assert "b_down: Error: request failed" in err
    assert "c_nogit: no .git folder" in err
    assert "d_empty: Error: the model returned an empty review" in err
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    skipped = summary.split("## Skipped students")[1]
    assert "- c_nogit: no .git folder" in skipped and "- b_down:" in skipped and "- d_empty:" in skipped
    assert "a_ok" not in skipped


def test_unexpected_exception_is_skipped_by_type_only(lab, capsys, monkeypatch):
    lab.student("a")
    lab.student("b")
    real = code_reviewer.analyze_codebase

    def flaky(folder, *args, **kwargs):
        if folder.endswith("a"):
            raise RuntimeError("secret detail")
        return real(folder, *args, **kwargs)

    monkeypatch.setattr(code_reviewer, "analyze_codebase", flaky)
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 1
    err = capsys.readouterr().err
    assert "a: unexpected RuntimeError" in err and "secret detail" not in err
    assert (lab.reviews / "b-grade.md").exists()


def test_unreadable_total_is_saved_flagged_and_fails_the_run(lab, capsys):
    lab.student("a")
    lab.student("b")
    lab.replies["a"] = "Looks fine, no numbers."
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 1
    assert (lab.reviews / "a-grade.md").exists()
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert "| [a](a-grade.md) | total not read (no total found in the report) | not read |" in summary
    assert "a: total not read" in capsys.readouterr().err


def test_hostile_folder_name_is_cleaned_everywhere(lab, capsys):
    lab.student("evil|name\x1b[31m ![x](evilurl)")
    lab.student("good")
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 0
    err = capsys.readouterr().err
    files = sorted(p.name for p in lab.reviews.iterdir())
    assert all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", n) for n in files)
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    for text in (summary, err):
        assert "\x1b" not in text and "![x]" not in text and "evil|name" not in text


def test_cohort_folder_name_is_cleaned_too(lab, monkeypatch, tmp_path):
    odd = tmp_path / "week 1: Cohort!"
    odd.mkdir()
    (odd / "a").mkdir()
    (odd / "a" / ".git").mkdir()
    assert lab.run("--cohort", str(odd), "--rubric", str(RUBRIC_PATH)) == 0
    assert (lab.root / "reviews" / "week_1_Cohort" / "a-grade.md").exists()


def test_symlinked_reviews_folder_is_refused(lab, tmp_path, capsys):
    lab.student("a")
    outside = tmp_path / "outside"
    outside.mkdir()
    (lab.root / "reviews").mkdir()
    (lab.root / "reviews" / lab.cohort.name).symlink_to(outside)
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 1
    assert list(outside.iterdir()) == []
    assert "a: the report path was not safe to write" in capsys.readouterr().err


def test_no_students_is_an_error(lab, capsys):
    (lab.cohort / "notes.txt").write_text("x", encoding="utf-8")
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 1
    captured = capsys.readouterr()
    assert captured.err.splitlines()[0] == "0 students found"
    assert captured.out == "" and lab.calls == []


def test_cohort_argument_problems(lab, capsys, tmp_path):
    lab.student("a")
    cohort = str(lab.cohort)
    rubric = str(RUBRIC_PATH)
    assert lab.run("--cohort", cohort) == 1
    assert "--cohort needs --rubric" in capsys.readouterr().err
    assert lab.run("--cohort", cohort, "--rubric", rubric, str(lab.cohort / "a")) == 1
    assert lab.run("--cohort", cohort, "--rubric", rubric, "-o", str(tmp_path / "x.md")) == 1
    assert "cannot be combined" in capsys.readouterr().err
    assert lab.run("--cohort", str(tmp_path / "missing"), "--rubric", rubric) == 1
    assert "not a folder" in capsys.readouterr().err
    assert lab.run("--cohort", str(RUBRIC_PATH), "--rubric", rubric) == 1
    assert lab.calls == [] and lab.selections == 0


def test_ctrl_c_writes_a_partial_summary(lab, capsys):
    for name in ("a", "b", "c"):
        lab.student(name)
    lab.replies["b"] = KeyboardInterrupt()
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 1
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert "| [a](a-grade.md) | 100 out of 100 | none |" in summary
    assert "| b | not run: the run was interrupted | - |" in summary
    assert "| c | not run: the run was interrupted | - |" in summary


def test_picker_helpers_write_to_stderr(capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda: "2")
    code_reviewer.to_stderr("menu line")
    assert code_reviewer.ask_on_stderr("Pick: ") == "2"
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == "menu line\nPick: "


# --- the grade line is removed from saved reports ---

def test_saved_cohort_reports_have_no_grade_line(lab):
    lab.student("alice")
    lab.replies["alice"] = good_report({"Classic mode": 11})
    assert "grade-json" in lab.replies["alice"]
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 0
    saved = (lab.reviews / "alice-grade.md").read_text(encoding="utf-8")
    assert "grade-json" not in saved
    assert saved.startswith(HEADER + "\n\n") and "Classic mode: 11 out of 15" in saved
    assert "## Git facts" in saved  # what the program appends after the model's text is kept
    assert "| [alice](alice-grade.md) | 96 out of 100 | Classic mode (11/15) |" in (lab.reviews / "summary.md").read_text(encoding="utf-8")


def test_summary_is_identical_with_and_without_the_removal(lab, monkeypatch):
    for name in ("alice", "bob", "carol"):
        lab.student(name)
    lab.replies["alice"] = good_report({"Classic mode": 11, "Test plan": 12.5})
    lab.replies["bob"] = good_report(git=False)
    lab.replies["carol"] = "no numbers here"
    args = ("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH))
    lab.run(*args)
    with_removal = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    monkeypatch.setattr(code_reviewer, "strip_footer", lambda report: report)
    lab.run(*args)
    without_removal = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert with_removal == without_removal
    assert "94 out of 100" not in with_removal and "| [alice](alice-grade.md) | 93.5 out of 100 |" in with_removal
    assert "grade-json" in (lab.reviews / "alice-grade.md").read_text(encoding="utf-8")  # the patched run kept it


def test_report_with_two_footers_and_a_partial_one_is_cleaned(lab):
    lab.student("alice")
    first, *_ = footer_for()
    last, *_ = footer_for({"Classic mode": 11})
    lab.replies["alice"] = (
        f"Scored with the rubric's Scoring guide\n{first}\nClassic mode: 11 out of 15 {first} inline\n"
        f"<!-- grade-json: {{\"total\": 1, \"rows\": [\n\nTotal: 96 out of 100\n\n{last}\n"
    )
    assert lab.run("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH)) == 0
    saved = (lab.reviews / "alice-grade.md").read_text(encoding="utf-8")
    assert "grade-json" not in saved and "<!--" not in saved and "-->" not in saved
    assert "Classic mode: 11 out of 15" in saved and "inline" in saved and "Total: 96 out of 100" in saved
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert "| [alice](alice-grade.md) | 96 out of 100 | Classic mode (11/15) |" in summary  # read from the last footer


def test_report_without_a_footer_is_saved_unchanged(lab, monkeypatch):
    lab.student("alice")
    lab.replies["alice"] = "Looks fine.\n\n\n\n<!-- an ordinary comment -->\n  trailing  \n"
    args = ("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH))
    lab.run(*args)
    saved = (lab.reviews / "alice-grade.md").read_text(encoding="utf-8")
    monkeypatch.setattr(code_reviewer, "strip_footer", lambda report: report)
    lab.run(*args)
    assert saved == (lab.reviews / "alice-grade.md").read_text(encoding="utf-8")
    assert "Looks fine.\n\n\n\n<!-- an ordinary comment -->\n  trailing  \n" in saved


@pytest.mark.parametrize("text", ["", "plain text", "a\n\n\n\nb <!-- note --> c\n", "mentions nothing\n  indented\n"])
def test_strip_footer_leaves_other_text_alone(text):
    assert strip_footer(text) == text


@pytest.mark.parametrize("text", [
    "a\n<!-- grade-json: {\"total\": 1} -->",
    "a\n<!--grade-json:{} -->\nb",
    "a <!-- GRADE-JSON: {} --> b",
    "a\n<!-- grade-json: {\"total\": 1",
    "a\n<!-- grade-json: {\n\"rows\": []\n}\nb",
    "a\n<!-- grade-json: {} -->\n<!-- grade-json: {} -->\nb",
    "a\n<!-- grade-json: {\n<!-- grade-json: {} -->\nb",
    "a\ngrade-json is mentioned in prose\nb",
])
def test_strip_footer_never_leaves_part_of_it(text):
    cleaned = strip_footer(text)
    assert "grade-json" not in cleaned.lower()
    assert cleaned.startswith("a")


def test_strip_footer_keeps_the_text_around_the_footers():
    footer, *_ = footer_for()
    assert strip_footer(f"before\n\n{footer}\n\nafter") == "before\n\nafter"
    assert strip_footer(f"before\n{footer}") == "before"
    assert strip_footer(f"{footer}\nafter") == "\nafter"


# --- single-folder runs are unchanged ---

@pytest.fixture
def single(lab, tmp_path):
    folder = tmp_path / "proj"
    folder.mkdir()
    (folder / "app.py").write_text("print('hi')\n", encoding="utf-8")
    lab.replies["proj"] = "fine"
    return folder


def test_single_review_run_is_byte_for_byte_as_before(lab, single, capsys, tmp_path):
    out = tmp_path / "out.md"
    assert lab.run(str(single), "-o", str(out)) == 0
    assert out.read_text(encoding="utf-8") == f"{HEADER}\n\nfine"
    captured = capsys.readouterr()
    assert captured.out == f"{HEADER}\n\nfine\n"
    assert captured.err.endswith(f"\nSaved review to {out}\n")
    body = lab.calls[0]["body"]
    assert body["system"] == code_reviewer.SYSTEM_PROMPT
    assert body["messages"][0]["content"] == code_reviewer.build_user_message(single.resolve())
    assert lab.selections == 1


def test_single_grading_run_is_byte_for_byte_as_before(lab, single, capsys, tmp_path):
    rubric = tmp_path / "old.md"
    rubric.write_text("# Rubric\n\n## Scoring guide\n\n| Row | Part | Points |\n|---|---|---|\n"
                      "| Git workflow (15) | Not assessed by the agent | 15 |\n", encoding="utf-8")
    assert lab.run(str(single), "--rubric", str(rubric)) == 0
    saved = (lab.root / "reviews" / "proj-grade.md").read_text(encoding="utf-8")
    assert saved == f"{HEADER}\n\nfine"
    assert capsys.readouterr().out == f"{HEADER}\n\nfine\n"
    root = single.resolve()
    body = lab.calls[0]["body"]
    assert body["system"] == code_reviewer.GRADING_SYSTEM_PROMPT + code_reviewer.SCORING_GUIDE_PROMPT
    expected = (f"Grading rubric:\n{rubric.read_text(encoding='utf-8')}\n\n"
                f"{code_reviewer.build_grading_extras(root)}\n\n{code_reviewer.build_user_message(root)}")
    assert body["messages"][0]["content"] == expected


def test_single_run_with_the_real_rubric_never_asks_for_the_cohort_line(lab, single):
    assert lab.run(str(single), "--rubric", str(RUBRIC_PATH)) == 0
    assert "grade-json" not in lab.calls[0]["body"]["system"]
    saved = (lab.root / "reviews" / "proj-grade.md").read_text(encoding="utf-8")
    assert saved.startswith(f"{HEADER}\n\nfine\n\n## Git facts")


def test_analyze_codebase_defaults_to_no_cohort_line(single, lab):
    code_reviewer.analyze_codebase(str(single), RUBRIC, profile=PROFILE)
    code_reviewer.analyze_codebase(str(single), RUBRIC, profile=PROFILE, cohort_footer=False)
    assert lab.calls[0]["body"] == lab.calls[1]["body"]
