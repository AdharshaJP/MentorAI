# Abstract service interface — the key to LangGraph-ready architecture.
#
# Why an abstract base class?
# The FastAPI route and tests depend only on BaseMentorService.analyze().
# Today that's fulfilled by GeminiMentorService (single API call + JSON parse).
# Tomorrow you can drop in a LangGraphMentorService that runs a multi-node
# graph (intuition analysis → misconception detection → hint selection) and
# nothing else in the codebase changes — just swap the binding in deps.py.
#
# LangGraph migration path:
#   1. Implement LangGraphMentorService(BaseMentorService)
#   2. Change get_mentor_service() in deps.py to return LangGraphMentorService()
#   3. Done — route, tests, and frontend are untouched.

from abc import ABC, abstractmethod
from app.models.schemas import MentorRequest, MentorFeedback


class BaseMentorService(ABC):
    """
    Contract that all mentor backend implementations must satisfy.
    Each implementation receives a MentorRequest and returns a validated
    MentorFeedback — the mechanism (single LLM call, graph, chain) is hidden.
    """

    @abstractmethod
    async def analyze(self, request: MentorRequest) -> MentorFeedback:
        """
        Analyze the student's submission and return structured feedback.
        Implementations must raise an exception on failure — never return None.
        """
        ...
