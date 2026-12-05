# Unified mentor service — exactly 2 Groq calls per student message.
#
# Replaces LangGraphMentorService (deleted — see git history / the plan this
# was built from). That service split one message across up to 6 sequential
# Groq calls, one per LangGraph node. This service makes exactly 2:
#
#   1. ANALYSIS call — technical + reasoning + discovery analysis together
#      (previously 2-3 separate calls: analyze_code, analyze_intuition,
#      assess_discovery).
#   2. RESPONSE call — generates the one thing the student sees this turn,
#      in whichever mode Python decided deterministically from call 1's
#      output (previously a separate LLM router fallback + a dedicated node
#      per mode + a second journal-extraction call).
#
# All routing between the two calls is plain Python, reusing the existing
# pedagogy/journal/learning_profile helpers — nothing about the pedagogical
# RULES changed, only how many LLM calls it takes to apply them.
#
# Session continuity: MentorRequest.session_state is an opaque JSON blob the
# frontend stores and resends every turn (same pattern as
# conversation_history). It carries the concept graph, reveal level, hint
# level, stuck count, and hint history forward so each turn's ANALYSIS call
# builds on real prior state instead of starting blank.

import json
import logging
import os

from dotenv import load_dotenv
from groq import AsyncGroq

from app.graph.journal import (
    LearningJournalEntry,
    canonicalize_misconception,
    derive_confidence_score,
    normalize_pattern,
    save_journal_entry,
)
from app.graph.learning_profile import (
    apply_session_learnings,
    load_profile,
    profile_to_prompt_context,
    save_profile,
)
from app.graph.pedagogy import (
    all_concepts_resolved,
    clamp_reveal_level,
    concept_graph_summary,
    detect_named_technique,
    is_hypothesis,
    is_paradigm_trapped,
    merge_concept_graph,
    next_unresolved,
    parse_concept_graph,
    reveal_description,
    serialize_concept_graph,
    VALID_CONFUSION_TYPES,
    VALID_RESPONSE_MODES,
    VALID_STAGES,
)
from app.graph.visualization import detect_visualization_need, log_visualization_trace
from app.models.schemas import (
    ConversationTurn,
    JournalEntrySummary,
    MentorFeedback,
    MentorRequest,
    VisualizationRecommendation,
)
from app.prompts.mentor_unified import ANALYSIS_SYSTEM, RESPONSE_SYSTEM
from app.services.mentor_service import BaseMentorService

load_dotenv()
logger = logging.getLogger("mentorai.trace")

_api_key = os.getenv("GROQ_API_KEY")
if not _api_key:
    raise RuntimeError("GROQ_API_KEY is not set. Add it to backend/.env and restart the server.")

_client = AsyncGroq(api_key=_api_key)
_MODEL = "openai/gpt-oss-120b"

_TURN_TYPE_BY_MODE = {
    "QUESTION":  "guiding_question",
    "HINT":      "hint",
    "ESCALATE":  "escalation",
    "CONFIRM":   "confirmation",
    "REINFORCE": "reinforcement",
    "DISCOVER":  "discovery_acknowledgment",
    "SUMMARY":   "reflection",
}


def _parse_json(raw: str) -> dict:
    import re
    text = raw.strip()
    fenced = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text)
    if fenced:
        text = fenced.group(1).strip()
    return json.loads(text)


def _recent_conversation(turns: list[dict], n: int = 8) -> str:
    recent = turns[-n:]
    if not recent:
        return "(no prior conversation)"
    lines = []
    for t in recent:
        prefix = "Student" if t["role"] == "student" else "Mentor"
        lines.append(f"{prefix} [{t['turn_type']}]: {t['content'][:300]}")
    return "\n".join(lines)


class UnifiedMentorService(BaseMentorService):
    """Single-session-state, 2-call-per-message mentor implementation."""

    async def analyze(self, request: MentorRequest) -> MentorFeedback:
        profile = load_profile(request.student_id)

        try:
            session_state = json.loads(request.session_state) if request.session_state else {}
        except Exception:
            session_state = {}

        conv_history = [
            {"role": t.role, "content": t.content, "turn_type": t.turn_type}
            for t in request.conversation_history
        ]
        latest_reply = (request.student_reply or "").strip()

        # Record the student's own turn before anything else — mirrors the
        # old process_input node. Without this the student's submission/reply
        # never appears in the thread the frontend renders.
        if latest_reply:
            conv_history.append({"role": "student", "content": latest_reply, "turn_type": "reply"})
        else:
            conv_history.append({
                "role": "student",
                "turn_type": "submission",
                "content": (
                    f"**Problem:** {request.problem}\n\n"
                    f"**Code:**\n```\n{request.code}\n```\n\n"
                    f"**My approach:** {request.intuition or '(not provided)'}"
                ),
            })

        prior_graph = session_state.get("concept_graph", {})
        prior_reveal = session_state.get("mentor_reveal_level", 0)
        prior_hint_level = session_state.get("hint_level", 1)
        prior_stuck = session_state.get("stuck_turn_count", 0)
        prior_unresolved = session_state.get("current_unresolved_concept", "")
        hint_history = session_state.get("hint_history", [])
        discoveries_all = session_state.get("discovery_this_session", [])

        # ── Call 1: combined technical + reasoning + discovery analysis ────────
        analysis_data = await self._run_analysis(
            request=request,
            latest_reply=latest_reply,
            conv_history=conv_history,
            prior_graph=prior_graph,
            profile_ctx=profile_to_prompt_context(profile),
            hint_history=hint_history,
        )

        # ── Merge concept graph (True never reverts) ────────────────────────────
        new_graph = merge_concept_graph(prior_graph, analysis_data.get("concept_graph", {}))

        # Safety net: the analysis call regenerates concept_graph keys freely
        # each turn and can reword a concept it already covered (e.g.
        # "constant_time_lookup" -> "complement_lookup_constant_time"), which
        # leaves the ORIGINAL key stuck False forever since merge_concept_graph
        # matches by exact key string. If the model just credited real progress
        # (discovery / breakthrough / confirmation) but the concept it was
        # actually targeting last turn is still False after the merge, trust
        # the signal over the possibly-renamed key and force it True.
        progress_signal = (
            bool(analysis_data.get("discovery_detected"))
            or bool(analysis_data.get("recent_breakthrough_detected"))
            or analysis_data.get("response_mode") == "CONFIRMATION"
        )
        if progress_signal and prior_unresolved and prior_unresolved in new_graph and not new_graph[prior_unresolved]:
            new_graph[prior_unresolved] = True

        unresolved = next_unresolved(new_graph)
        current_unresolved = unresolved or analysis_data.get("current_unresolved_concept", "")

        confusion_type = analysis_data.get("confusion_type", "conceptual")
        if confusion_type not in {"conceptual", "implementation", "clarification", "complexity", "syntax"}:
            confusion_type = "conceptual"
        local_conf = analysis_data.get("active_local_confusion", "none")
        if local_conf not in VALID_CONFUSION_TYPES:
            local_conf = "none"
        stage = analysis_data.get("reasoning_stage", "exploration")
        if stage not in VALID_STAGES:
            stage = "exploration"
        response_mode = analysis_data.get("response_mode", "QUESTION")
        if response_mode not in VALID_RESPONSE_MODES:
            response_mode = "QUESTION"

        is_initial_build = not latest_reply
        adjustment = 0 if is_initial_build else int(analysis_data.get("reveal_level_adjustment", 0))
        new_reveal = clamp_reveal_level(prior_reveal + adjustment)

        concept_changed = bool(current_unresolved) and current_unresolved != prior_unresolved
        progress_made = (
            bool(analysis_data.get("progression_note", "").strip())
            or concept_changed
            or bool(analysis_data.get("recent_breakthrough_detected"))
            or bool(detect_named_technique(latest_reply))
        )
        new_stuck = 0 if progress_made else prior_stuck + 1

        learning_resolved = bool(analysis_data.get("learning_goal_resolved")) or all_concepts_resolved(new_graph)

        discovery_detected = bool(analysis_data.get("discovery_detected"))
        discovery_concept = analysis_data.get("discovery_concept", "")
        if discovery_detected and discovery_concept and discovery_concept not in discoveries_all:
            discoveries_all = discoveries_all + [discovery_concept]
        elif discovery_detected and not discovery_concept:
            discovery_detected = False  # can't credit a nameless discovery

        # A mentor turn in CONFIRM/REINFORCE/DISCOVER mode affirms but asks
        # nothing — fine once, but two of those in a row leaves the student
        # with no next step while concepts remain unresolved. Find the mode
        # of the last mentor turn so _decide_turn_mode can refuse to repeat
        # that pattern back-to-back.
        _mode_by_turn_type = {v: k for k, v in _TURN_TYPE_BY_MODE.items()}
        last_mentor_mode = next(
            (_mode_by_turn_type.get(t["turn_type"]) for t in reversed(conv_history) if t["role"] == "mentor"),
            None,
        )

        # ── Deterministic turn-mode decision (no LLM — replaces the old router) ─
        turn_mode, new_hint_level = self._decide_turn_mode(
            learning_resolved=learning_resolved,
            response_mode=response_mode,
            local_conf=local_conf,
            discovery_detected=discovery_detected,
            stuck=new_stuck,
            prior_hint_level=prior_hint_level,
            current_unresolved=current_unresolved,
            last_mentor_mode=last_mentor_mode,
        )

        questions_asked = sum(1 for t in conv_history if t.get("turn_type") == "guiding_question")
        prior_questions = [t["content"][:150] for t in conv_history if t.get("turn_type") == "guiding_question"]
        prior_hints = hint_history[-5:]

        # ── Call 2: response generation (mode-aware) ────────────────────────────
        response_data = await self._run_response(
            request=request,
            mode=turn_mode,
            hint_level=new_hint_level,
            stuck=new_stuck,
            local_conf=local_conf,
            analysis_data=analysis_data,
            current_unresolved=current_unresolved,
            new_graph=new_graph,
            reveal_level=new_reveal,
            stage=stage,
            latest_reply=latest_reply,
            prior_questions=prior_questions,
            prior_hints=prior_hints,
            discovery_concept=discovery_concept if discovery_detected else "",
            conv_history=conv_history,
            profile_ctx=profile_to_prompt_context(profile),
            session_complete=learning_resolved,
        )

        guidance = response_data.get("guidance", "")
        turn_type = _TURN_TYPE_BY_MODE.get(turn_mode, "hint")
        is_guiding_question = turn_mode == "QUESTION"

        new_turn = {"role": "mentor", "content": guidance, "turn_type": turn_type}
        conv_history = conv_history + [new_turn]

        if turn_mode in {"HINT", "ESCALATE"}:
            hint_history = hint_history + [guidance]

        # ── Visualization detection (pure Python, no LLM) ───────────────────────
        viz_result = detect_visualization_need(
            student_reply=latest_reply,
            stuck_turn_count=new_stuck,
            hint_history=hint_history,
            concept_graph_json=serialize_concept_graph(new_graph),
            current_unresolved_concept=current_unresolved,
            action_history=[turn_mode] * (2 if turn_mode == "ESCALATE" else 1),
        )
        log_visualization_trace(
            student_id=request.student_id, result=viz_result,
            student_reply=latest_reply, concept=current_unresolved,
        )

        # ── Session-complete: persist journal + profile immediately ────────────
        journal_summary = JournalEntrySummary()
        if learning_resolved:
            final_pattern = normalize_pattern(analysis_data.get("final_pattern", ""))
            misconception = analysis_data.get("misconception") or ""
            confidence = derive_confidence_score(
                understanding_level="high" if new_stuck == 0 else ("medium" if new_stuck < 2 else "low"),
                hints_given=len(hint_history),
                discoveries=discoveries_all,
            )
            entry = LearningJournalEntry(
                problem_name=request.problem[:80],
                category="",
                difficulty="unknown",
                initial_approach=request.intuition[:200] if request.intuition else "",
                misconception=misconception,
                successful_hint=response_data.get("successful_hint", ""),
                breakthrough=response_data.get("breakthrough", "") or (discoveries_all[-1] if discoveries_all else ""),
                key_insight=response_data.get("key_insight", ""),
                final_pattern=final_pattern,
                reflection=response_data.get("reflection", ""),
                confidence_score=confidence,
            )
            save_journal_entry(entry, request.student_id)

            profile = apply_session_learnings(
                profile,
                discoveries=discoveries_all,
                misconception=misconception or None,
                solution_is_optimal=bool(analysis_data.get("is_optimal", True)),
                hint_count=len(hint_history),
                conversation_history=conv_history,
                visualization_show=viz_result.show,
                visualization_topic=viz_result.topic,
                problem=request.problem,
            )
            if final_pattern:
                from app.graph.learning_profile import increment_strength
                profile = increment_strength(profile, final_pattern)
            save_profile(profile, request.student_id)

            journal_summary = JournalEntrySummary(
                created=True,
                problem_name=entry.problem_name,
                breakthrough=entry.breakthrough,
                final_pattern=entry.final_pattern,
                reflection=entry.reflection,
                confidence_score=entry.confidence_score,
            )

        # ── Build next turn's session_state ─────────────────────────────────────
        next_session_state = json.dumps({
            "concept_graph": new_graph,
            "mentor_reveal_level": new_reveal,
            "hint_level": new_hint_level,
            "stuck_turn_count": new_stuck,
            "current_unresolved_concept": current_unresolved if not learning_resolved else "",
            "current_learning_goal": analysis_data.get("current_learning_goal", ""),
            "reasoning_stage": stage,
            "hint_history": hint_history[-10:],
            "discovery_this_session": discoveries_all,
        })

        trace = {
            "resolved_concepts": [k for k, v in new_graph.items() if v],
            "current_bottleneck": current_unresolved,
            "active_misconception": analysis_data.get("misconception"),
            "turn_mode": turn_mode,
            "hint_level": new_hint_level,
            "stuck_turn_count": new_stuck,
            "response_mode": response_mode,
            "session_complete": learning_resolved,
        }
        logger.info("MENTOR TRACE [%s]\n%s", request.student_id, json.dumps(trace, indent=2, default=str))

        return MentorFeedback(
            approach_analysis=analysis_data.get("approach_analysis", ""),
            complexity=analysis_data.get("complexity", ""),
            misconception=analysis_data.get("misconception") or None,
            hint_level=max(1, min(3, new_hint_level)),
            guidance=guidance,
            is_guiding_question=is_guiding_question,
            discoveries_this_session=discoveries_all,
            conversation_history=[ConversationTurn(**t) for t in conv_history],
            visualization_recommendation=VisualizationRecommendation(**viz_result.to_dict()),
            journal_entry=journal_summary,
            debug_trace=trace,
            session_complete=learning_resolved,
            session_state=next_session_state,
        )

    # ── Call 1 ───────────────────────────────────────────────────────────────────

    async def _run_analysis(
        self, *, request: MentorRequest, latest_reply: str, conv_history: list[dict],
        prior_graph: dict, profile_ctx: str, hint_history: list[str],
    ) -> dict:
        has_prior_conversation = bool(conv_history)
        existing_graph_json = serialize_concept_graph(prior_graph) if prior_graph else ""

        if not existing_graph_json and has_prior_conversation:
            mode_context = (
                "MODE: REBUILD WITH HISTORY — no concept graph was carried forward but prior "
                "conversation exists. Build the graph AND use the conversation to mark concepts "
                "already demonstrated as True.\n"
            )
        elif not existing_graph_json:
            mode_context = "MODE: INITIAL — build the concept graph from scratch. No prior conversation.\n"
        else:
            mode_context = (
                f"MODE: UPDATE — concept graph already exists (shown below). Update it based on "
                f"the latest reply. Do NOT rebuild from scratch.\nEXISTING CONCEPT GRAPH:\n{existing_graph_json}\n"
                f"CRITICAL: copy every existing key's EXACT string into your output, unchanged "
                f"(only flipping false -> true where earned). Never rename, reword, or paraphrase an "
                f"existing key — even a tiny wording change leaves the original stuck false forever "
                f"and creates a duplicate. Only add a brand-new key for a concept that has no existing "
                f"key at all.\n"
            )

        named_technique = detect_named_technique(latest_reply)
        hypothesis_flag = latest_reply and is_hypothesis(latest_reply) and not named_technique

        user_msg = (
            mode_context
            + f"\nProblem:\n{request.problem}\n\n"
            f"Code:\n```\n{request.code}\n```\n\n"
            f"Student's stated intuition: {request.intuition or '(not provided)'}\n"
            f"Student's latest reply: {latest_reply or '(none — initial submission)'}\n"
            + (f"[TECHNIQUE NAMED: student independently named '{named_technique}'. Partial breakthrough — "
               f"they have the label, not the structural understanding. Target WHY it's valid next.]\n"
               if named_technique else "")
            + (f"[HYPOTHESIS SIGNAL: student proposed an idea — '{latest_reply[:80]}'. Set "
               f"current_unresolved_concept = 'evaluate_student_hypothesis: ...'. response_mode = QUESTION.]\n"
               if hypothesis_flag else "")
            + f"\nPrior hints given (do not credit discoveries already revealed this way):\n"
            + ("\n".join(f"  • {h[:180]}" for h in hint_history[-5:]) or "  (none)")
            + f"\n\nRecent conversation:\n{_recent_conversation(conv_history, n=10)}\n\n"
            f"Student learning profile:\n{profile_ctx}"
        )

        response = await _client.chat.completions.create(
            model=_MODEL,
            messages=[{"role": "system", "content": ANALYSIS_SYSTEM}, {"role": "user", "content": user_msg}],
            response_format={"type": "json_object"},
            temperature=0.25,
        )
        return _parse_json(response.choices[0].message.content)

    # ── Deterministic routing (no LLM) ──────────────────────────────────────────

    _NO_QUESTION_MODES = {"CONFIRM", "REINFORCE", "DISCOVER"}

    def _decide_turn_mode(
        self, *, learning_resolved: bool, response_mode: str, local_conf: str,
        discovery_detected: bool, stuck: int, prior_hint_level: int,
        current_unresolved: str = "", last_mentor_mode: str | None = None,
    ) -> tuple[str, int]:
        if learning_resolved:
            return "SUMMARY", prior_hint_level

        mode, hint_level = self._pick_mode(
            response_mode=response_mode, local_conf=local_conf,
            discovery_detected=discovery_detected, stuck=stuck, prior_hint_level=prior_hint_level,
        )

        # Never affirm twice in a row with nothing to act on while concepts
        # remain unresolved — the student is left stuck with no question or
        # hint to move on. Force the next concept to be targeted instead.
        if (
            mode in self._NO_QUESTION_MODES
            and last_mentor_mode in self._NO_QUESTION_MODES
            and current_unresolved
        ):
            return "QUESTION", prior_hint_level

        return mode, hint_level

    def _pick_mode(
        self, *, response_mode: str, local_conf: str,
        discovery_detected: bool, stuck: int, prior_hint_level: int,
    ) -> tuple[str, int]:
        if response_mode == "CONFIRMATION":
            return "CONFIRM", prior_hint_level
        if response_mode == "REINFORCEMENT":
            return "REINFORCE", prior_hint_level
        if local_conf in {"clarification", "syntax", "implementation", "complexity"}:
            return "HINT", prior_hint_level
        if local_conf in {"abstraction", "invariant"}:
            return "QUESTION", prior_hint_level
        if discovery_detected:
            return "DISCOVER", prior_hint_level
        if stuck >= 2:
            return "ESCALATE", min(3, prior_hint_level + 1)
        if stuck == 1:
            return "HINT", prior_hint_level
        return "QUESTION", prior_hint_level

    # ── Call 2 ───────────────────────────────────────────────────────────────────

    async def _run_response(
        self, *, request: MentorRequest, mode: str, hint_level: int, stuck: int,
        local_conf: str, analysis_data: dict, current_unresolved: str, new_graph: dict,
        reveal_level: int, stage: str, latest_reply: str, prior_questions: list[str],
        prior_hints: list[str], discovery_concept: str, conv_history: list[dict],
        profile_ctx: str, session_complete: bool,
    ) -> dict:
        named_technique = detect_named_technique(latest_reply)
        paradigm_trapped = is_paradigm_trapped(latest_reply)

        user_msg = (
            f"MODE FOR THIS TURN: {mode}\n"
            f"hint_level: {hint_level} (1-3, relevant only if MODE is HINT)\n"
            f"stuck_turn_count: {stuck} (relevant only if MODE is ESCALATE)\n"
            + (f"discovered_concept: {discovery_concept}\n" if mode == "DISCOVER" else "")
            + f"\nProblem:\n{request.problem}\n\n"
            f"Student's code:\n```\n{request.code}\n```\n\n"
            f"TARGET CONCEPT: {current_unresolved or '(none identified)'}\n"
            f"Active learning goal: {analysis_data.get('current_learning_goal', '(not set)')}\n"
            f"Reasoning stage: {stage}\n"
            f"Reveal level: {reveal_level} — {reveal_description(reveal_level)}\n"
            + (f"Active local confusion: {local_conf} — student's message: \"{latest_reply}\"\n" if local_conf != "none" else "")
            + f"\nWhat student understands: {analysis_data.get('approach_analysis', '(not analyzed)')}\n"
            f"Concept graph:\n{concept_graph_summary(new_graph)}\n\n"
            + (f"[TECHNIQUE NAMED: student said '{named_technique}'. Assess applicability per the rules.]\n"
               if named_technique else "")
            + (f"[PARADIGM TRAP SIGNAL: do not repeat prior pressure point — reframe.]\n" if paradigm_trapped else "")
            + f"\nPrior guiding questions (do not repeat these angles):\n"
            + ("\n".join(f"  • {q}" for q in prior_questions) or "  (none)")
            + f"\n\nPrior hints (do not repeat, advance past them):\n"
            + ("\n".join(f"  • {h[:180]}" for h in prior_hints) or "  (none)")
            + (f"\n\nStudent's latest reply: {latest_reply}" if latest_reply else "")
            + f"\n\nRecent conversation:\n{_recent_conversation(conv_history, n=6)}\n\n"
            f"Student learning profile:\n{profile_ctx}"
            + ("\n\nSESSION COMPLETE — fill the journal fields from this conversation." if session_complete else "")
        )

        response = await _client.chat.completions.create(
            model=_MODEL,
            messages=[{"role": "system", "content": RESPONSE_SYSTEM}, {"role": "user", "content": user_msg}],
            response_format={"type": "json_object"},
            temperature=0.4,
        )
        return _parse_json(response.choices[0].message.content)
