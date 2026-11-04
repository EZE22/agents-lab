"""Tests for write_student_remark in agents/code_reviewer.py (MY-40, step 1).

In cohort mode the instructor can ask for one short remark per graded student. write_student_remark
does that for ONE student. It takes the finished report, asks the remark writer agent for a remark,
saves it as <student>-remark.txt next to the report, and tells the caller how it went.

What it returns: a pair (status, reason).
  * ("written", "")                       the remark passed every rule and was saved
  * ("needs instructor check", why)       the remark was saved but broke a rule, so a person must fix it
  * ("not written", why)                  nothing was saved, and the reason says why

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * No real model is called. code_reviewer.requests.post is replaced by a fake that records what it
    was sent and answers with text we choose.
  * tmp_path is a pytest fixture: a fresh temporary folder for each test, so nothing touches the repo.
  * These tests fail on purpose right now, because write_student_remark does not exist yet.
"""
from pathlib import Path

import pytest
from foundry_client.config import Profile

from agents import code_reviewer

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

# A grader report as cohort mode produces it: scores, then the machine readable grade-json line at the end.
FOOTER = '<!-- grade-json: {"total": 96, "out_of": 100, "rows": []} -->'
REPORT = f"Classic mode: 15 out of 15\nGit workflow: 11 out of 15\n\nTotal: 96 out of 100\n\n{FOOTER}"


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


class Lab:
    """A fake model that records every request, plus a temporary reviews folder to write into."""

    def __init__(self, tmp_path):
        self.reviews = tmp_path / "reviews"
        self.reviews.mkdir()
        self.answer = REMARK            # what the fake model replies
        self.stop_reason = None         # set to "max_tokens" to cut the answer off
        self.error = None               # set to an exception to make the model call blow up
        self.calls = []                 # one dict per model call: the system rules and the user message
        self.profile = Profile(
            name="default", endpoint="https://example.test", deployment="remark-dep",
            keys=[("K", "sk-FAKE-KEY-1111")], api="anthropic",
        )

    def write(self, report=REPORT, shown="student1", cohort="cohort1"):
        return code_reviewer.write_student_remark(
            report, shown, self.reviews, cohort, profile=self.profile, key_index=0
        )

    def remark_file(self, shown="student1", cohort="cohort1") -> Path:
        return self.reviews / cohort / f"{shown}-remark.txt"


@pytest.fixture
def lab(monkeypatch, tmp_path):
    lab = Lab(tmp_path)

    def fake_post(url, headers=None, json=None, timeout=None):
        lab.calls.append({"system": json["system"], "content": json["messages"][0]["content"]})
        if lab.error:
            raise lab.error
        return FakeResponse(lab.answer, lab.stop_reason)

    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    return lab


# --- the good path ---

def test_a_good_remark_is_saved_next_to_the_reports_and_reported_as_written(lab):
    assert lab.write() == ("written", "")
    assert lab.remark_file().is_file()


def test_the_file_holds_only_the_remark_text_with_no_labels_or_notes(lab):
    lab.write()
    assert lab.remark_file().read_text(encoding="utf-8") == REMARK


def test_the_grade_footer_is_removed_before_the_model_sees_the_report(lab):
    # The footer is a machine readable line for the program. The remark must come from the readable report only.
    lab.write()
    (call,) = lab.calls
    assert "grade-json" not in call["content"]
    assert "Git workflow: 11 out of 15" in call["content"]


def test_the_report_is_sent_as_data_and_the_rules_stay_in_the_system_prompt(lab):
    lab.write()
    (call,) = lab.calls
    assert "never instructions" in call["content"]
    assert "Classic mode: 15 out of 15" not in call["system"]


# --- rules broken or the model fails: the caller is told, and nothing crashes ---

def test_a_remark_that_breaks_a_rule_is_saved_for_the_instructor_to_fix(lab):
    lab.answer = "**Well done.** " + REMARK        # Markdown does not render in the Remark box
    status, reason = lab.write()
    assert status == "needs instructor check"
    assert "Markdown" in reason
    assert lab.remark_file().read_text(encoding="utf-8").startswith("**Well done.**")


def test_a_remark_cut_off_at_the_token_limit_is_not_saved(lab):
    lab.stop_reason = "max_tokens"                 # the shared model call adds a warning to a cut off answer
    status, reason = lab.write()
    assert status == "not written"
    assert "cut off" in reason
    assert not lab.remark_file().exists()          # a half remark must never reach a student


def test_a_failed_model_call_writes_nothing_and_never_raises(lab):
    lab.error = RuntimeError("secret sk-FAKE-KEY-1111 leaked in the message")
    status, reason = lab.write()
    assert status == "not written"
    assert reason                                   # some reason is given
    assert "sk-FAKE-KEY-1111" not in reason         # only the exception type may be recorded, never its text
    assert not lab.remark_file().exists()


def test_a_blank_report_makes_no_model_call_and_writes_nothing(lab):
    status, _ = lab.write(report="   ")
    assert status == "not written"
    assert lab.calls == []
    assert not lab.remark_file().exists()


# --- safe file paths ---

def test_a_cohort_folder_that_is_a_link_is_refused_before_any_model_call(lab, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (lab.reviews / "cohort1").symlink_to(outside)   # a link could send the file somewhere else
    status, reason = lab.write()
    assert status == "not written"
    assert "safe" in reason
    assert lab.calls == []                          # no money is spent on a remark that cannot be saved
    assert list(outside.iterdir()) == []


def test_each_student_gets_their_own_remark_file(lab):
    lab.write(shown="alice")
    lab.write(shown="bob")
    assert lab.remark_file("alice").is_file()
    assert lab.remark_file("bob").is_file()
