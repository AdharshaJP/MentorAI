# Groq implementation of BaseMentorService.
#
# Groq's API is OpenAI-compatible, so the SDK mirrors the openai library.
# Key advantage over Gemini for this use case:
#   response_format={"type": "json_object"} is a hard guarantee of valid JSON —
#   no regex fence-stripping needed (kept as a safety net anyway).
#
# Model choice: openai/gpt-oss-120b
#   The Llama 3.x models previously used here were retired from Groq's
#   catalog; gpt-oss-120b is the strongest chat model currently available
#   that still supports response_format=json_object.

import json
import os
import re

from groq import AsyncGroq
from dotenv import load_dotenv
from pydantic import ValidationError

from app.models.schemas import MentorFeedback, MentorRequest
from app.prompts.mentor import MENTOR_SYSTEM_PROMPT, build_user_message
from app.services.mentor_service import BaseMentorService

load_dotenv()

_api_key = os.getenv("GROQ_API_KEY")
if not _api_key:
    raise RuntimeError(
        "GROQ_API_KEY is not set. Add it to backend/.env and restart the server."
    )

# AsyncGroq is safe to share across requests — it manages its own connection pool.
_client = AsyncGroq(api_key=_api_key)

_MODEL = "openai/gpt-oss-120b"


def _extract_json(raw: str) -> dict:
    """
    Parse the model's response into a dict.
    response_format=json_object should guarantee clean JSON, but strip
    markdown fences defensively in case the model ignores the format hint.
    """
    text = raw.strip()
    fenced = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text)
    if fenced:
        text = fenced.group(1).strip()
    return json.loads(text)


def _validate_feedback(data: dict) -> MentorFeedback:
    """Validate parsed dict against MentorFeedback schema, surfacing field errors clearly."""
    try:
        return MentorFeedback(**data)
    except ValidationError as e:
        errors = "; ".join(
            f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
            for err in e.errors()
        )
        raise ValueError(f"AI response failed schema validation: {errors}")


class GroqMentorService(BaseMentorService):
    """
    Single-call Groq implementation.

    Flow: build messages → Groq chat completion (JSON mode)
          → extract JSON → Pydantic validate → MentorFeedback

    To migrate to LangGraph: implement BaseMentorService in a new file
    and update the binding in deps.py. Nothing else changes.
    """

    async def analyze(self, request: MentorRequest) -> MentorFeedback:
        user_message = build_user_message(
            problem=request.problem,
            code=request.code,
            intuition=request.intuition,
        )

        response = await _client.chat.completions.create(
            model=_MODEL,
            messages=[
                {"role": "system", "content": MENTOR_SYSTEM_PROMPT},
                {"role": "user",   "content": user_message},
            ],
            # json_object mode forces the model to output valid JSON —
            # the strongest schema-adherence guarantee Groq offers.
            response_format={"type": "json_object"},
            temperature=0.4,
        )

        raw_text = response.choices[0].message.content

        try:
            data = _extract_json(raw_text)
        except json.JSONDecodeError as e:
            raise ValueError(f"AI returned non-JSON output: {e}. Raw: {raw_text[:200]}")

        return _validate_feedback(data)
