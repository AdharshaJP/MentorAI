# Bridge between FastAPI and the agentic LangGraph workflow.
#
# Responsibilities:
#   1. Load the student's persistent LearningProfile from disk
#   2. Translate MentorRequest → fully-initialised MentorState
#   3. Run the compiled graph via ainvoke (async, returns final state)
#   4. Extract MentorFeedback from final state (includes conversation history
#      and this-session discoveries for the frontend)
#
# The route layer, schemas, and frontend depend only on BaseMentorService.analyze(),
# which is why the abstraction exists — the implementation can swap freely.

import json
import logging

from app.graph.graph import build_mentor_graph
from app.graph.learning_profile import load_profile, profile_to_prompt_context
from app.graph.pedagogy import get_resolved, get_unresolved, parse_concept_graph
from app.graph.state import MentorState
from app.graph.journal import LearningJournalEntry
from app.models.schemas import ConversationTurn, JournalEntrySummary, MentorFeedback, MentorRequest, VisualizationRecommendation
from app.services.mentor_service import BaseMentorService

logger = logging.getLogger("mentorai.trace")

_ACTION_LABELS = {
    "ASK_GUIDING_QUESTION": "ASK_QUESTION",
    "GENERATE_HINT":        "GIVE_HINT",
    "ESCALATE_HINT":        "ESCALATE_HINT",
    "REFLECTION":           "REFLECT",
    "ASSESS_DISCOVERY":     "ASSESS_DISCOVERY",
    "ANALYZE_COMBINED":     "ANALYZE",
    "INTUITION_ANALYSIS":   "ANALYZE",
    "CODE_ANALYSIS":        "ANALYZE",
    "UPDATE_PROFILE":       "UPDATE_PROFILE",
}


def _build_trace(state: MentorState) -> dict:
    graph    = parse_concept_graph(state.get("concept_graph_json", ""))
    resolved = get_resolved(graph)
    unresolved = get_unresolved(graph)

    # Last student-facing action from action_history
    history  = state.get("action_history", [])
    facing   = [a for a in reversed(history) if a in _ACTION_LABELS]
    decision = _ACTION_LABELS.get(facing[0], facing[0]) if facing else "UNKNOWN"

    # Next goal: current learning goal, falling back to first unresolved node
    next_goal = (
        state.get("current_learning_goal")
        or (unresolved[0] if unresolved else "none")
    )

    return {
        "resolved_concepts":    resolved,
        "current_bottleneck":   state.get("current_unresolved_concept") or (unresolved[0] if unresolved else ""),
        "active_misconception": state.get("misconception") or None,
        "router_decision":      decision,
        "hint_level":           state.get("hint_level", 1),
        "next_goal":            next_goal,
        "stuck_turn_count":     state.get("stuck_turn_count", 0),
        "response_mode":        state.get("current_response_mode", "QUESTION"),
        "router_reasoning":     state.get("router_reasoning", ""),
        "visualization": {
            "detected":      bool(state.get("visualization_show", False)),
            "topic":         state.get("visualization_topic", ""),
            "trigger_type":  state.get("visualization_trigger_type", "none"),
            "confidence":    state.get("visualization_confidence", 0),
        },
    }


class LangGraphMentorService(BaseMentorService):
    """
    Runs the agentic mentor graph for each student submission.

    The graph is compiled once at startup (topology validation, expensive).
    ainvoke() per request is cheap — it just executes the precompiled nodes.
    """

    def __init__(self):
        self._graph = build_mentor_graph()

    async def analyze(self, request: MentorRequest) -> MentorFeedback:
        # Load the student's persistent learning profile.
        # This gives the graph cross-session context: what concepts they've
        # independently discovered, recurring misconceptions, hint dependency.
        profile = load_profile(request.student_id)
        profile_json = profile.model_dump_json()

        # Serialise the incoming conversation history from Pydantic models → dicts
        # so it can pass through LangGraph's TypedDict state without issues.
        incoming_history = [
            {"role": t.role, "content": t.content, "turn_type": t.turn_type}
            for t in request.conversation_history
        ]

        # Every field in MentorState must be initialised here.
        # LangGraph raises KeyError if a node reads a key that was never set.
        #
        # List fields with operator.add reducers initialise as empty lists;
        # the incoming conversation history is injected directly so the graph
        # accumulates further turns on top of it.
        initial_state: MentorState = {
            # ── Identity ──────────────────────────────────────────────────────
            "student_id":    request.student_id,

            # ── Input ─────────────────────────────────────────────────────────
            "problem":       request.problem,
            "code":          request.code,
            "intuition":     request.intuition,
            "student_reply": request.student_reply,

            # ── Cross-session learning profile ────────────────────────────────
            "learning_profile_json": profile_json,

            # ── Control ───────────────────────────────────────────────────────
            "error":            None,
            "next_action":      "",
            "iteration_count":  0,
            "stuck_turn_count": 0,

            # ── Accumulated lists (operator.add reducers) ─────────────────────
            # Incoming history pre-populated so the graph appends new turns to it.
            "action_history":        [],
            "hint_history":          [],
            "conversation_history":  incoming_history,
            "discovery_this_session": [],

            # ── analyze_code outputs ──────────────────────────────────────────
            "complexity":            "",
            "code_notes":            "",
            "solution_is_optimal":   True,
            "optimal_approach_hint": "",

            # ── analyze_intuition outputs ─────────────────────────────────────
            "approach_analysis": "",
            "misconception":     None,
            "hint_level":        1,

            # ── Pedagogical concept tracking ───────────────────────────────────
            "concept_graph_json":          "",
            "current_learning_goal":       "",
            "current_unresolved_concept":  "",
            "reasoning_stage":             "exploration",

            # ── Local confusion ────────────────────────────────────────────────
            "confusion_type":         "conceptual",
            "active_local_confusion": "none",

            # ── Reveal pacing ──────────────────────────────────────────────────
            "mentor_reveal_level": 0,

            # ── Progression log (operator.add) ─────────────────────────────────
            "conceptual_progression_history": [],

            # ── Response mode ─────────────────────────────────────────────────
            "current_response_mode":        "QUESTION",
            "recent_breakthrough_detected": False,
            "learning_goal_resolved":       False,

            # ── Mentor response ───────────────────────────────────────────────
            "guidance":           "",
            "is_guiding_question": False,

            # ── Reflection ────────────────────────────────────────────────────
            "understanding_level": "unknown",
            "reflection_notes":    "",

            # ── Learning Journal (Phase 6) ────────────────────────────────────
            "journal_entry_json": "",

            # ── Visualization recommendation (Phase 5B) ───────────────────────
            "visualization_show":         False,
            "visualization_topic":        "",
            "visualization_title":        "",
            "visualization_url":          "",
            "visualization_reason":       "",
            "visualization_trigger_type": "none",
            "visualization_confidence":   0,

            # ── Debug ─────────────────────────────────────────────────────────
            "router_reasoning": "",
        }

        # ainvoke runs the full graph (potentially many cycles) and returns
        # the final state after the router chooses END_SESSION.
        final_state: MentorState = await self._graph.ainvoke(initial_state)

        if final_state.get("error"):
            raise ValueError(final_state["error"])

        # Build and emit the pedagogical debug trace.
        trace = _build_trace(final_state)
        logger.info("PEDAGOGICAL TRACE [%s]\n%s", request.student_id, json.dumps(trace, indent=2))

        # Rebuild conversation_history as Pydantic models for the response schema.
        conv_turns = [
            ConversationTurn(
                role=t["role"],
                content=t["content"],
                turn_type=t["turn_type"],
            )
            for t in final_state.get("conversation_history", [])
        ]

        # Build journal summary for the frontend
        journal_summary = JournalEntrySummary()
        journal_json = final_state.get("journal_entry_json", "")
        if journal_json:
            try:
                je = LearningJournalEntry.model_validate_json(journal_json)
                journal_summary = JournalEntrySummary(
                    created          = True,
                    problem_name     = je.problem_name,
                    breakthrough     = je.breakthrough,
                    final_pattern    = je.final_pattern,
                    reflection       = je.reflection,
                    confidence_score = je.confidence_score,
                )
            except Exception:
                pass

        viz_rec = VisualizationRecommendation(
            show         = bool(final_state.get("visualization_show", False)),
            topic        = final_state.get("visualization_topic", ""),
            title        = final_state.get("visualization_title", ""),
            url          = final_state.get("visualization_url", ""),
            reason       = final_state.get("visualization_reason", ""),
            trigger_type = final_state.get("visualization_trigger_type", "none"),
            confidence   = int(final_state.get("visualization_confidence", 0)),
        )

        return MentorFeedback(
            approach_analysis=final_state["approach_analysis"],
            complexity=final_state["complexity"],
            misconception=final_state.get("misconception"),
            hint_level=final_state["hint_level"],
            guidance=final_state["guidance"],
            is_guiding_question=final_state.get("is_guiding_question", False),
            discoveries_this_session=final_state.get("discovery_this_session", []),
            conversation_history=conv_turns,
            visualization_recommendation=viz_rec,
            journal_entry=journal_summary,
            debug_trace=trace,
        )
