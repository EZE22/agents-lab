"""Simple orchestrator (MY-16).

Runs a list of agents one after another. The text one agent returns becomes the input of the
next agent. The run stops at the first step that is not ok, so bad output never flows forward.

Reading guide:
  Step           = one stage: which agent, which model profile, which API key.
  PipelineResult = everything a caller needs after the run: status, results, log, message.
  run_pipeline   = the function that does the work.
"""
# dataclass writes __init__, __repr__ and __eq__ for us from the field list.
from dataclasses import dataclass

# Reuse the shared building blocks from agents/base.py (MY-9).
from agents.base import STATUS_FAILED, STATUS_OK, Agent, AgentResult


@dataclass(frozen=True)  # frozen=True: a Step cannot be changed after it is created
class Step:
    """One stage of a pipeline."""

    agent: Agent          # the agent to run, any object that follows the Agent interface
    profile: object       # the model profile for this step (endpoint, deployment, keys)
    key_index: int = 0    # which key in the profile to use, 0 means the first one


@dataclass(frozen=True)
class PipelineResult:
    """The outcome of a whole run."""

    status: str           # ok, or the status of the step that stopped the run
    results: list         # one AgentResult per step that ran, in order
    log: list             # one dict per step: step number, agent, model, status
    stopped_at: object    # 1 based number of the step that stopped the run, or None
    message: str          # a plain sentence a person can read

    @property
    def text(self):
        """The pipeline's answer: the text from the last step that ran."""
        # results[-1] means "the last item in the list".
        return self.results[-1].text


def _run_step(step, input_text):
    """Run one step and always return an AgentResult, even if the agent crashes."""
    try:
        return step.agent.run(input_text, profile=step.profile, key_index=step.key_index)
    except Exception as exc:  # a broken agent must not take down the whole run
        # Record only the exception TYPE. The message text could contain a secret
        # such as an API key, so it is never copied into results or logs.
        return AgentResult(
            text="",
            model=step.profile.deployment,
            status=STATUS_FAILED,
            errors=[f"unexpected {type(exc).__name__}"],
        )


def run_pipeline(steps, input_text):
    """Run the steps in order and return a PipelineResult."""
    # An empty pipeline is almost certainly a bug, so fail loudly instead of returning nothing.
    if not steps:
        raise ValueError("a pipeline needs at least one step")

    results = []
    log = []
    current_text = input_text  # starts as the caller's input, then becomes each step's output

    # enumerate(..., start=1) gives step numbers the way people count: 1, 2, 3.
    for number, step in enumerate(steps, start=1):
        result = _run_step(step, current_text)
        results.append(result)
        log.append({
            "step": number,
            "agent": step.agent.name,
            "model": result.model,
            "status": result.status,
        })

        # Stop on anything that is not ok: failed, or needs instructor check.
        if result.status != STATUS_OK:
            detail = "; ".join(result.errors) if result.errors else "no details"
            message = f"Stopped at step {number} ({step.agent.name}): {result.status}. {detail}."
            return PipelineResult(
                status=result.status,
                results=results,
                log=log,
                stopped_at=number,
                message=message,
            )

        current_text = result.text  # hand this step's answer to the next step

    # Every step was ok. Use "step" or "steps" so the sentence reads correctly.
    word = "step" if len(steps) == 1 else "steps"
    return PipelineResult(
        status=STATUS_OK,
        results=results,
        log=log,
        stopped_at=None,
        message=f"Pipeline finished: {len(steps)} {word} ok.",
    )
