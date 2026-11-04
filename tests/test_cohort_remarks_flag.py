"""Tests for --remarks in cohort mode (MY-40, step 3 part B).

python -m agents.code_reviewer --cohort FOLDER --rubric RUBRIC --remarks grades every student as
before and then writes one short remark per graded student, saved as <student>-remark.txt next to the
report. The summary gets a Remark column. Without --remarks nothing changes: same files, same calls.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * main() is called for real, with a fake command line, fake profiles, a temporary project folder
    and a fake model. No real model is called.
  * The fake model sees two kinds of request. A grading request carries a "Folder tree:" line naming the
    student. A remark request has the remark writer's rules in its system prompt. The fake tells them
    apart and answers each one from a table the test sets up.
  * capsys is a pytest fixture that captures what the program prints (.err is standard error).
  * These tests fail on purpose right now, because the command line does not know --remarks yet.
"""
import io
import re
import sys
from pathlib import Path

import pytest
import requests
from foundry_client.config import Profile

from agents import code_reviewer

RUBRIC_PATH = Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md"

# A remark that follows every rule: plain text, 100 to 150 words, no score, no link, no name.
REMARK = (
    "You built a working number guessing game with a clear secret number, helpful hints, and a loop "
    "that keeps asking until the guess is right. Your handling of letters and blank input worked well, "
    "and your pull requests kept the Git history organised across three separate features. Points were "
    "lost mainly in two places. The difficulty menu was only partly present, so the full marks for that "
    "part were not earned, and a few commit messages were too vague to show what changed. The project "
    "also had no virtual environment folder ignored by Git, which cost a small number of points. Overall "
    "this is a solid piece of work with a good structure, and the strongest parts were the input checks "
    "and the pull request habit."
)

# Cohort mode asks the grader to end each report with this machine readable line.
FOOTER = '<!-- grade-json: {"total": 100, "out_of": 100, "rows": []} -->'

STRONG = Profile(name="default", endpoint="https://example.test", deployment="strong-dep",
                 keys=[("K", "sk-FAKE-STRONG-1111")], api="anthropic")
CHEAP = Profile(name="cheap", endpoint="https://example.test", deployment="cheap-dep",
                keys=[("K", "sk-FAKE-CHEAP-2222")], api="anthropic")


class FakeResponse:
    """What requests.post would return, with just the parts our code reads."""

    status_code = 200
    text = ""

    def __init__(self, text):
        self._data = {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def grade_report_for(student):
    """The fake grader's answer. It names the student so the remark request can be traced back."""
    return f"Report for {student}\n\nTotal: 100 out of 100\n\n{FOOTER}"


@pytest.fixture
def lab(monkeypatch, tmp_path):
    class Lab:
        root = tmp_path / "project"
        cohort = tmp_path / "cohort1"
        calls = []              # one dict per model call: kind ("grade" or "remark"), student, key, content
        remark_replies = {}     # student -> remark text, or an exception to raise

        def run(self, *argv):
            monkeypatch.setattr(sys, "argv", ["code_reviewer", *argv])
            return code_reviewer.main()

        def student(self, name, git=True):
            folder = self.cohort / name
            folder.mkdir(parents=True)
            (folder / "guess.py").write_text("print('hi')\n", encoding="utf-8")
            if git:
                (folder / ".git").mkdir()

        @property
        def reviews(self):
            return self.root / "reviews" / self.cohort.name

        def kinds(self, kind):
            return [c for c in self.calls if c["kind"] == kind]

    lab = Lab()
    lab.root.mkdir()
    lab.cohort.mkdir()
    lab.calls = []
    lab.remark_replies = {}

    def fake_select(profiles, name=None, interactive=False, **kwargs):
        if name == "cheap":
            return CHEAP, 0, ""
        if name == "nope":
            return None, 0, "Error: no profile named nope."
        return STRONG, 0, ""

    def fake_post(url, headers=None, json=None, timeout=None):
        content = json["messages"][0]["content"]
        key = headers["x-api-key"]
        if "You write a short remark" in json["system"]:
            student = re.search(r"Report for (\S+)", content).group(1)
            lab.calls.append({"kind": "remark", "student": student, "key": key, "content": content})
            reply = lab.remark_replies.get(student, REMARK)
        else:
            student = re.search(r"Folder tree:\n([^\n]*)/\n", content).group(1)
            lab.calls.append({"kind": "grade", "student": student, "key": key, "content": content})
            reply = grade_report_for(student)
        if isinstance(reply, BaseException):
            raise reply
        return FakeResponse(reply)

    monkeypatch.setattr(code_reviewer, "PROJECT_ROOT", lab.root)
    monkeypatch.setattr(code_reviewer, "load_profiles", lambda: {"default": STRONG, "cheap": CHEAP})
    monkeypatch.setattr(code_reviewer, "select_profile", fake_select)
    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    return lab


def cohort_args(lab, *extra):
    return ("--cohort", str(lab.cohort), "--rubric", str(RUBRIC_PATH), *extra)


# --- the happy path ---

def test_each_graded_student_gets_a_remark_file_and_the_summary_says_written(lab):
    lab.student("alice")
    lab.student("bob")
    assert lab.run(*cohort_args(lab, "--remarks")) == 0
    for name in ("alice", "bob"):
        assert (lab.reviews / f"{name}-grade.md").is_file()
        assert (lab.reviews / f"{name}-remark.txt").read_text(encoding="utf-8") == REMARK
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert "| Remark |" in summary
    assert [line.endswith("| written |") for line in summary.splitlines() if line.startswith("| [")] == [True, True]


def test_the_remark_writer_never_sees_the_grade_footer(lab):
    lab.student("alice")
    lab.run(*cohort_args(lab, "--remarks"))
    (remark_call,) = lab.kinds("remark")
    assert "grade-json" not in remark_call["content"]
    assert "Report for alice" in remark_call["content"]


def test_a_student_with_no_git_folder_gets_no_remark_and_costs_no_remark_call(lab):
    lab.student("alice")
    lab.student("carol", git=False)
    lab.run(*cohort_args(lab, "--remarks"))
    assert [c["student"] for c in lab.kinds("remark")] == ["alice"]
    assert not (lab.reviews / "carol-remark.txt").exists()


# --- without the flag nothing changes ---

def test_without_remarks_there_are_no_remark_files_no_extra_calls_and_no_remark_column(lab):
    lab.student("alice")
    lab.student("bob")
    assert lab.run(*cohort_args(lab)) == 0
    assert lab.kinds("remark") == []
    assert len(lab.kinds("grade")) == 2
    assert not list(lab.reviews.glob("*-remark.txt"))
    assert "Remark" not in (lab.reviews / "summary.md").read_text(encoding="utf-8")


# --- a remark problem never stops the run or changes a grade ---

def test_a_remark_that_fails_is_listed_and_the_run_goes_on_with_exit_code_1(lab, capsys):
    lab.student("alice")
    lab.student("bob")
    lab.student("carol")
    lab.remark_replies["bob"] = requests.ConnectionError("boom")
    assert lab.run(*cohort_args(lab, "--remarks")) == 1
    err = capsys.readouterr().err
    assert "bob" in err and "remark not written" in err
    # The reports are all saved, and the other students still got their remarks.
    assert all((lab.reviews / f"{n}-grade.md").is_file() for n in ("alice", "bob", "carol"))
    assert (lab.reviews / "alice-remark.txt").is_file() and (lab.reviews / "carol-remark.txt").is_file()
    assert not (lab.reviews / "bob-remark.txt").exists()
    summary = (lab.reviews / "summary.md").read_text(encoding="utf-8")
    assert [line for line in summary.splitlines() if "[bob]" in line][0].count("not written") == 1


def test_a_remark_that_breaks_a_rule_is_saved_but_listed_for_the_instructor(lab, capsys):
    lab.student("alice")
    lab.remark_replies["alice"] = "**Well done.** " + REMARK   # Markdown does not render in the Remark box
    assert lab.run(*cohort_args(lab, "--remarks")) == 1
    assert (lab.reviews / "alice-remark.txt").read_text(encoding="utf-8").startswith("**Well done.**")
    assert "remark needs instructor check" in capsys.readouterr().err
    assert "needs instructor check" in (lab.reviews / "summary.md").read_text(encoding="utf-8")


# --- profiles ---

def test_the_remark_writer_can_use_its_own_profile(lab):
    lab.student("alice")
    lab.run(*cohort_args(lab, "--remarks", "--remark-profile", "cheap"))
    assert {c["key"] for c in lab.kinds("grade")} == {"sk-FAKE-STRONG-1111"}
    assert {c["key"] for c in lab.kinds("remark")} == {"sk-FAKE-CHEAP-2222"}


def test_without_a_remark_profile_the_remark_writer_uses_the_graders_profile(lab):
    lab.student("alice")
    lab.run(*cohort_args(lab, "--remarks"))
    assert {c["key"] for c in lab.calls} == {"sk-FAKE-STRONG-1111"}


def test_an_unknown_remark_profile_is_refused_before_any_model_call(lab, capsys):
    lab.student("alice")
    assert lab.run(*cohort_args(lab, "--remarks", "--remark-profile", "nope")) == 1
    assert "no profile named nope" in capsys.readouterr().err
    assert lab.calls == []


# --- wrong flag combinations ---

def test_remarks_only_work_with_cohort(lab, capsys):
    lab.student("alice")
    assert lab.run(str(lab.cohort / "alice"), "--rubric", str(RUBRIC_PATH), "--remarks") == 1
    assert "--remarks only works with --cohort" in capsys.readouterr().err
    assert lab.calls == []


def test_remark_profile_alone_is_still_refused(lab, capsys):
    lab.student("alice")
    assert lab.run(*cohort_args(lab, "--remark-profile", "cheap")) == 1
    assert "--remark-profile only works with --pipeline or --remarks" in capsys.readouterr().err
    assert lab.calls == []
