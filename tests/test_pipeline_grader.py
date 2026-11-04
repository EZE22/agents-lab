"""Tests for the pipeline grader agent (MY-54, step 3).

The pipeline grader is the third stage of the grading pipeline and the only one that calls a model.
It grades the text it receives from the earlier steps (code, then the Git fact sheet). It is
created with the project folder, but only to read the cheap .gitignore and venv facts. It never
re-reads the student's code or Git history.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * No real model is called. The "posted" fixture swaps the HTTP call for a fake that records
    the request body, so a test can look at exactly what would have been sent.
  * The two MARKER strings prove where text comes from: one lives only in the folder, one only in
    the pipeline text. A marker that shows up in the request tells us where the grader read it.
  * These tests fail on purpose right now, because PipelineGraderAgent does not exist yet.
"""
from pathlib import Path

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK, Agent, AgentResult
from utils.git_facts import GitFacts, render_fact_sheet

# This name does not exist yet. Importing it is what makes the whole file fail with ImportError
# until we add PipelineGraderAgent to agents/code_agents.py.
from agents.code_agents import PipelineGraderAgent

RUBRIC = (Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md").read_text(encoding="utf-8")

FOLDER_ONLY_MARKER = "FOLDER-ONLY-MARKER"
TEXT_ONLY_MARKER = "TEXT-ONLY-MARKER"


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


@pytest.fixture
def folder(tmp_path):
    """A student folder. Its code holds a marker that must NOT reach the model, because the
    grader is supposed to use the pipeline text, not read the folder again."""
    (tmp_path / "main.py").write_text(f"print('{FOLDER_ONLY_MARKER}')\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("SECRET-IGNORE-LINE\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    return tmp_path


def pipeline_text():
    """The text the grader receives: the code section, then the Git fact sheet."""
    facts = GitFacts(
        assessed=True, main_branch="main", branches=["main", "classic-mode"], commit_count=3,
        commit_subjects=["Initial commit", "Add secret number", "Add hints"],
        pr_merges=[{"pr": 1, "branch": "classic-mode"}],
    )
    return f"Folder tree:\nmain.py\n\nFile excerpts:\n--- main.py ---\nprint('{TEXT_ONLY_MARKER}')\n\n" + render_fact_sheet(facts)


def sent_content(posted):
    return posted[0]["messages"][0]["content"]


# --- the agent itself ---

def test_it_follows_the_shared_agent_interface(folder):
    agent = PipelineGraderAgent(RUBRIC, folder)
    assert isinstance(agent, Agent)
    assert agent.name == "grader"


def test_a_blank_rubric_is_refused(folder):
    with pytest.raises(ValueError):
        PipelineGraderAgent("   ", folder)


def test_a_good_run_gives_an_ok_result_with_the_report(posted, profile, folder):
    result = PipelineGraderAgent(RUBRIC, folder).run(pipeline_text(), profile=profile)
    assert isinstance(result, AgentResult)
    assert result.status == STATUS_OK
    assert "Total: 100 out of 100" in result.text
    assert "## Git facts behind the Git workflow score" in result.text
    assert result.model == "dep"
    assert result.errors == []
    # The source is the folder, not the huge pipeline text.
    assert result.sources == [str(folder)]


# --- where the model's input comes from ---

def test_it_grades_the_pipeline_text_and_does_not_read_the_code_again(posted, profile, folder):
    PipelineGraderAgent(RUBRIC, folder).run(pipeline_text(), profile=profile)
    content = sent_content(posted)
    assert TEXT_ONLY_MARKER in content
    assert FOLDER_ONLY_MARKER not in content


def test_it_adds_the_gitignore_and_venv_facts_from_the_folder(posted, profile, folder):
    PipelineGraderAgent(RUBRIC, folder).run(pipeline_text(), profile=profile)
    content = sent_content(posted)
    assert "SECRET-IGNORE-LINE" in content
    assert "A .venv or venv folder exists" in content


# --- failures become failed or needs-check results, never crashes ---

def test_a_missing_git_fact_sheet_is_a_failed_result_with_no_model_call(posted, profile, folder):
    # The Git history reader was left out of the pipeline, so there is no sheet in the text.
    result = PipelineGraderAgent(RUBRIC, folder).run("Folder tree:\nmain.py", profile=profile)
    assert result.status == STATUS_FAILED
    assert result.text == ""
    assert result.errors and result.errors[0].startswith("Error:")
    assert "Git" in result.errors[0]
    assert posted == []  # no money was spent


def test_a_missing_folder_is_a_failed_result_with_no_model_call(posted, profile, tmp_path):
    result = PipelineGraderAgent(RUBRIC, tmp_path / "does-not-exist").run(pipeline_text(), profile=profile)
    assert result.status == STATUS_FAILED
    assert any("path does not exist" in error for error in result.errors)
    assert posted == []


def test_a_report_cut_off_at_the_token_limit_needs_an_instructor_check(monkeypatch, profile, folder):
    monkeypatch.setattr(
        code_reviewer.requests, "post", lambda *a, **k: FakeResponse("Half a report.", stop_reason="max_tokens"),
    )
    result = PipelineGraderAgent(RUBRIC, folder).run(pipeline_text(), profile=profile)
    assert result.status == STATUS_NEEDS_CHECK
    assert "Half a report." in result.text
    assert result.errors == ["the report was cut off at the token limit"]


def test_an_unexpected_error_becomes_a_failed_result(monkeypatch, profile, folder):
    def explode(*args, **kwargs):
        raise ValueError("secret detail sk-FAKE-1234")

    monkeypatch.setattr(code_reviewer, "grade_text", explode)
    result = PipelineGraderAgent(RUBRIC, folder).run(pipeline_text(), profile=profile)
    assert result.status == STATUS_FAILED
    # Only the exception type is recorded, so a secret inside the message can never leak.
    assert result.errors == ["unexpected ValueError"]
    assert "sk-FAKE" not in repr(result)
