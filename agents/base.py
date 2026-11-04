"""Shared shape for every agent: one input and a profile in, one AgentResult out."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

STATUS_OK = "ok"
STATUS_FAILED = "failed"
STATUS_NEEDS_CHECK = "needs instructor check"
STATUSES = (STATUS_OK, STATUS_FAILED, STATUS_NEEDS_CHECK)


@dataclass(frozen=True)
class AgentResult:
    """What every agent returns. The status tells the orchestrator what to do next."""

    text: str
    model: str  # the deployment that produced the text
    status: str  # one of STATUSES
    sources: list = field(default_factory=list)  # what the agent read
    errors: list = field(default_factory=list)  # problems found in this step

    def __post_init__(self):
        if self.status not in STATUSES:
            raise ValueError(f"unknown status {self.status!r}, expected one of {STATUSES}")


class Agent(ABC):
    """Base class for every agent. Subclasses set a name and implement run."""

    name = ""

    @abstractmethod
    def run(self, input_text, *, profile, key_index=0) -> AgentResult:
        """Do the agent's work on input_text with the chosen profile and key, and return an AgentResult."""
