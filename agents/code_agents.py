"""The code reviewer and the grader as agents that follow the shared interface."""
from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK, Agent, AgentResult

# The start of the warning that analyze_codebase adds when a report hits the token limit.
CUT_OFF_PREFIX = "> **Warning:** this review was cut off at the"


class _CodeAgent(Agent):
    """Runs analyze_codebase and turns its answer into an AgentResult. It never raises."""

    def __init__(self, rubric_text=""):
        self.rubric_text = rubric_text

    def run(self, input_text, *, profile, key_index=0):
        """Review or grade the project folder named by input_text."""
        model = profile.deployment
        try:
            # Called through the module so tests can replace it.
            report, _ = code_reviewer.analyze_codebase(
                input_text, self.rubric_text, profile=profile, key_index=key_index,
            )
        except Exception as exc:  # one failing step must not crash the whole run
            return AgentResult(text="", model=model, status=STATUS_FAILED, errors=[f"unexpected {type(exc).__name__}"])
        if report.startswith(code_reviewer.ERROR_PREFIX):
            return AgentResult(text="", model=model, status=STATUS_FAILED, errors=[report])
        if CUT_OFF_PREFIX in report:
            return AgentResult(
                text=report, model=model, status=STATUS_NEEDS_CHECK, sources=[input_text],
                errors=["the report was cut off at the token limit"],
            )
        return AgentResult(text=report, model=model, status=STATUS_OK, sources=[input_text])


class ReviewerAgent(_CodeAgent):
    """Writes a general review of a project folder."""

    name = "reviewer"


class GraderAgent(_CodeAgent):
    """Grades a project folder against a rubric."""

    name = "grader"

    def __init__(self, rubric_text):
        if not rubric_text.strip():
            raise ValueError("the grader needs a rubric")
        super().__init__(rubric_text)
