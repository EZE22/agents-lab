"""The code reviewer and the grader as agents that follow the shared interface."""
from pathlib import Path

from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_NEEDS_CHECK, STATUS_OK, Agent, AgentResult

# The start of the warning that analyze_codebase adds when a report hits the token limit.
CUT_OFF_PREFIX = "> **Warning:** this review was cut off at the"


class _CodeAgent(Agent):
    """Runs analyze_codebase and turns its answer into an AgentResult. It never raises."""

    def __init__(self, rubric_text=""):
        self.rubric_text = rubric_text

    def _make_report(self, input_text, profile, key_index):
        """Return the report text for this input. Subclasses can produce it a different way."""
        # Called through the module so tests can replace it.
        report, _ = code_reviewer.analyze_codebase(
            input_text, self.rubric_text, profile=profile, key_index=key_index,
        )
        return report

    def _source(self, input_text):
        """Return what to record as this result's source. By default the input is the folder."""
        return input_text

    def run(self, input_text, *, profile, key_index=0):
        """Review or grade the project folder named by input_text."""
        model = profile.deployment
        try:
            report = self._make_report(input_text, profile, key_index)
        except Exception as exc:  # one failing step must not crash the whole run
            return AgentResult(text="", model=model, status=STATUS_FAILED, errors=[f"unexpected {type(exc).__name__}"])
        if report.startswith(code_reviewer.ERROR_PREFIX):
            return AgentResult(text="", model=model, status=STATUS_FAILED, errors=[report])
        if CUT_OFF_PREFIX in report:
            return AgentResult(
                text=report, model=model, status=STATUS_NEEDS_CHECK, sources=[self._source(input_text)],
                errors=["the report was cut off at the token limit"],
            )
        return AgentResult(text=report, model=model, status=STATUS_OK, sources=[self._source(input_text)])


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


class PipelineGraderAgent(GraderAgent):
    """Grades the text from the earlier pipeline steps instead of reading the folder itself.

    The input text is the files reader's output followed by the Git fact sheet. The folder is
    given here, when the agent is created, only so it can read the cheap .gitignore and venv facts.
    It never re-reads the student's code or Git history. The result mapping (failed, needs
    instructor check, ok) is inherited, so it behaves like every other code agent.
    """

    name = "grader"

    def __init__(self, rubric_text, folder):
        super().__init__(rubric_text)  # GraderAgent refuses a blank rubric
        self.folder = folder  # a str or a Path

    def _make_report(self, input_text, profile, key_index):
        root = Path(self.folder).expanduser()
        if not root.exists():
            return f"{code_reviewer.ERROR_PREFIX} path does not exist: {self.folder}"
        if not root.is_dir():
            return f"{code_reviewer.ERROR_PREFIX} path is not a directory: {self.folder}"
        extras = code_reviewer.build_grading_extras(root.resolve())
        # grade_text returns (report, profile). An "Error:" report is mapped to a failed result by run().
        report, _ = code_reviewer.grade_text(
            input_text, self.rubric_text, extras, profile=profile, key_index=key_index,
        )
        return report

    def _source(self, input_text):
        # The source is the folder, not the huge pipeline text.
        return str(self.folder)
