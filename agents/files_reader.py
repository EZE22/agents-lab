"""The files reader agent (MY-52), the first stage of the grading pipeline.

It reads a student's project folder and returns the folder tree plus file excerpts.
It makes NO model call: a plain read is free, gives the same output every run, and keeps the
real code as evidence for the grader. (A model written summary would lose that evidence.)

It reuses the safe file reading in agents/code_reviewer.py, which skips secrets, lockfiles,
binaries and junk folders such as node_modules, and keeps to the size limits.
"""
from pathlib import Path

# We call helpers through the code_reviewer module (not "from ... import") so tests can replace them.
from agents import code_reviewer
from agents.base import STATUS_FAILED, STATUS_OK, Agent, AgentResult

# What the pipeline log shows as the model for this step, because no model is used.
NO_MODEL = "no model"


def _failed(error):
    """Build a failed result with one error message. A failed result carries no text."""
    return AgentResult(text="", model=NO_MODEL, status=STATUS_FAILED, errors=[error])


class FilesReaderAgent(Agent):
    """Reads a project folder and returns its tree and file excerpts. It never raises."""

    name = "files reader"

    def run(self, input_text, *, profile, key_index=0):
        """Read the project folder named by input_text.

        profile and key_index are required by the shared Agent interface but unused here,
        because this agent never calls a model.
        """
        try:
            # Agents receive their input as plain text, so turn the text into a folder path.
            root = Path(input_text).expanduser()

            # Check the folder first, so the failure message says exactly what is wrong.
            if not root.exists():
                return _failed(f"path does not exist: {input_text}")
            if not root.is_dir():
                return _failed(f"path is not a directory: {input_text}")
            root = root.resolve()

            # An empty project gives the grader nothing to grade, so stop the pipeline here.
            if not code_reviewer.find_files(root):
                return _failed(f"no readable files found in: {input_text}")

            # The same tree and excerpts text the code reviewer sends to its model.
            text = code_reviewer.build_user_message(root)
        except Exception as exc:  # one broken step must not crash the whole run
            # Record only the exception TYPE. The message text could contain a secret.
            return _failed(f"unexpected {type(exc).__name__}")

        return AgentResult(text=text, model=NO_MODEL, status=STATUS_OK, sources=[input_text])
