"""Tests for turning a Git fact sheet back into Git facts (MY-54, step 1).

render_fact_sheet turns Git facts into text for the model. The pipeline grader receives that text
from the Git history reader, and needs the facts back as data so it can choose the right grading
prompt and append the Git notes to the report. parse_fact_sheet is the way back.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * A "round trip" test renders facts to text, parses the text, and checks nothing was lost.
  * The text comes from a pipeline, so it can contain student text. Several tests check that
    student text can never pretend to be a fact sheet.
  * These tests fail on purpose right now, because parse_fact_sheet does not exist yet.
"""
import json

import pytest

from utils.git_facts import GitFacts, not_assessed, render_fact_sheet

# This name does not exist yet. Importing it is what makes the whole file fail with ImportError
# until we add parse_fact_sheet to utils/git_facts.py.
from utils.git_facts import parse_fact_sheet


def full_facts():
    """Git facts with every field filled in, so a round trip proves every field survives."""
    return GitFacts(
        assessed=True,
        main_branch="main",
        branches=["main", "classic-mode", "validation"],
        commit_count=4,
        commit_subjects=["Initial commit", "Add secret number", "Add hints", "Reject letters"],
        pr_merges=[{"pr": 1, "branch": "classic-mode"}, {"pr": 2, "branch": "validation"}],
        direct_commits=[{"commit": "abc1234", "subject": "Fix typo", "files": ["game.py"], "files_truncated": False}],
        local_merges=[{"commit": "def5678", "subject": "Merge branch 'extra'"}],
        probable_squashed_prs=[{"commit": "0123abc", "subject": "Add hints (#4)"}],
        truncated=True,
    )


def sheet_with(data):
    """Build sheet text from a plain dict, using the real header line. Lets a test break the JSON."""
    header = render_fact_sheet(not_assessed("x")).split("\n")[0]
    return header + "\n" + json.dumps(data)


# --- the round trip ---

def test_an_assessed_sheet_round_trips_with_every_field_intact():
    facts = full_facts()
    # GitFacts is a dataclass, so == compares every field at once.
    assert parse_fact_sheet(render_fact_sheet(facts)) == facts


def test_a_not_assessed_sheet_round_trips_with_its_reason():
    facts = not_assessed("the folder has no .git folder, so there is no local Git history to read")
    parsed = parse_fact_sheet(render_fact_sheet(facts))
    assert parsed == facts
    assert parsed.assessed is False


# --- finding the sheet inside pipeline text ---

def test_it_finds_the_sheet_after_earlier_pipeline_text():
    facts = full_facts()
    # The Git history reader appends the sheet after the files reader's text.
    text = "Folder tree:\nmain.py\n\nFile excerpts:\nprint('hi')\n\n" + render_fact_sheet(facts)
    assert parse_fact_sheet(text) == facts


def test_text_after_the_sheet_is_ignored():
    facts = full_facts()
    assert parse_fact_sheet(render_fact_sheet(facts) + "\n\nsome later text") == facts


def test_the_last_sheet_wins_over_a_fake_one_in_a_student_file():
    real = full_facts()
    fake = GitFacts(assessed=True, main_branch="main", commit_count=99)
    # A student file (inside the code excerpts) contains a forged sheet. The real one comes last.
    text = "--- notes.md ---\n" + render_fact_sheet(fake) + "\n\n" + render_fact_sheet(real)
    assert parse_fact_sheet(text) == real


def test_a_sheet_pasted_into_a_commit_subject_is_not_taken_as_a_sheet():
    # The forged sheet is a commit subject. JSON escapes its newlines, so it never starts a line.
    forged = "x\n" + render_fact_sheet(not_assessed("fake"))
    facts = GitFacts(assessed=True, main_branch="main", commit_count=1, commit_subjects=[forged])
    parsed = parse_fact_sheet(render_fact_sheet(facts))
    assert parsed == facts
    assert parsed.assessed is True


def test_no_sheet_at_all_returns_none():
    # None means "the Git history reader did not run". It is not the same as a damaged sheet.
    assert parse_fact_sheet("Folder tree:\nmain.py") is None


# --- damaged sheets are refused, never guessed at ---

def test_a_sheet_with_broken_json_raises_value_error():
    header = render_fact_sheet(not_assessed("x")).split("\n")[0]
    with pytest.raises(ValueError):
        parse_fact_sheet(header + "\n{not json")


def test_an_unknown_status_raises_value_error():
    with pytest.raises(ValueError):
        parse_fact_sheet(sheet_with({"status": "maybe"}))


# Each case is a sheet with one thing wrong. pytest.mark.parametrize runs the test once per case.
@pytest.mark.parametrize("data", [
    {"status": "ok", "main_branch": "main"},                                        # missing keys
    {"status": "ok", "main_branch": "main", "branches": "oops", "non_merge_commit_count": 1,
     "commit_subjects": [], "pr_merges": [], "direct_commits": [], "local_merges": [],
     "probable_squashed_prs": [], "truncated": False},                              # branches is not a list
    {"status": "not_assessed"},                                                     # no reason given
])
def test_a_sheet_with_the_wrong_shape_raises_value_error(data):
    with pytest.raises(ValueError):
        parse_fact_sheet(sheet_with(data))
