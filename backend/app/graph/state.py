# ─────────────────────────────────────────────────────────────────────────────
# MentorState — shared workflow state for the stateful adaptive mentor graph.
#
# ── Two types of state, one TypedDict ────────────────────────────────────────
# This TypedDict carries BOTH types of state described in the architecture:
#
#   1. WORKFLOW STATE (per-session): problem, code, analysis outputs, hints,
#      conversation history, routing decisions — resets each request.
#
#   2. LEARNING PROGRESS STATE (cross-session): serialized as learning_profile_json
#      so it can pass through LangGraph's TypedDict without nested type issues.
#      The service layer loads it from disk at entry and saves it at exit.
#
# ── Accumulation reducers (operator.add) ─────────────────────────────────────
# Fields annotated with operator.add append rather than overwrite:
#   node returns {"action_history": ["CODE_ANALYSIS"]}
#   → LangGraph calls operator.add(existing, ["CODE_ANALYSIS"])
#   → list grows without any node needing to read the current value first
#
# ── How state drives routing decisions ───────────────────────────────────────
# The router reads a compact summary each cycle. Fields that influence routing:
#   code_notes empty?             → CODE_ANALYSIS
#   approach_analysis empty?      → INTUITION_ANALYSIS
#   "ASK_GUIDING_QUESTION" in history?  → student got a question; evaluate reply
#   hint_history empty?           → ASK_GUIDING_QUESTION (never jump to hint first)
#   understanding_level = "high"  → UPDATE_PROFILE → END_SESSION
#   misconception recurring?      → reference learning_profile_json in hints
# ─────────────────────────────────────────────────────────────────────────────

import operator
from typing import Annotated, Optional

from typing_extensions import TypedDict

# Hard cap on router cycles.  Generous enough to allow:
#   router × CODE_ANALYSIS × INTUITION_ANALYSIS × ASSESS_DISCOVERY
#   × ASK_GUIDING_QUESTION × GENERATE_HINT × REFLECTION
#   × UPDATE_PROFILE × END_SESSION
MAX_ITERATIONS = 14


class MentorState(TypedDict):
    # ── Student identity ──────────────────────────────────────────────────────
    student_id: str   # used to load/save the correct profile file

    # ── Student input (set at entry, never mutated) ───────────────────────────
    problem: str
    code: str
    intuition: str
    # Follow-up text the student types in response to a mentor guiding question.
    # Empty string on initial submission; populated on follow-up turns.
    student_reply: str

    # ── Control flow ──────────────────────────────────────────────────────────
    error: Optional[str]
    next_action: str          # written by router_agent, read by conditional edge
    iteration_count: int      # incremented by router each cycle; stops at MAX_ITERATIONS

    # How many consecutive student replies have made no progress on current_unresolved_concept.
    # Set by analyze_intuition: incremented when concept unchanged + no progression note,
    # reset to 0 when concept changes or progression is detected.
    # Router uses this for automatic escalation rather than relying on LLM judgment.
    #   0   — fresh concept, no attempts yet
    #   1   — one reply with no progress → give a hint
    #   2   — two replies with no progress → escalate hint
    #   3+  — three or more → strongest escalation / paradigm reframe
    stuck_turn_count: int

    # ── Accumulated session lists ─────────────────────────────────────────────
    # operator.add reducer: each node returns only its new items;
    # LangGraph appends them without the node needing to read the existing list.
    action_history: Annotated[list[str], operator.add]
    hint_history:   Annotated[list[str], operator.add]

    # ── Conversation history (operator.add) ───────────────────────────────────
    # Each turn: {"role": "student"|"mentor", "content": str, "turn_type": str}
    # turn_type values: "submission" | "reply" | "guiding_question" |
    #                   "hint" | "escalation" | "discovery_acknowledgment" | "reflection"
    # Accumulated across the session; the full thread is returned to the frontend.
    conversation_history: Annotated[list[dict], operator.add]

    # ── Learning profile (cross-session) ─────────────────────────────────────
    # Serialised JSON string of LearningProfile to avoid nested TypedDict issues.
    # Loaded from disk by the service layer at session start.
    # Written back to disk by update_profile node at session end.
    # Nodes that need profile data deserialise it locally; only update_profile
    # writes it back to state (and disk).
    learning_profile_json: str

    # ── Discovery tracking ────────────────────────────────────────────────────
    # Concepts the student independently surfaced THIS session.
    # operator.add reducer: each assess_discovery call appends its findings.
    # The update_profile node moves these into learning_profile_json at session end.
    discovery_this_session: Annotated[list[str], operator.add]

    # ── Code analysis outputs (analyze_code) ─────────────────────────────────
    complexity: str    # "Time: O(?) — ... | Space: O(?) — ... | Optimal: O(?)"
    code_notes: str    # internal technical summary; never shown to student

    # True if the submitted code is already the optimal approach for this problem.
    # False means a fundamentally better approach exists (different algorithm, not just constant factor).
    solution_is_optimal: bool

    # When solution_is_optimal is False: behavioral description of the direction toward
    # the optimal approach — no technique names, describes WHAT the insight enables.
    # Example: "checking feasibility for a candidate answer in O(n) avoids iterating K times"
    # Empty string when solution_is_optimal is True.
    optimal_approach_hint: str

    # ── Intuition analysis outputs (analyze_intuition) ────────────────────────
    approach_analysis: str       # what the student understands correctly (user-facing)
    misconception: Optional[str] # key conceptual gap RIGHT NOW, or None
    hint_level: int              # 1=nudge 2=directional 3=structural; can escalate

    # ── Pedagogical concept tracking ──────────────────────────────────────────
    # concept_graph_json: problem-specific map of {concept: understood}.
    # Built during first INTUITION_ANALYSIS; updated after each student reply.
    # The router reads this to identify which conceptual node to target next.
    # Serialized as JSON string to pass cleanly through the TypedDict.
    concept_graph_json: str

    # Active learning goal — the specific conceptual thread being pursued right now.
    # Prevents topic drift: every mentor output must target THIS goal.
    current_learning_goal: str

    # The single next unresolved node in the concept graph.
    # guide_with_question and generate_hint target ONLY this concept.
    current_unresolved_concept: str

    # Reasoning stage — WHERE in the conceptual chain the student is:
    #   exploration → invariant → elimination → mechanism → mastery
    reasoning_stage: str

    # ── Local confusion (from student's latest reply) ─────────────────────────
    # Confusion type specific to the student's CURRENT reply — not the overall gap.
    # The mentor resolves this FIRST before continuing broader guidance.
    #   conceptual     — wrong or incomplete high-level understanding
    #   implementation — right idea, wrong implementation detail
    #   clarification  — specific "how does X work here?" question
    #   complexity     — misunderstanding about time/space trade-offs
    #   abstraction    — can't connect code to abstract concept
    #   invariant      — doesn't see what property holds/breaks
    #   syntax         — language/API question
    #   none           — no immediate blockage
    confusion_type: str         # overall confusion classification
    active_local_confusion: str # confusion in THIS specific reply (resolved before broader hints)

    # ── Reveal pacing ─────────────────────────────────────────────────────────
    # Controls what the mentor is allowed to disclose.
    # 0 = questions only · 1 = behavioral nudges · 2 = invariant guidance
    # 3 = mechanism description · 4 = technique names allowed
    # 5 = implementation guidance allowed
    # Advances when student demonstrates understanding; never retreats.
    mentor_reveal_level: int

    # ── Accumulated progression log (operator.add) ────────────────────────────
    # One-line milestones appended whenever understanding advances.
    # Used by reflect and generate_hint to reference earlier progress naturally.
    # Example entry: "understood complement relationship after second exchange"
    conceptual_progression_history: Annotated[list[str], operator.add]

    # ── Response mode (set by analyze_intuition each turn) ───────────────────
    # Drives whether guide_with_question asks, confirms, clarifies, or wraps up.
    # QUESTION | CONFIRMATION | CLARIFICATION | REINFORCEMENT | SUMMARY
    current_response_mode: str

    # True if the student's latest reply contained a clear conceptual leap.
    # Used by the router to skip further questioning after a breakthrough.
    recent_breakthrough_detected: bool

    # True once all concept graph nodes are resolved.
    # Triggers graceful session close via SUMMARY mode.
    learning_goal_resolved: bool

    # ── Mentor response ────────────────────────────────────────────────────────
    guidance: str
    is_guiding_question: bool

    # ── Reflection (reflect node) ─────────────────────────────────────────────
    understanding_level: str   # "unknown" | "low" | "medium" | "high"
    reflection_notes: str

    # ── Learning Journal (Phase 6) ────────────────────────────────────────────
    # Serialised JSON of a LearningJournalEntry, set by the reflect node when
    # understanding_level is "high" or "medium".  Empty string = no entry this session.
    # The update_profile node reads this to persist to disk and update strengths.
    journal_entry_json: str

    # ── Visualization recommendation (Phase 5B) ───────────────────────────────
    # Set by generate_hint / escalate_hint when a visualization gap is detected.
    # Persisted through state so the service layer can include it in the response.
    # show=False by default — only flips True when detection thresholds are met.
    visualization_show:         bool
    visualization_topic:        str   # catalog key, e.g. "binary_search"
    visualization_title:        str   # human-readable title for the UI card
    visualization_url:          str   # resource URL
    visualization_reason:       str   # one-sentence explanation shown to student
    visualization_trigger_type: str   # "explicit" | "implicit" | "none"
    visualization_confidence:   int   # 0–100

    # ── Debug / observability ─────────────────────────────────────────────────
    router_reasoning: str
