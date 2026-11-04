"""Tests for the simple orchestrator (MY-16).

The orchestrator runs agents in order, passes each result forward, logs which model handled each
step, and stops with a clear message when a step does not return an ok result.

How to read this file:
  * Each function whose name starts with test_ is one test. pytest finds and runs them.
  * A test follows three beats: set up fake agents, run the pipeline, assert what happened.
  * "assert" means: this must be true, otherwise the test fails.
  * These tests fail on purpose right now, because agents/orchestrator.py does not exist yet.
"""
# pytest is the test runner. We import it for fixtures and for pytest.raises.
import pytest

# Profile describes one model connection (endpoint, deployment name, keys, api type).
from foundry_client.config import Profile

# Shared building blocks from MY-9: the three allowed statuses, the abstract Agent
# base class, and AgentResult (the object every agent returns).
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK, Agent, AgentResult

# These two names do not exist yet. Importing them is what makes the whole file fail
# with ModuleNotFoundError until we build agents/orchestrator.py.
#   Step         = one stage of the pipeline: which agent, which profile, which key.
#   run_pipeline = the function that runs a list of Steps in order.
from agents.orchestrator import Step, run_pipeline


def make_profile(deployment):
    """Build a fake Profile so no test ever touches a real endpoint or real key.

    The deployment name is the part we care about: the orchestrator logs it as
    the "model", so each profile gets a recognizable name.
    """
    return Profile(
        name=deployment,
        endpoint="https://example.test",  # .test is a reserved domain that never resolves
        deployment=deployment,
        keys=[("K", "sk-FAKE-1234")],  # a fake secret, used to prove secrets never leak
        api="anthropic",
    )


class FakeAgent(Agent):
    """A stand in agent that never calls a model.

    It returns whatever text and status we give it, and it records how it was
    called so a test can check what the orchestrator passed in.
    """

    def __init__(self, name, text="", status=STATUS_OK, errors=None):
        self.name = name            # shows up in the log and in stop messages
        self.text = text            # what this agent "answers"
        self.status = status        # ok, failed, or needs instructor check
        self.errors = errors or []  # error notes, used when we simulate a failure
        # Call history. Each run() appends one entry, so tests can inspect them later.
        self.inputs = []
        self.profiles = []
        self.key_indexes = []

    def run(self, input_text, *, profile, key_index=0):
        # The bare * in the signature means profile and key_index must be passed
        # by name, never by position. This matches the real Agent interface.
        self.inputs.append(input_text)
        self.profiles.append(profile)
        self.key_indexes.append(key_index)
        # The model field comes from the profile, the same way a real agent reports it.
        # list(...) copies the errors so the result cannot change this agent's list.
        return AgentResult(text=self.text, model=profile.deployment, status=self.status, errors=list(self.errors))


class ExplodingAgent(Agent):
    """An agent that always crashes, to prove the orchestrator survives bad agents."""

    name = "exploder"

    def run(self, input_text, *, profile, key_index=0):
        # The message includes a fake key on purpose. The orchestrator must never
        # copy exception text into its output, or a real secret could leak.
        raise ValueError("secret detail sk-FAKE-1234")


# A fixture is a reusable setup value. A test receives it by naming it as a parameter.
# pytest builds a fresh one for every test, so tests cannot affect each other.
@pytest.fixture
def cheap():
    return make_profile("cheap-dep")


@pytest.fixture
def strong():
    return make_profile("strong-dep")


# --- passing results forward ---

def test_the_first_step_gets_the_input_and_the_next_step_gets_the_previous_text(cheap):
    # Arrange: two fake agents, each with a known answer.
    first = FakeAgent("first", text="A out")
    second = FakeAgent("second", text="B out")
    # Act: run both in order, starting from the text "start".
    run_pipeline([Step(first, cheap), Step(second, cheap)], "start")
    # Assert: step 1 received the original input, step 2 received step 1's answer.
    # The lists hold one entry per call, so each agent was called exactly once.
    assert first.inputs == ["start"]
    assert second.inputs == ["A out"]


def test_a_finished_pipeline_returns_every_result_and_the_last_text(cheap):
    pipeline = run_pipeline([Step(FakeAgent("first", text="A out"), cheap), Step(FakeAgent("second", text="B out"), cheap)], "start")
    # Overall status is ok because every step was ok.
    assert pipeline.status == STATUS_OK
    # results keeps one AgentResult per step, in order. The list comprehension
    # pulls just the text out of each one.
    assert [result.text for result in pipeline.results] == ["A out", "B out"]
    # pipeline.text is a shortcut for the final step's text, the pipeline's answer.
    assert pipeline.text == "B out"
    # None means "never stopped early".
    assert pipeline.stopped_at is None
    # A human readable summary, for example "Pipeline finished: 2 steps ok".
    assert "2 steps" in pipeline.message


def test_each_step_uses_its_own_profile_and_key(cheap, strong):
    first = FakeAgent("first", text="A out")
    second = FakeAgent("second", text="B out")
    # Step takes an optional key_index. Step 2 asks for key 1, step 1 uses the default 0.
    run_pipeline([Step(first, cheap), Step(second, strong, key_index=1)], "start")
    # Each agent must have received its own step's profile and key, not a shared one.
    assert first.profiles == [cheap] and first.key_indexes == [0]
    assert second.profiles == [strong] and second.key_indexes == [1]


# --- the log ---

def test_the_log_names_the_agent_model_and_status_of_each_step(cheap, strong):
    pipeline = run_pipeline([Step(FakeAgent("first", text="A out"), cheap), Step(FakeAgent("second", text="B out"), strong)], "start")
    # The log is a list of plain dicts so it is easy to print or save. Steps are
    # numbered from 1 (how people count), and "model" is the profile's deployment.
    # This is what lets a customer see which model handled which step.
    assert pipeline.log == [
        {"step": 1, "agent": "first", "model": "cheap-dep", "status": STATUS_OK},
        {"step": 2, "agent": "second", "model": "strong-dep", "status": STATUS_OK},
    ]


# --- stopping ---

def test_a_failed_step_stops_the_pipeline_with_a_clear_message(cheap):
    # Step 3 is the canary: if the pipeline stops correctly, it never runs.
    third = FakeAgent("third", text="C out")
    steps = [
        Step(FakeAgent("first", text="A out"), cheap),
        Step(FakeAgent("second", status=STATUS_FAILED, errors=["boom"]), cheap),
        Step(third, cheap),
    ]
    pipeline = run_pipeline(steps, "start")
    # The pipeline reports the failure and the step number where it stopped.
    assert pipeline.status == STATUS_FAILED
    assert pipeline.stopped_at == 2
    # Step 3 was never called, so its input history is empty.
    assert third.inputs == []
    # Only steps 1 and 2 ran, so only two results and two log rows exist.
    assert len(pipeline.results) == 2
    assert len(pipeline.log) == 2
    # The message tells a person what happened: which step, which agent, and why.
    assert "step 2" in pipeline.message and "second" in pipeline.message and "boom" in pipeline.message


def test_a_step_that_needs_an_instructor_check_also_stops_the_pipeline(cheap):
    third = FakeAgent("third", text="C out")
    steps = [
        Step(FakeAgent("first", text="A out"), cheap),
        # A needs-check result still carries partial text, for example a cut off report.
        Step(FakeAgent("second", text="Partial.", status=STATUS_NEEDS_CHECK, errors=["cut off"]), cheap),
        Step(third, cheap),
    ]
    pipeline = run_pipeline(steps, "start")
    # Overall status mirrors the step that stopped the run.
    assert pipeline.status == STATUS_NEEDS_CHECK
    assert pipeline.stopped_at == 2
    # We never pass questionable output to the next step.
    assert third.inputs == []
    # results[-1] is the last result. The partial text is kept so a person can review it.
    assert pipeline.results[-1].text == "Partial."
    assert STATUS_NEEDS_CHECK in pipeline.message


def test_an_agent_that_raises_is_reported_and_never_crashes_the_run(cheap):
    # No try/except here: the test proves the orchestrator catches the crash itself.
    pipeline = run_pipeline([Step(ExplodingAgent(), cheap)], "start")
    assert pipeline.status == STATUS_FAILED
    assert pipeline.stopped_at == 1
    # The crash becomes a normal failed result. Only the exception type is recorded.
    assert pipeline.results[0].errors == ["unexpected ValueError"]
    # The model name still comes from the profile, so the log stays complete.
    assert pipeline.results[0].model == "cheap-dep"
    assert "step 1" in pipeline.message and "ValueError" in pipeline.message
    # Security check: the fake key inside the exception text must not appear in the
    # message or anywhere in the printed form of the result (repr).
    assert "sk-FAKE" not in pipeline.message and "sk-FAKE" not in repr(pipeline)


def test_a_pipeline_needs_at_least_one_step():
    # pytest.raises passes only if the code inside raises ValueError.
    # An empty pipeline is almost certainly a bug, so we reject it loudly.
    with pytest.raises(ValueError):
        run_pipeline([], "start")
