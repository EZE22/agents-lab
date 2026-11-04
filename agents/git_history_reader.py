"""The Git history reader agent (MY-53), the second stage of the grading pipeline.

It reads a student's Git history and appends the Git fact sheet to the text it receives, so the
grader can score the Git workflow row without any hand scoring.

It makes NO model call. The facts come from utils/git_facts.py, which runs a few read-only Git
commands with fixed arguments, a timeout and capped output. Commit messages are untrusted student
text, so the fact sheet escapes them as JSON data instead of passing them on as instructions.
"""
from pathlib import Path

from agents.base import STATUS_FAILED, STATUS_OK, Agent, AgentResult
from agents.files_reader import NO_MODEL

# We call the helpers through the git_facts module (not "from ... import") so tests can replace them.
from utils import git_facts


def _failed(error):
    """Build a failed result with one error message. A failed result carries no text."""
    return AgentResult(text="", model=NO_MODEL, status=STATUS_FAILED, errors=[error])


class GitHistoryReaderAgent(Agent):
    """Adds the Git fact sheet for one project folder to the text it receives. It never raises."""

    name = "git history reader"

    def __init__(self, folder):
        """Remember which project folder to read.

        The pipeline passes only text from step to step, and the text this agent receives is the
        files reader's output, not a folder path. So the folder is given here, when the agent is
        created. It can be a str or a Path.
        """
        self.folder = folder

    def run(self, input_text, *, profile, key_index=0):
        """Return input_text followed by the Git fact sheet.

        profile and key_index are required by the shared Agent interface but unused here,
        because this agent never calls a model.
        """
        try:
            root = Path(self.folder).expanduser()

            # Check the folder first, so the failure message says exactly what is wrong.
            if not root.exists():
                return _failed(f"path does not exist: {self.folder}")
            if not root.is_dir():
                return _failed(f"path is not a directory: {self.folder}")

            # A folder with no .git, or unreadable history, is NOT a failure. The fact sheet then
            # says "not_assessed" and the grader leaves the Git row for the instructor to score.
            facts = git_facts.collect_git_facts(root.resolve())
            sheet = git_facts.render_fact_sheet(facts)
        except Exception as exc:  # one broken step must not crash the whole run
            # Record only the exception TYPE. The message text could contain a secret.
            return _failed(f"unexpected {type(exc).__name__}")

        # Keep the earlier step's text first and unchanged, then add the Git facts after it.
        text = f"{input_text}\n\n{sheet}"
        return AgentResult(text=text, model=NO_MODEL, status=STATUS_OK, sources=[str(self.folder)])
