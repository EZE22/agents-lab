"""The grading pipeline runner (MY-57): one call grades one student.

It builds the four grading steps and runs them through the orchestrator:

  1. files reader        (no model)  reads the code
  2. Git history reader  (no model)  adds the Git fact sheet
  3. grader              (model)     grades everything against the rubric
  4. report writer       (model)     turns the report into a short student remark

The function only builds and runs the steps. It does not read the command line or save files.
The caller gets a PipelineResult back: the report is pipeline.results[2].text and the remark
is pipeline.text, as long as the status is ok.
"""
from agents.code_agents import PipelineGraderAgent
from agents.files_reader import FilesReaderAgent
from agents.git_history_reader import GitHistoryReaderAgent
from agents.orchestrator import Step, run_pipeline
from agents.remark_writer import RemarkWriterAgent


def build_grading_steps(folder, rubric_text, *, grader_profile, remark_profile,
                        grader_key_index=0, remark_key_index=0):
    """Return the four grading steps for one student folder.

    The grader uses grader_profile (a strong model is the usual choice) and the remark writer uses
    remark_profile (a cheaper model is enough). The two readers make no model call, but the shared
    Agent interface still needs a profile, so they get the grader's.
    Raises ValueError if the rubric is blank, before anything runs.
    """
    return [
        Step(FilesReaderAgent(), grader_profile),
        Step(GitHistoryReaderAgent(folder), grader_profile),
        # The grader is created with the folder only to read the .gitignore and venv facts.
        Step(PipelineGraderAgent(rubric_text, folder), grader_profile, key_index=grader_key_index),
        Step(RemarkWriterAgent(), remark_profile, key_index=remark_key_index),
    ]


def run_grading_pipeline(folder, rubric_text, *, grader_profile, remark_profile,
                         grader_key_index=0, remark_key_index=0):
    """Grade one student folder and return the PipelineResult.

    folder can be a str or a Path. A missing folder or a failing step is reported in the result
    (status and stopped_at), never raised. A blank rubric is a caller mistake and raises ValueError.
    """
    steps = build_grading_steps(
        folder, rubric_text,
        grader_profile=grader_profile, remark_profile=remark_profile,
        grader_key_index=grader_key_index, remark_key_index=remark_key_index,
    )
    # Agents receive their input as plain text, so the first step gets the folder as text.
    return run_pipeline(steps, str(folder))
