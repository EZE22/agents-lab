"""Tests for the grading pipeline runner (MY-57).

run_grading_pipeline builds the four grading steps (files reader, Git history reader, grader,
remark writer) and runs them through the orchestrator, so a caller needs one call per student.
It does not read the command line or save files.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * No real model is called. The "models" fixture swaps the HTTP call for a fake that answers
    the grader and the remark writer differently and records every request it receives.
  * The student folder has no .git folder, so the tests stay short. The Git row is then "not assessed".
  * These tests fail on purpose right now, because agents/grading_pipeline.py does not exist yet.
"""
from pathlib import Path

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK
from agents.orchestrator import Step

# These names do not exist yet. Importing them is what makes the whole file fail with
# ModuleNotFoundError until we build agents/grading_pipeline.py.
from agents.grading_pipeline import build_grading_steps, run_grading_pipeline

RUBRIC = (Path(__file__).resolve().parent.parent / "rubrics" / "number-guessing-game.md").read_text(encoding="utf-8")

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


class FakeModels:
    """Two pretend answers: one for the grader, one for the remark writer. Every request is recorded."""

    def __init__(self):
        self.report = "Total: 100 out of 100"
        self.report_stop_reason = None  # set to "max_tokens" to cut the grader's report off
        self.remark = REMARK
        self.calls = []    # one request body per model call
        self.headers = []  # the matching request headers, to see which key was used


@pytest.fixture
def models(monkeypatch):
    fake = FakeModels()

    def fake_post(url, headers=None, json=None, timeout=None):
        fake.calls.append(json)
        fake.headers.append(headers)
        # The remark writer's rules start with this sentence, so it tells the two requests apart.
        if "You write a short remark" in json["system"]:
            return FakeResponse(fake.remark)
        return FakeResponse(fake.report, fake.report_stop_reason)

    monkeypatch.setattr(code_reviewer.requests, "post", fake_post)
    return fake


def make_profile(deployment, keys=None):
    return Profile(
        name=deployment, endpoint="https://example.test", deployment=deployment,
        keys=keys or [("K", "sk-FAKE-1234")], api="anthropic",
    )


@pytest.fixture
def strong():
    # Two keys, so a test can pick the second one.
    return make_profile("strong-dep", keys=[("K1", "sk-FAKE-STRONG-1"), ("K2", "sk-FAKE-STRONG-2")])


@pytest.fixture
def cheap():
    return make_profile("cheap-dep", keys=[("K1", "sk-FAKE-CHEAP-1"), ("K2", "sk-FAKE-CHEAP-2")])


@pytest.fixture
def folder(tmp_path):
    """A small student project with no .git folder."""
    (tmp_path / "game.py").write_text("print('hello from the student')\n", encoding="utf-8")
    return tmp_path


# --- building the steps ---

def test_it_builds_the_four_steps_in_order(folder, strong, cheap):
    steps = build_grading_steps(folder, RUBRIC, grader_profile=strong, remark_profile=cheap)
    assert all(isinstance(step, Step) for step in steps)
    assert [step.agent.name for step in steps] == ["files reader", "git history reader", "grader", "report writer"]


def test_each_step_gets_the_right_profile(folder, strong, cheap):
    steps = build_grading_steps(folder, RUBRIC, grader_profile=strong, remark_profile=cheap)
    # The readers make no model call. They get the grader's profile only because the Agent interface needs one.
    assert [step.profile for step in steps] == [strong, strong, strong, cheap]


def test_a_blank_rubric_is_refused_before_anything_runs(folder, strong, cheap, models):
    with pytest.raises(ValueError):
        run_grading_pipeline(folder, "   ", grader_profile=strong, remark_profile=cheap)
    assert models.calls == []


# --- running them ---

def test_one_call_grades_a_student_end_to_end(folder, models, strong, cheap):
    pipeline = run_grading_pipeline(folder, RUBRIC, grader_profile=strong, remark_profile=cheap)
    assert pipeline.status == STATUS_OK
    assert pipeline.stopped_at is None
    assert len(pipeline.results) == 4
    assert len(models.calls) == 2  # only the grader and the remark writer call a model
    # The report is the grader's result. The remark is the pipeline's final text.
    assert "Total: 100 out of 100" in pipeline.results[2].text
    assert pipeline.text == REMARK


def test_the_log_shows_which_model_handled_each_step(folder, models, strong, cheap):
    pipeline = run_grading_pipeline(folder, RUBRIC, grader_profile=strong, remark_profile=cheap)
    assert [(row["agent"], row["model"]) for row in pipeline.log] == [
        ("files reader", "no model"),
        ("git history reader", "no model"),
        ("grader", "strong-dep"),
        ("report writer", "cheap-dep"),
    ]


def test_it_accepts_the_folder_as_text_or_as_a_path(folder, models, strong, cheap):
    as_text = run_grading_pipeline(str(folder), RUBRIC, grader_profile=strong, remark_profile=cheap)
    as_path = run_grading_pipeline(folder, RUBRIC, grader_profile=strong, remark_profile=cheap)
    assert as_text.status == STATUS_OK
    assert as_path.status == STATUS_OK


def test_each_model_step_can_use_its_own_key(folder, models, strong, cheap):
    run_grading_pipeline(
        folder, RUBRIC, grader_profile=strong, remark_profile=cheap, grader_key_index=1, remark_key_index=0,
    )
    # models.headers[0] is the grader's request and [1] is the remark writer's. The key is a header value.
    assert "sk-FAKE-STRONG-2" in str(models.headers[0])
    assert "sk-FAKE-CHEAP-1" in str(models.headers[1])


# --- failures are reported, never crashes ---

def test_a_missing_folder_stops_at_step_1_with_no_model_call(tmp_path, models, strong, cheap):
    pipeline = run_grading_pipeline(tmp_path / "does-not-exist", RUBRIC, grader_profile=strong, remark_profile=cheap)
    assert pipeline.status == STATUS_FAILED
    assert pipeline.stopped_at == 1
    assert models.calls == []


def test_a_report_cut_off_at_the_token_limit_stops_before_the_remark_is_written(folder, models, strong, cheap):
    models.report_stop_reason = "max_tokens"
    pipeline = run_grading_pipeline(folder, RUBRIC, grader_profile=strong, remark_profile=cheap)
    assert pipeline.status == STATUS_NEEDS_CHECK
    assert pipeline.stopped_at == 3
    assert len(models.calls) == 1  # no money is spent writing a remark from a half report
