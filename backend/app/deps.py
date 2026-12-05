# Dependency injection bindings.
# Change the import and instantiation here to swap the entire backend.
# The route, schemas, and frontend are unaffected.

from app.services.unified_mentor_service import UnifiedMentorService
from app.services.mentor_service import BaseMentorService

_mentor_service: BaseMentorService = UnifiedMentorService()


def get_mentor_service() -> BaseMentorService:
    return _mentor_service
