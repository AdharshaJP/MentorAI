# Mentor route — intentionally thin.
# All logic (AI call, JSON parsing, validation) lives in the service layer.
# The route's only jobs: accept HTTP, call the service, return HTTP.

from fastapi import APIRouter, Depends, HTTPException

from app.deps import get_mentor_service
from app.models.schemas import MentorRequest, MentorResponse
from app.services.mentor_service import BaseMentorService

router = APIRouter()


@router.post("/mentor", response_model=MentorResponse)
async def mentor(
    request: MentorRequest,
    service: BaseMentorService = Depends(get_mentor_service),
):
    """
    Accepts the student's problem, code, and intuition.
    Returns structured mentor feedback validated against MentorFeedback schema.
    """
    try:
        feedback = await service.analyze(request)
        return MentorResponse(feedback=feedback)
    except ValueError as e:
        # ValueError = schema mismatch or JSON parse failure (AI-side problem)
        raise HTTPException(status_code=502, detail=str(e))
    except Exception as e:
        # Catch-all for network errors, quota exceeded, etc.
        raise HTTPException(status_code=502, detail=f"AI service error: {str(e)}")
