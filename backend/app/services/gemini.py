# Gemini implementation of BaseMentorService.
#
# Responsibilities:
#   1. Send the system prompt + user message to Gemini
#   2. Extract valid JSON from the response (handles markdown code fences)
#   3. Validate the extracted JSON against MentorFeedback via Pydantic
#
# Nothing above this file knows about Gemini — the route and tests only
# import BaseMentorService, making this swappable without touching them.

import json
import os
import re

import google.generativeai as genai
from dotenv import load_dotenv
from pydantic import ValidationError

from app.models.schemas import MentorFeedback, MentorRequest
from app.prompts.mentor import MENTOR_SYSTEM_PROMPT, build_user_message
from app.services.mentor_service import BaseMentorService

load_dotenv()
genai.configure(api_key=os.environ["GEMINI_API_KEY"])

# GenerationConfig nudges Gemini toward clean JSON output:
# - response_mime_type tells the API we expect JSON (reduces markdown wrapping)
# - temperature=0.4 balances creativity with schema adherence; higher values
#   produce more varied language but more schema violations
_GENERATION_CONFIG = genai.GenerationConfig(
    response_mime_type="application/json",
    temperature=0.4,
)

# system_instruction is processed separately from the conversation history,
# which prevents the model from treating it as something the user said.
_model = genai.GenerativeModel(
    model_name="gemini-2.0-flash",
    system_instruction=MENTOR_SYSTEM_PROMPT,
    generation_config=_GENERATION_CONFIG,
)


def _extract_json(raw: str) -> dict:
    """
    Parse Gemini's response into a dict, handling two common output formats:
      1. Raw JSON string (ideal case — response_mime_type helps achieve this)
      2. JSON wrapped in ```json ... ``` markdown fences (fallback)

    Raises json.JSONDecodeError if neither format parses successfully,
    which the caller converts into a 502 HTTP error.
    """
    text = raw.strip()

    # Strip markdown code fences if present
    # Pattern: optional ```json or ``` at start, ``` at end
    fenced = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text)
    if fenced:
        text = fenced.group(1).strip()

    return json.loads(text)


def _validate_feedback(data: dict) -> MentorFeedback:
    """
    Run Pydantic validation on the parsed dict.
    Raises ValueError with field-level detail on schema mismatch,
    so the caller can surface a descriptive error instead of a generic 500.
    """
    try:
        return MentorFeedback(**data)
    except ValidationError as e:
        # Flatten Pydantic errors into a readable string
        errors = "; ".join(
            f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
            for err in e.errors()
        )
        raise ValueError(f"AI response failed schema validation: {errors}")


class GeminiMentorService(BaseMentorService):
    """
    Single-call Gemini implementation.

    Flow: user message → Gemini (JSON mode) → extract JSON → Pydantic validate → MentorFeedback

    When migrating to LangGraph, replace this class with LangGraphMentorService
    and update the binding in deps.py. The interface is identical.
    """

    async def analyze(self, request: MentorRequest) -> MentorFeedback:
        user_message = build_user_message(
            problem=request.problem,
            code=request.code,
            intuition=request.intuition,
        )

        response = await _model.generate_content_async(user_message)
        raw_text = response.text

        try:
            data = _extract_json(raw_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"AI returned non-JSON output: {e}. Raw: {raw_text[:200]}")

        return _validate_feedback(data)
