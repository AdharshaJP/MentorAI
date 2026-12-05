# Abstract service interface — lets the mentor backend be swapped freely.
#
# Why an abstract base class?
# The FastAPI route depends only on BaseMentorService.analyze(). Today
# that's fulfilled by UnifiedMentorService (exactly 2 Groq calls per
# message: one combined analysis call, one response-generation call — see
# app/services/unified_mentor_service.py). To swap implementations:
#   1. Implement YourService(BaseMentorService)
#   2. Change the binding in app/deps.py
#   3. Done — route and frontend are untouched.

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
