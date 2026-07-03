# Dependency injection bindings.
# Change the import and instantiation here to swap the entire backend.
# The route, schemas, and frontend are unaffected.

from app.services.langgraph_service import LangGraphMentorService
from app.services.mentor_service import BaseMentorService

# The graph is compiled once here at startup — compile() validates the
# topology and is expensive. ainvoke() per request is cheap.
_mentor_service: BaseMentorService = LangGraphMentorService()


def get_mentor_service() -> BaseMentorService:
    return _mentor_service
