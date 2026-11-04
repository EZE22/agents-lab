"""The whole grading pipeline end to end (MY-17, proven in MY-54 step 4).

Three agents run in order through the orchestrator:
  1. files reader       (no model)  reads the code
  2. Git history reader (no model)  adds the Git fact sheet
  3. pipeline grader    (one model call)  grades everything against the rubric

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * Some tests build a REAL Git repository in a temporary folder, with real commits and merges.
  * No real model is called. The "posted" fixture swaps the HTTP call for a fake that records
    every request body, so the tests can count model calls and inspect what was sent.
  * Unlike the earlier files, these tests are expected to pass the first time: every piece already
    exists, so this file proves the pieces fit together.
"""
import os
import subprocess
from pathlib import Path

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK
from agents.code_agents import PipelineGraderAgent
from agents.files_reader import FilesReaderAgent
from agents.git_history_reader import GitHistoryReaderAgent
from agents.orchestrator import Step, run_pipeline

RUBRIC = (Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md").read_text(encoding="utf-8")

CODE_MARKER = "NUMBER-GAME-MARKER"

# Fixed names and dates so every test builds the same kind of repository.
GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test Student",
    "GIT_AUTHOR_EMAIL": "student@example.test",
    "GIT_COMMITTER_NAME": "Test Student",
    "GIT_COMMITTER_EMAIL": "student@example.test",
    "GIT_AUTHOR_DATE": "2024-01-01T12:00:00+00:00",
    "GIT_COMMITTER_DATE": "2024-01-01T12:00:00+00:00",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}


def git(repo, *args):
    """Run one real Git command inside the repo. check=True makes a failed command fail the test."""
    subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", *args],
        check=True, capture_output=True, env={**os.environ, **GIT_ENV},
    )


def commit(repo, message):
    """Make a real commit that changes the student's code file."""
    (repo / "game.py").write_text(f"print('{CODE_MARKER}')  # {message}\n", encoding="utf-8")
    git(repo, "add", "game.py")
    git(repo, "commit", "-m", message)


def pull_request(repo, number, branch, messages):
    """Branch off main, commit, and merge back the way GitHub does a pull request."""
    git(repo, "checkout", "-b", branch)
    for message in messages:
        commit(repo, message)
    git(repo, "checkout", "main")
    git(repo, "merge", "--no-ff", "-m", f"Merge pull request #{number} from student/{branch}", branch)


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


def make_profile(deployment):
    return Profile(name=deployment, endpoint="https://example.test", deployment=deployment, keys=[("K", "sk-FAKE-1234")], api="anthropic")


@pytest.fixture
def cheap():
    return make_profile("cheap-dep")


@pytest.fixture
def strong():
    return make_profile("strong-dep")


@pytest.fixture
def repo(tmp_path):
    """A student project with real history: an initial commit and three merged pull requests."""
    folder = tmp_path / "student"
    folder.mkdir()
    git(folder, "init", "-b", "main")
    commit(folder, "Initial commit")
    pull_request(folder, 1, "classic-mode", ["Add secret number", "Add hints"])
    pull_request(folder, 2, "validation", ["Reject letters", "Reject blank input"])
    pull_request(folder, 3, "difficulty", ["Add difficulty menu", "Show attempts left"])
    return folder


def grading_steps(folder, cheap, strong):
    """The three grading steps for one student. The readers use the cheap profile, the grader the strong one."""
    return [
        Step(FilesReaderAgent(), cheap),
        Step(GitHistoryReaderAgent(folder), cheap),
        Step(PipelineGraderAgent(RUBRIC, folder), strong),
    ]


# --- the happy path ---

def test_one_run_grades_a_student_and_only_the_grader_calls_a_model(repo, posted, cheap, strong):
    pipeline = run_pipeline(grading_steps(repo, cheap, strong), str(repo))
    assert pipeline.status == STATUS_OK
    assert pipeline.stopped_at is None
    # Three steps, but exactly ONE model call: the readers are free.
    assert len(posted) == 1
    assert "Total: 100 out of 100" in pipeline.text
    # The Git notes are written by the program from the real history.
    assert "## Git facts behind the Git workflow score" in pipeline.text
    assert "Main branch: `main`" in pipeline.text


def test_the_log_shows_which_model_handled_each_step(repo, posted, cheap, strong):
    pipeline = run_pipeline(grading_steps(repo, cheap, strong), str(repo))
    assert pipeline.log == [
        {"step": 1, "agent": "files reader", "model": "no model", "status": STATUS_OK},
        {"step": 2, "agent": "git history reader", "model": "no model", "status": STATUS_OK},
        {"step": 3, "agent": "grader", "model": "strong-dep", "status": STATUS_OK},
    ]


def test_the_model_receives_the_rubric_the_real_code_and_the_real_git_facts(repo, posted, cheap, strong):
    run_pipeline(grading_steps(repo, cheap, strong), str(repo))
    content = posted[0]["messages"][0]["content"]
    assert "Grading rubric:" in content
    assert "Folder tree:" in content
    assert CODE_MARKER in content
    assert "Git fact sheet" in content
    assert '"pr_merged_branch_count": 3' in content


# --- the pipeline grades exactly like the single command ---

def test_the_pipeline_gives_the_same_report_and_rules_as_analyze_codebase(repo, posted, cheap, strong):
    pipeline = run_pipeline(grading_steps(repo, cheap, strong), str(repo))
    report, _ = code_reviewer.analyze_codebase(str(repo), RUBRIC, profile=strong)
    # posted[0] came from the pipeline, posted[1] from the single command.
    assert posted[0]["system"] == posted[1]["system"]
    assert pipeline.text == report


# --- Git cannot be assessed ---

def test_a_student_without_git_is_still_graded_with_the_git_row_not_assessed(tmp_path, posted, cheap, strong):
    folder = tmp_path / "plain"
    folder.mkdir()
    (folder / "game.py").write_text(f"print('{CODE_MARKER}')\n", encoding="utf-8")
    pipeline = run_pipeline(grading_steps(folder, cheap, strong), str(folder))
    assert pipeline.status == STATUS_OK
    assert "This is not a zero" in posted[0]["system"]
    assert "Git workflow was not assessed" in pipeline.text


# --- the pipeline stops, and spends nothing it should not ---

def test_a_missing_student_folder_stops_at_step_1_with_no_model_call(tmp_path, posted, cheap, strong):
    missing = tmp_path / "does-not-exist"
    pipeline = run_pipeline(grading_steps(missing, cheap, strong), str(missing))
    assert pipeline.status == STATUS_FAILED
    assert pipeline.stopped_at == 1
    assert len(pipeline.results) == 1  # steps 2 and 3 never ran
    assert posted == []


def test_leaving_out_the_git_reader_stops_at_the_grader_with_no_model_call(repo, posted, cheap, strong):
    steps = [Step(FilesReaderAgent(), cheap), Step(PipelineGraderAgent(RUBRIC, repo), strong)]
    pipeline = run_pipeline(steps, str(repo))
    assert pipeline.status == STATUS_FAILED
    assert pipeline.stopped_at == 2
    assert "Git" in pipeline.message
    assert posted == []  # the grader refused before spending anything


def test_a_report_cut_off_at_the_token_limit_stops_the_pipeline_for_an_instructor_check(repo, monkeypatch, cheap, strong):
    monkeypatch.setattr(
        code_reviewer.requests, "post", lambda *a, **k: FakeResponse("Half a report.", stop_reason="max_tokens"),
    )
    pipeline = run_pipeline(grading_steps(repo, cheap, strong), str(repo))
    assert pipeline.status == STATUS_NEEDS_CHECK
    assert pipeline.stopped_at == 3
    # The partial report is kept so the instructor can look at it.
    assert "Half a report." in pipeline.results[-1].text
