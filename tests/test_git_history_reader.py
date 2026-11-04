"""Tests for the Git history reader agent (MY-53).

The Git history reader is the second stage of the grading pipeline. It reads a student's Git
history and appends the Git fact sheet to the text it receives, so the grader can score the Git
workflow row without any hand scoring. It makes NO model call.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * Some tests build a REAL Git repository in a temporary folder, with real commits and merges.
  * tmp_path is a pytest fixture: a fresh empty temporary folder for each test.
  * monkeypatch is a pytest fixture that swaps a function for a test, then restores it.
  * These tests fail on purpose right now, because agents/git_history_reader.py does not exist yet.
"""
import os
import subprocess

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_OK, Agent, AgentResult
from agents.files_reader import FilesReaderAgent
from agents.orchestrator import Step, run_pipeline
from utils import git_facts

# This name does not exist yet. Importing it is what makes the whole file fail with
# ModuleNotFoundError until we build agents/git_history_reader.py.
from agents.git_history_reader import GitHistoryReaderAgent

# Fixed names and dates so every test builds the same kind of repository.
# GIT_CONFIG_GLOBAL and GIT_CONFIG_NOSYSTEM stop the computer's own Git settings from interfering.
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
    """Make a real commit that changes one file."""
    (repo / "game.txt").write_text(message + "\n", encoding="utf-8")
    git(repo, "add", "game.txt")
    git(repo, "commit", "-m", message)


def pull_request(repo, number, branch, messages):
    """Branch off main, commit, and merge back the way GitHub does a pull request."""
    git(repo, "checkout", "-b", branch)
    for message in messages:
        commit(repo, message)
    git(repo, "checkout", "main")
    git(repo, "merge", "--no-ff", "-m", f"Merge pull request #{number} from student/{branch}", branch)


def make_profile():
    """Build a fake Profile. The reader ignores it, but the Agent interface still requires one."""
    return Profile(
        name="any-dep",
        endpoint="https://example.test",
        deployment="any-dep",
        keys=[("K", "sk-FAKE-1234")],
        api="anthropic",
    )


@pytest.fixture
def repo(tmp_path):
    """A student project with one initial commit and two merged pull requests."""
    folder = tmp_path / "student"
    folder.mkdir()
    git(folder, "init", "-b", "main")
    commit(folder, "Initial commit")
    pull_request(folder, 1, "classic-mode", ["Add secret number", "Add hints"])
    pull_request(folder, 2, "validation", ["Reject letters"])
    return folder


def run_reader(folder, incoming="FILES TEXT"):
    """Run the reader on a folder, handing it the text a previous step would pass on."""
    return GitHistoryReaderAgent(folder).run(incoming, profile=make_profile())


# --- what it returns ---

def test_it_follows_the_shared_agent_interface(repo):
    agent = GitHistoryReaderAgent(repo)
    assert isinstance(agent, Agent)
    assert agent.name == "git history reader"


def test_it_appends_the_fact_sheet_after_the_incoming_text(repo):
    result = run_reader(repo, incoming="FILES TEXT")
    assert isinstance(result, AgentResult)
    assert result.status == STATUS_OK
    # The earlier step's text must arrive first and unchanged, so nothing the grader needs is lost.
    assert result.text.startswith("FILES TEXT")
    # The fact sheet is JSON, so these are the real counts for the repository built above.
    assert "Git fact sheet" in result.text
    assert '"pr_merge_count": 2' in result.text
    assert '"non_merge_commit_count": 4' in result.text
    assert result.errors == []


def test_it_records_the_folder_as_its_source(repo):
    result = run_reader(repo)
    assert result.sources == [str(repo)]


def test_it_accepts_the_folder_as_text_too(repo):
    # The pipeline is built from plain text paths, so a str must work as well as a Path.
    result = GitHistoryReaderAgent(str(repo)).run("FILES TEXT", profile=make_profile())
    assert result.status == STATUS_OK
    assert '"pr_merge_count": 2' in result.text


# --- no model call ---

def test_it_never_calls_a_model_and_says_so_in_the_log(repo, monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("the Git history reader must not make a network call")

    # Replace the real HTTP post with a trap. If the reader tries to call a model, the test fails.
    monkeypatch.setattr(code_reviewer.requests, "post", fail_if_called)
    result = run_reader(repo)
    assert result.status == STATUS_OK
    assert result.model == "no model"


# --- when Git cannot be assessed ---

def test_a_folder_without_git_still_passes_with_a_not_assessed_sheet(tmp_path):
    # A student with no .git folder must not block the run. The grader already handles this case.
    (tmp_path / "main.py").write_text("print('hi')\n", encoding="utf-8")
    result = run_reader(tmp_path, incoming="FILES TEXT")
    assert result.status == STATUS_OK
    assert result.text.startswith("FILES TEXT")
    assert '"status": "not_assessed"' in result.text


# --- failures become failed results, never crashes ---

def test_a_missing_folder_is_a_failed_result(tmp_path):
    result = run_reader(tmp_path / "does-not-exist")
    assert result.status == STATUS_FAILED
    assert result.text == ""
    assert any("path does not exist" in error for error in result.errors)


def test_a_file_instead_of_a_folder_is_a_failed_result(tmp_path):
    a_file = tmp_path / "notes.txt"
    a_file.write_text("not a folder", encoding="utf-8")
    result = run_reader(a_file)
    assert result.status == STATUS_FAILED
    assert any("not a directory" in error for error in result.errors)


def test_an_unexpected_error_becomes_a_failed_result(repo, monkeypatch):
    def explode(root):
        raise ValueError("secret detail sk-FAKE-1234")

    monkeypatch.setattr(git_facts, "collect_git_facts", explode)
    result = run_reader(repo)
    assert result.status == STATUS_FAILED
    # Only the exception type is recorded, so a secret inside the message can never leak.
    assert result.errors == ["unexpected ValueError"]
    assert "sk-FAKE" not in repr(result)


# --- inside a pipeline ---

class RecordingAgent(Agent):
    """A stand in for the grader. It remembers the text it was given."""

    name = "recorder"

    def __init__(self):
        self.received = None

    def run(self, input_text, *, profile, key_index=0):
        self.received = input_text
        return AgentResult(text="done", model=profile.deployment, status=STATUS_OK)


def test_the_next_step_receives_the_code_and_the_git_facts_together(repo):
    recorder = RecordingAgent()
    profile = make_profile()
    steps = [
        Step(FilesReaderAgent(), profile),
        Step(GitHistoryReaderAgent(repo), profile),
        Step(recorder, profile),
    ]
    pipeline = run_pipeline(steps, str(repo))
    assert pipeline.status == STATUS_OK
    # The stand in grader sees the folder tree and code first, then the Git fact sheet.
    assert "Folder tree" in recorder.received
    assert "Git fact sheet" in recorder.received
    assert recorder.received.index("Folder tree") < recorder.received.index("Git fact sheet")
    assert pipeline.log[1] == {"step": 2, "agent": "git history reader", "model": "no model", "status": STATUS_OK}
