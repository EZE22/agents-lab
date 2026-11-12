"""Tests for the files reader agent (MY-52).

The files reader is the first stage of the grading pipeline. It reads a student's project folder
and returns the folder tree plus file excerpts. It makes NO model call, so it is free, gives the
same output every run, and keeps the real code as evidence for the grader.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * tmp_path is a pytest fixture: a fresh empty temporary folder for each test, deleted afterwards.
  * monkeypatch is a pytest fixture that swaps a function for a test, then restores it.
  * These tests fail on purpose right now, because agents/files_reader.py does not exist yet.
"""
import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_OK, Agent, AgentResult
from agents.orchestrator import Step, run_pipeline

# This name does not exist yet. Importing it is what makes the whole file fail with
# ModuleNotFoundError until we build agents/files_reader.py.
from agents.files_reader import FilesReaderAgent


def make_profile(deployment="any-dep"):
    """Build a fake Profile. The reader ignores it, but the Agent interface still requires one."""
    return Profile(
        name=deployment,
        endpoint="https://example.test",
        deployment=deployment,
        keys=[("K", "sk-FAKE-1234")],
        api="anthropic",
    )


def make_project(root):
    """Create a small student project inside the given folder and return the folder."""
    (root / "main.py").write_text("print('hello from the student')\n", encoding="utf-8")
    (root / "README.md").write_text("# Number guessing game\n", encoding="utf-8")
    return root


def run_reader(folder):
    """Run the reader on a folder with a fake profile and return its AgentResult."""
    # str(folder) because agents receive their input as plain text, never as a Path object.
    return FilesReaderAgent().run(str(folder), profile=make_profile())


# --- what it returns ---

def test_it_follows_the_shared_agent_interface():
    # isinstance checks that the reader is a real Agent, so the orchestrator can run it.
    agent = FilesReaderAgent()
    assert isinstance(agent, Agent)
    assert agent.name == "files reader"


def test_it_returns_the_folder_tree_and_the_file_contents(tmp_path):
    result = run_reader(make_project(tmp_path))
    assert isinstance(result, AgentResult)
    assert result.status == STATUS_OK
    # The tree names the files, and the excerpts carry the real code the grader needs.
    assert "Folder tree" in result.text
    assert "main.py" in result.text
    assert "print('hello from the student')" in result.text
    assert "Number guessing game" in result.text
    assert result.errors == []


def test_it_records_the_folder_as_its_source(tmp_path):
    result = run_reader(make_project(tmp_path))
    assert result.sources == [str(tmp_path)]


# --- no model call ---

def test_it_never_calls_a_model_and_says_so_in_the_log(tmp_path, monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("the files reader must not make a network call")

    # Replace the real HTTP post with a trap. If the reader tries to call a model, the test fails.
    monkeypatch.setattr(code_reviewer.requests, "post", fail_if_called)
    result = run_reader(make_project(tmp_path))
    assert result.status == STATUS_OK
    # The log shows the model for each step, so this step must not claim a model it never used.
    assert result.model == "no model"


# --- what it leaves out ---

def test_it_skips_secret_files_and_junk_folders(tmp_path):
    make_project(tmp_path)
    (tmp_path / ".env").write_text("API_KEY=SECRET-VALUE-123\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "junk.js").write_text("var junk = 'NODE-JUNK';\n", encoding="utf-8")
    result = run_reader(tmp_path)
    assert result.status == STATUS_OK
    # The student's real code is there, but secrets and installed packages never reach the grader.
    assert "main.py" in result.text
    assert "SECRET-VALUE-123" not in result.text
    assert "NODE-JUNK" not in result.text


# --- what it now reads (MY-76) ---

def test_it_reads_claude_settings_csv_dockerfile_and_dockerignore(tmp_path):
    make_project(tmp_path)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.json").write_text('{"deny": "CLAUDE-SETTINGS-MARK"}\n', encoding="utf-8")
    (tmp_path / "seed_claims.csv").write_text("passenger,flight\nAna,CSV-MARK\n", encoding="utf-8")
    (tmp_path / "Dockerfile").write_text("FROM python:3.12\n# DOCKERFILE-MARK\n", encoding="utf-8")
    (tmp_path / ".dockerignore").write_text(".venv\n# DOCKERIGNORE-MARK\n", encoding="utf-8")
    result = run_reader(tmp_path)
    assert result.status == STATUS_OK
    for mark in ("CLAUDE-SETTINGS-MARK", "CSV-MARK", "DOCKERFILE-MARK", "DOCKERIGNORE-MARK"):
        assert mark in result.text


def test_it_never_reads_local_claude_settings(tmp_path):
    make_project(tmp_path)
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "settings.local.json").write_text('{"key": "LOCAL-SECRET-VALUE"}\n', encoding="utf-8")
    result = run_reader(tmp_path)
    assert "LOCAL-SECRET-VALUE" not in result.text


def test_a_long_readme_is_not_cut_off_early(tmp_path):
    make_project(tmp_path)
    (tmp_path / "README.md").write_text("filler line\n" * 3000 + "LAST-SECTION-MARK\n", encoding="utf-8")
    result = run_reader(tmp_path)
    assert "LAST-SECTION-MARK" in result.text


# --- failures become failed results, never crashes ---

def test_a_missing_folder_is_a_failed_result(tmp_path):
    missing = tmp_path / "does-not-exist"
    result = run_reader(missing)
    assert result.status == STATUS_FAILED
    assert result.text == ""
    assert any("path does not exist" in error for error in result.errors)


def test_a_file_instead_of_a_folder_is_a_failed_result(tmp_path):
    a_file = tmp_path / "notes.txt"
    a_file.write_text("not a folder", encoding="utf-8")
    result = run_reader(a_file)
    assert result.status == STATUS_FAILED
    assert any("not a directory" in error for error in result.errors)


def test_a_folder_with_no_readable_files_is_a_failed_result(tmp_path):
    # Nothing to grade. The pipeline should stop here rather than hand the grader an empty project.
    (tmp_path / ".env").write_text("API_KEY=SECRET-VALUE-123\n", encoding="utf-8")
    result = run_reader(tmp_path)
    assert result.status == STATUS_FAILED
    assert any("no readable files" in error for error in result.errors)


def test_an_unexpected_error_becomes_a_failed_result(tmp_path, monkeypatch):
    def explode(root):
        raise ValueError("secret detail sk-FAKE-1234")

    monkeypatch.setattr(code_reviewer, "build_user_message", explode)
    result = run_reader(make_project(tmp_path))
    assert result.status == STATUS_FAILED
    # Only the exception type is recorded, so a secret inside the message can never leak.
    assert result.errors == ["unexpected ValueError"]
    assert "sk-FAKE" not in repr(result)


# --- inside a pipeline ---

class RecordingAgent(Agent):
    """A stand in for the next pipeline step. It remembers the text it was given."""

    name = "recorder"

    def __init__(self):
        self.received = None

    def run(self, input_text, *, profile, key_index=0):
        self.received = input_text
        return AgentResult(text="done", model=profile.deployment, status=STATUS_OK)


def test_the_next_pipeline_step_receives_the_reader_output(tmp_path):
    make_project(tmp_path)
    recorder = RecordingAgent()
    profile = make_profile()
    pipeline = run_pipeline([Step(FilesReaderAgent(), profile), Step(recorder, profile)], str(tmp_path))
    assert pipeline.status == STATUS_OK
    # The grader will be this next step, and it will see the real code.
    assert "print('hello from the student')" in recorder.received
    assert pipeline.log[0] == {"step": 1, "agent": "files reader", "model": "no model", "status": STATUS_OK}
