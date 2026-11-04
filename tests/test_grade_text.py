"""Tests for grading text that is already gathered (MY-54, step 2).

Today analyze_codebase reads the folder itself and then grades. In the pipeline the files reader
and the Git history reader have already gathered everything, so the grader must be able to grade
that text. grade_text is that function: same grading rules, no folder reading.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * No real model is called. The "posted" fixture swaps the HTTP call for a fake that records
    the request body, so a test can look at exactly what would have been sent.
  * The pipeline text is built by hand: a code section, then a Git fact sheet, like the real pipeline.
  * These tests fail on purpose right now, because code_reviewer.grade_text does not exist yet.
"""
import json
from pathlib import Path

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from utils.git_facts import GitFacts, not_assessed, render_fact_sheet

# The real rubric. Its Scoring guide has a Git row, so grading it needs Git facts.
RUBRIC_PATH = Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md"

# A rubric whose Git row is "Not assessed by the agent". Grading it needs no Git facts at all.
OLD_STYLE_RUBRIC = (
    "# Rubric\n\n## Scoring guide\n\n| Row | Part | Points |\n|---|---|---|\n"
    "| Git workflow (15) | Not assessed by the agent | 15 |\n"
)

# Stand in for the .gitignore and venv facts that build_grading_extras makes from the folder.
EXTRAS = "EXTRAS-TEXT: there is no top-level .gitignore."

CODE_TEXT = "Folder tree:\nmain.py\n\nFile excerpts:\n--- main.py ---\nprint('hello from the student')"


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


@pytest.fixture
def posted(monkeypatch):
    """Replace the HTTP post with a fake. The list it returns fills with each request body."""
    calls = []

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append(json)
        return FakeResponse("Total: 100 out of 100")

    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    return calls


@pytest.fixture
def profile():
    return Profile(name="default", endpoint="https://example.test", deployment="dep", keys=[("K", "sk-FAKE-1234")], api="anthropic")


def assessed_facts():
    return GitFacts(
        assessed=True, main_branch="main", branches=["main", "classic-mode"], commit_count=3,
        commit_subjects=["Initial commit", "Add secret number", "Add hints"],
        pr_merges=[{"pr": 1, "branch": "classic-mode"}],
    )


def pipeline_text(facts):
    """The text the grader receives: the files reader's text, then the Git fact sheet."""
    return CODE_TEXT + "\n\n" + render_fact_sheet(facts)


def rubric():
    return RUBRIC_PATH.read_text(encoding="utf-8")


# --- what is sent to the model ---

def test_it_sends_the_rubric_then_the_extras_then_the_pipeline_text(posted, profile):
    text = pipeline_text(assessed_facts())
    report, used = code_reviewer.grade_text(text, rubric(), EXTRAS, profile=profile)
    assert len(posted) == 1  # one request, one model call
    content = posted[0]["messages"][0]["content"]
    assert content.index("Grading rubric:") < content.index(EXTRAS) < content.index("print('hello from the student')")
    assert "Git fact sheet" in content
    # Like analyze_codebase, it returns the report and the profile it used.
    assert used is profile
    assert report.startswith("Total: 100 out of 100")


def test_an_assessed_sheet_selects_the_scored_git_rules_and_adds_the_git_notes(posted, profile):
    report, _ = code_reviewer.grade_text(pipeline_text(assessed_facts()), rubric(), EXTRAS, profile=profile)
    assert "row IS assessed" in posted[0]["system"]
    # The Git notes are written by the program, not the model, from the parsed facts.
    assert "## Git facts behind the Git workflow score" in report
    assert "classic-mode" in report


def test_a_not_assessed_sheet_selects_the_not_assessed_rules(posted, profile):
    text = pipeline_text(not_assessed("the folder has no .git folder, so there is no local Git history to read"))
    report, _ = code_reviewer.grade_text(text, rubric(), EXTRAS, profile=profile)
    assert "This is not a zero" in posted[0]["system"]
    assert "Git workflow was not assessed" in report


def test_the_cohort_footer_is_added_only_when_asked_for(posted, profile):
    text = pipeline_text(assessed_facts())
    code_reviewer.grade_text(text, rubric(), EXTRAS, profile=profile)
    code_reviewer.grade_text(text, rubric(), EXTRAS, profile=profile, cohort_footer=True)
    assert code_reviewer.COHORT_FOOTER_PROMPT not in posted[0]["system"]
    assert code_reviewer.COHORT_FOOTER_PROMPT in posted[1]["system"]


# --- a rubric that does not score Git needs no Git facts ---

def test_a_rubric_that_does_not_score_git_works_without_a_sheet(posted, profile):
    report, used = code_reviewer.grade_text(CODE_TEXT, OLD_STYLE_RUBRIC, EXTRAS, profile=profile)
    assert used is profile
    assert len(posted) == 1
    assert "Git fact sheet" not in posted[0]["messages"][0]["content"]
    assert "Git facts" not in report


# --- missing or damaged Git facts stop the grading before any model call ---

def test_a_git_rubric_with_no_sheet_is_an_error_and_makes_no_model_call(posted, profile):
    report, used = code_reviewer.grade_text(CODE_TEXT, rubric(), EXTRAS, profile=profile)
    # Same error convention as analyze_codebase: the report starts with "Error:" and no profile comes back.
    assert report.startswith(code_reviewer.ERROR_PREFIX)
    assert "Git" in report
    assert used is None
    assert posted == []  # no money was spent


def test_a_damaged_sheet_is_an_error_and_makes_no_model_call(posted, profile):
    header = render_fact_sheet(not_assessed("x")).split("\n")[0]
    damaged = CODE_TEXT + "\n\n" + header + "\n{not json"
    report, used = code_reviewer.grade_text(damaged, rubric(), EXTRAS, profile=profile)
    assert report.startswith(code_reviewer.ERROR_PREFIX)
    assert "damaged" in report
    assert used is None
    assert posted == []
