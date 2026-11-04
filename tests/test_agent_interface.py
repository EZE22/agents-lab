"""Tests for the shared agent interface (MY-9).

Every agent takes an input and a chosen profile and returns an AgentResult, so the calling
code never needs to know which agent it holds.
"""
import dataclasses

import pytest
from foundry_client.config import Profile

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK, Agent, AgentResult
from agents.code_agents import GraderAgent, ReviewerAgent

RUBRIC = "# Tiny Rubric (10 points)\n\n| Criteria | Points |\n|---|---|\n| Works | 10 |\n"
CUT_OFF_NOTE = "> **Warning:** this review was cut off at the 8000-token output limit and is incomplete."


@pytest.fixture
def profile():
    return Profile(name="default", endpoint="https://example.test", deployment="dep", keys=[("K", "sk-FAKE-1234")], api="anthropic")


@pytest.fixture
def project(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    (folder / "main.py").write_text("print('hi')\n", encoding="utf-8")
    return folder


@pytest.fixture
def calls(monkeypatch):
    """Replace analyze_codebase with a fake that records how it was called."""
    log = []

    def fake(folder, rubric_text="", *, profile, key_index=0, cohort_footer=False):
        log.append({"folder": folder, "rubric": rubric_text, "key_index": key_index})
        return "Looks fine.", profile

    monkeypatch.setattr(code_reviewer, "analyze_codebase", fake)
    return log


class FakeResponse:
    status_code = 200
    text = ""

    def __init__(self, text, stop_reason="end_turn"):
        self._data = {
            "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": 1, "output_tokens": 1},
            "stop_reason": stop_reason,
        }

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


# --- the result ---

def test_status_names():
    assert STATUS_OK == "ok"
    assert STATUS_FAILED == "failed"
    assert STATUS_NEEDS_CHECK == "needs instructor check"


def test_result_holds_text_sources_model_errors_and_status():
    result = AgentResult(text="Hello", sources=["a.py"], model="dep", errors=["note"], status=STATUS_OK)
    assert (result.text, result.sources, result.model, result.errors, result.status) == (
        "Hello", ["a.py"], "dep", ["note"], STATUS_OK,
    )


def test_sources_and_errors_default_to_their_own_empty_lists():
    first = AgentResult(text="x", model="dep", status=STATUS_OK)
    second = AgentResult(text="y", model="dep", status=STATUS_OK)
    assert first.sources == [] and first.errors == []
    assert first.errors is not second.errors


def test_result_rejects_an_unknown_status():
    with pytest.raises(ValueError):
        AgentResult(text="x", model="dep", status="great")


def test_result_cannot_be_changed_after_it_is_made():
    result = AgentResult(text="x", model="dep", status=STATUS_OK)
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.text = "other"


# --- the base class ---

def test_agent_cannot_be_used_directly():
    with pytest.raises(TypeError):
        Agent()


def test_a_subclass_without_run_cannot_be_made():
    class Lazy(Agent):
        name = "lazy"

    with pytest.raises(TypeError):
        Lazy()


# --- the two code agents ---

def test_reviewer_returns_an_ok_result(project, profile, calls):
    result = ReviewerAgent().run(str(project), profile=profile)
    assert isinstance(result, AgentResult)
    assert result.status == STATUS_OK
    assert result.text == "Looks fine."
    assert result.model == "dep"
    assert result.sources == [str(project)]
    assert result.errors == []
    assert calls[0]["rubric"] == ""


def test_grader_sends_its_rubric(project, profile, calls):
    result = GraderAgent(RUBRIC).run(str(project), profile=profile)
    assert result.status == STATUS_OK
    assert calls[0]["rubric"] == RUBRIC


@pytest.mark.parametrize("rubric", ["", "   \n"])
def test_grader_needs_a_rubric(rubric):
    with pytest.raises(ValueError):
        GraderAgent(rubric)


def test_the_key_choice_is_passed_on(project, profile, calls):
    ReviewerAgent().run(str(project), profile=profile, key_index=1)
    assert calls[0]["key_index"] == 1


def test_agents_have_names():
    assert ReviewerAgent().name == "reviewer"
    assert GraderAgent(RUBRIC).name == "grader"


# --- failures become results, never crashes ---

def test_an_error_report_becomes_a_failed_result(monkeypatch, project, profile):
    monkeypatch.setattr(
        code_reviewer, "analyze_codebase",
        lambda *args, **kwargs: ("Error: path does not exist: nowhere", None),
    )
    result = ReviewerAgent().run("nowhere", profile=profile)
    assert result.status == STATUS_FAILED
    assert result.text == ""
    assert result.errors == ["Error: path does not exist: nowhere"]
    assert result.model == "dep"


def test_an_unexpected_exception_becomes_a_failed_result(monkeypatch, project, profile):
    def boom(*args, **kwargs):
        raise RuntimeError("secret detail sk-FAKE-1234")

    monkeypatch.setattr(code_reviewer, "analyze_codebase", boom)
    result = ReviewerAgent().run(str(project), profile=profile)
    assert result.status == STATUS_FAILED
    assert result.errors == ["unexpected RuntimeError"]
    assert "sk-FAKE" not in repr(result)


def test_a_cut_off_report_needs_an_instructor_check(monkeypatch, project, profile):
    monkeypatch.setattr(
        code_reviewer, "analyze_codebase",
        lambda *args, **kwargs: (f"Partial report.\n\n{CUT_OFF_NOTE}", profile),
    )
    result = ReviewerAgent().run(str(project), profile=profile)
    assert result.status == STATUS_NEEDS_CHECK
    assert result.text.startswith("Partial report.")
    assert len(result.errors) == 1 and "token limit" in result.errors[0]


# --- the real analyze_codebase, with a fake API ---

def test_a_real_run_gives_an_ok_result(monkeypatch, project, profile):
    monkeypatch.setattr(code_reviewer.requests, "post", lambda *a, **k: FakeResponse("A fine review."))
    result = ReviewerAgent().run(str(project), profile=profile)
    assert result.status == STATUS_OK
    assert "A fine review." in result.text


def test_a_real_cut_off_is_detected(monkeypatch, project, profile):
    monkeypatch.setattr(
        code_reviewer.requests, "post", lambda *a, **k: FakeResponse("Half a review.", stop_reason="max_tokens"),
    )
    result = ReviewerAgent().run(str(project), profile=profile)
    assert result.status == STATUS_NEEDS_CHECK
    assert "Half a review." in result.text


# --- the point of the interface: agents can be swapped ---

class EchoAgent(Agent):
    """A tiny third agent, to show that anything following the interface works."""

    name = "echo"

    def run(self, input_text, *, profile, key_index=0):
        return AgentResult(text=input_text, model=profile.deployment, status=STATUS_OK)


def run_step(agent, input_text, profile):
    """The calling code. It knows nothing about which agent it holds."""
    result = agent.run(input_text, profile=profile)
    return result.status, result.model, bool(result.text)


def test_agents_can_be_swapped_without_changing_the_calling_code(project, profile, calls):
    agents = [ReviewerAgent(), GraderAgent(RUBRIC), EchoAgent()]
    outcomes = [run_step(agent, str(project), profile) for agent in agents]
    assert outcomes == [(STATUS_OK, "dep", True)] * 3
