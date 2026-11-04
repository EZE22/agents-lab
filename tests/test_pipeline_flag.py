"""Tests for the --pipeline flag of the command line (MY-58).

python agents/code_reviewer.py FOLDER --rubric RUBRIC --pipeline grades one student with the four
agent pipeline, saves the report and the remark as two files, and prints the step log.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * main() is called for real, with a fake command line (sys.argv), fake profiles, a temporary
    project folder, and a fake model. No real model is called.
  * capsys is a pytest fixture that captures what the program prints. .out is standard output
    and .err is standard error.
  * Standard output carries only the remark, so it can be copied cleanly. Everything else
    (the step log, saved paths, messages) goes to standard error.
  * These tests fail on purpose right now, because the command line does not know --pipeline yet.
"""
import io
import sys
from pathlib import Path

import pytest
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

STRONG_KEY = "sk-FAKE-STRONG-1111"
CHEAP_KEY = "sk-FAKE-CHEAP-2222"


class FakeResponse:
    """What requests.post would return, with just the parts our code reads."""

    status_code = 200
    text = ""

    def __init__(self, text, stop_reason=None):
        self._data = {"content": [{"type": "text", "text": text}], "usage": {"input_tokens": 1, "output_tokens": 1}}
        if stop_reason:
            self._data["stop_reason"] = stop_reason

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def make_profile(name, deployment, key):
    return Profile(name=name, endpoint="https://example.test", deployment=deployment, keys=[("K", key)], api="anthropic")


class Lab:
    """A temporary project folder, fake profiles, a fake model, and a way to run main()."""

    def __init__(self, tmp_path):
        self.root = tmp_path / "project"          # where reviews/ is created
        self.root.mkdir()
        self.student = tmp_path / "student1"      # the folder being graded
        self.student.mkdir()
        (self.student / "game.py").write_text("print('hello from the student')\n", encoding="utf-8")
        self.report = "Total: 100 out of 100"     # what the fake grader answers
        self.report_stop_reason = None            # set to "max_tokens" to cut the grader off
        self.remark = REMARK                      # what the fake remark writer answers
        self.calls = []                           # one dict per model call: system, content, headers

    @property
    def reviews(self):
        return self.root / "reviews"


@pytest.fixture
def lab(monkeypatch, tmp_path):
    lab = Lab(tmp_path)
    profiles = {
        "default": make_profile("default", "strong-dep", STRONG_KEY),
        "cheap": make_profile("cheap", "cheap-dep", CHEAP_KEY),
    }

    def fake_post(url, headers=None, json=None, timeout=None):
        lab.calls.append({"system": json["system"], "content": json["messages"][0]["content"], "headers": headers})
        # The remark writer's rules start with this sentence, so it tells the two requests apart.
        if "You write a short remark" in json["system"]:
            return FakeResponse(lab.remark)
        return FakeResponse(lab.report, lab.report_stop_reason)

    monkeypatch.setattr(code_reviewer, "PROJECT_ROOT", lab.root)
    monkeypatch.setattr(code_reviewer, "load_profiles", lambda: profiles)
    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))  # StringIO is never a terminal, so no menus appear
    return lab


@pytest.fixture
def run(monkeypatch):
    """Run main() with a fake command line and return its exit code."""
    def run_main(*argv):
        monkeypatch.setattr(sys, "argv", ["code_reviewer", *argv])
        return code_reviewer.main()

    return run_main


def pipeline_args(lab, *extra):
    return (str(lab.student), "--rubric", str(RUBRIC_PATH), "--pipeline", *extra)


# --- the happy path ---

def test_it_saves_the_report_and_the_remark_as_two_files(lab, run):
    assert run(*pipeline_args(lab)) == 0
    report = (lab.reviews / "student1-grade.md").read_text(encoding="utf-8")
    # Same first line as the single command, naming the grader's model.
    assert report.startswith("Model: profile=default")
    assert "strong-dep" in report.splitlines()[0]
    assert "Total: 100 out of 100" in report
    # The remark file holds only the text to paste: no labels, headings or notes.
    assert (lab.reviews / "student1-remark.txt").read_text(encoding="utf-8") == REMARK


def test_standard_output_carries_only_the_remark(lab, run, capsys):
    run(*pipeline_args(lab))
    assert capsys.readouterr().out.strip() == REMARK


def test_the_step_log_and_saved_paths_go_to_standard_error(lab, run, capsys):
    run(*pipeline_args(lab, "--remark-profile", "cheap"))
    err = capsys.readouterr().err
    for agent in ("files reader", "git history reader", "grader", "report writer"):
        assert agent in err
    assert "no model" in err                        # the two readers
    assert "strong-dep" in err and "cheap-dep" in err
    assert "student1-grade.md" in err and "student1-remark.txt" in err


def test_the_output_option_moves_the_report_and_puts_the_remark_beside_it(lab, run, tmp_path):
    out = tmp_path / "elsewhere" / "custom.md"
    assert run(*pipeline_args(lab, "-o", str(out))) == 0
    assert out.is_file()
    assert (tmp_path / "elsewhere" / "custom-remark.txt").read_text(encoding="utf-8") == REMARK


# --- profiles and keys ---

def test_the_remark_writer_uses_its_own_profile_when_asked(lab, run):
    run(*pipeline_args(lab, "--remark-profile", "cheap"))
    grader_call, remark_call = lab.calls
    assert STRONG_KEY in str(grader_call["headers"])
    assert CHEAP_KEY in str(remark_call["headers"])


def test_without_a_remark_profile_the_remark_writer_uses_the_graders(lab, run):
    run(*pipeline_args(lab))
    assert all(STRONG_KEY in str(call["headers"]) for call in lab.calls)
    assert len(lab.calls) == 2


def test_an_unknown_remark_profile_is_refused_before_any_model_call(lab, run, capsys):
    assert run(*pipeline_args(lab, "--remark-profile", "nope")) == 1
    assert capsys.readouterr().err.strip()   # some message explains why
    assert lab.calls == []


# --- wrong flag combinations ---

def test_pipeline_needs_a_rubric(lab, run, capsys):
    assert run(str(lab.student), "--pipeline") == 1
    assert "--pipeline needs --rubric" in capsys.readouterr().err
    assert lab.calls == []


def test_pipeline_needs_a_folder(lab, run, capsys):
    assert run("--rubric", str(RUBRIC_PATH), "--pipeline") == 1
    assert "--pipeline needs a folder" in capsys.readouterr().err
    assert lab.calls == []


def test_pipeline_cannot_be_combined_with_cohort(lab, run, capsys):
    assert run("--rubric", str(RUBRIC_PATH), "--pipeline", "--cohort", str(lab.student.parent)) == 1
    assert "--pipeline cannot be combined with --cohort" in capsys.readouterr().err
    assert lab.calls == []


def test_remark_profile_only_works_with_pipeline(lab, run, capsys):
    assert run(str(lab.student), "--rubric", str(RUBRIC_PATH), "--remark-profile", "cheap") == 1
    assert "--remark-profile only works with --pipeline" in capsys.readouterr().err
    assert lab.calls == []


# --- a step stops the run ---

def test_a_missing_folder_gives_exit_code_1_and_saves_nothing(lab, run, capsys):
    missing = lab.student.parent / "does-not-exist"
    assert run(str(missing), "--rubric", str(RUBRIC_PATH), "--pipeline") == 1
    assert "path does not exist" in capsys.readouterr().err
    assert not lab.reviews.exists()
    assert lab.calls == []


def test_a_report_cut_off_is_saved_with_its_warning_but_no_remark_is_written(lab, run, capsys):
    lab.report_stop_reason = "max_tokens"
    assert run(*pipeline_args(lab)) == 1
    assert "cut off" in (lab.reviews / "student1-grade.md").read_text(encoding="utf-8")
    assert not (lab.reviews / "student1-remark.txt").exists()
    assert "Stopped at step 3" in capsys.readouterr().err
    assert len(lab.calls) == 1   # no money is spent writing a remark from a half report


def test_a_remark_that_breaks_a_rule_is_saved_for_the_instructor_to_fix_and_exits_with_1(lab, run, capsys):
    lab.remark = "**Well done.** " + REMARK   # Markdown does not render in the Remark box
    assert run(*pipeline_args(lab)) == 1
    assert (lab.reviews / "student1-grade.md").is_file()
    assert (lab.reviews / "student1-remark.txt").read_text(encoding="utf-8").startswith("**Well done.**")
    assert "Markdown" in capsys.readouterr().err


# --- the flag is optional ---

def test_without_the_flag_the_command_works_as_before(lab, run):
    assert run(str(lab.student), "--rubric", str(RUBRIC_PATH)) == 0
    assert (lab.reviews / "student1-grade.md").is_file()
    assert not (lab.reviews / "student1-remark.txt").exists()
    assert len(lab.calls) == 1   # the single command makes one model call
