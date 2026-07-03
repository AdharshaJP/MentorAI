# ─────────────────────────────────────────────────────────────────────────────
# Graph nodes — each is one step in the adaptive mentor workflow.
#
# ── Mentoring strategy (pedagogical design) ──────────────────────────────────
# The node sequence enforces a Socratic progression:
#
#   1. CODE_ANALYSIS      — understand the code technically (no judgment yet)
#   2. INTUITION_ANALYSIS — understand how the student thinks about the problem
#   3. ASSESS_DISCOVERY   — did they independently find something important?
#   4. ASK_GUIDING_QUESTION — nudge with a question before EVER giving a hint
#   5. GENERATE_HINT      — only if student remains stuck after a question
#   6. ESCALATE_HINT      — only if still stuck after a hint
#   7. REFLECTION         — synthesise progress after multiple exchanges
#   8. UPDATE_PROFILE     — persist discoveries and misconceptions
#
# The router enforces rule 4: GENERATE_HINT is only chosen after at least one
# ASK_GUIDING_QUESTION attempt. This prevents the mentor from short-circuiting
# the student's exploration by jumping straight to answers.
#
# ── Why this is AGENTIC ───────────────────────────────────────────────────────
# The router decides the path at runtime based on accumulated state (both
# workflow state and learning profile). Two students with identical code
# get different mentoring paths because their learning profiles differ:
# one who independently discovered hash maps last session gets escalated
# hints faster than one encountering the concept for the first time.
#
# ── Node contract ─────────────────────────────────────────────────────────────
#   Input:  full MentorState dict (treat as read-only)
#   Output: dict with ONLY the keys this node updates
#   Lists with operator.add reducers: return only the NEW items to append
# ─────────────────────────────────────────────────────────────────────────────

import asyncio
import json
import os
import re

from dotenv import load_dotenv
from groq import AsyncGroq

from app.graph.learning_profile import (
    LearningProfile,
    add_discovery,
    increment_pattern,
    increment_strength,
    increment_visualization_need,
    increment_weakness,
    profile_to_prompt_context,
    record_misconception,
    save_profile,
)
from app.graph.visualization import (
    VisualizationResult,
    detect_visualization_need,
    log_visualization_trace,
)
from app.graph.journal import (
    LearningJournalEntry,
    derive_confidence_score,
    format_journal_context,
    normalize_pattern,
    retrieve_relevant_entries,
)
from app.graph.pedagogy import (
    all_concepts_resolved,
    can_name_technique,
    clamp_reveal_level,
    concept_graph_summary,
    describe_confusion,
    describe_response_mode,
    describe_stage,
    format_progression_history,
    detect_named_technique,
    is_clarification_request,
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
from app.graph.state import MAX_ITERATIONS, MentorState

load_dotenv()
_api_key = os.getenv("GROQ_API_KEY")
if not _api_key:
    raise RuntimeError("GROQ_API_KEY is not set.")
_client = AsyncGroq(api_key=_api_key)

_MODEL = "llama-3.3-70b-versatile"


# ── Visualization helper ──────────────────────────────────────────────────────

def _run_visualization_detection(state: MentorState) -> dict:
    """
    Run visualization detection and return a state-patch dict.
    Called at the end of generate_hint and escalate_hint — the two nodes
    that are only reached after a guiding question has already been asked,
    so the escalation order (question → hint → escalation → visualization)
    is always respected by the call sites.
    """
    result: VisualizationResult = detect_visualization_need(
        student_reply=state.get("student_reply", ""),
        stuck_turn_count=state.get("stuck_turn_count", 0),
        hint_history=state.get("hint_history", []),
        concept_graph_json=state.get("concept_graph_json", ""),
        current_unresolved_concept=state.get("current_unresolved_concept", ""),
        action_history=state.get("action_history", []),
    )
    log_visualization_trace(
        student_id=state.get("student_id", "default"),
        result=result,
        student_reply=state.get("student_reply", ""),
        concept=state.get("current_unresolved_concept", ""),
    )
    return {
        "visualization_show":         result.show,
        "visualization_topic":        result.topic,
        "visualization_title":        result.title,
        "visualization_url":          result.url,
        "visualization_reason":       result.reason,
        "visualization_trigger_type": result.trigger_type,
        "visualization_confidence":   result.confidence,
    }


# ── Shared helpers ────────────────────────────────────────────────────────────

def _parse_json(raw: str) -> dict:
    text = raw.strip()
    fenced = re.match(r"^```(?:json)?\s*([\s\S]*?)\s*```$", text)
    if fenced:
        text = fenced.group(1).strip()
    return json.loads(text)


def _question_is_duplicate(candidate: str, prior: list[str], threshold: float = 0.55) -> bool:
    """
    Return True if candidate shares too many content words with any prior question.
    Uses unigram Jaccard on non-trivial words (len > 3) to catch rephrased duplicates.
    Threshold 0.55 catches "how fast can you look it up?" vs "how quickly can you find it?".
    """
    stopwords = {"the", "your", "that", "this", "with", "from", "have", "what",
                 "when", "where", "does", "would", "could", "about", "each", "then"}
    def content_words(s: str) -> set:
        return {w for w in re.sub(r"[^a-z ]", "", s.lower()).split()
                if len(w) > 3 and w not in stopwords}
    cw = content_words(candidate)
    for p in prior:
        pw = content_words(p)
        if not pw:
            continue
        jaccard = len(cw & pw) / len(cw | pw)
        if jaccard >= threshold:
            return True
    return False


def _recent_conversation(state: MentorState, n: int = 6) -> str:
    """
    Format the last N turns of conversation history for injection into prompts.

    Capping at N turns prevents context explosion while giving nodes enough
    context to avoid repeating guidance and to reference prior exchanges naturally.
    """
    turns = state.get("conversation_history", [])[-n:]
    if not turns:
        return "(no prior conversation)"
    lines = []
    for t in turns:
        prefix = "Student" if t["role"] == "student" else "Mentor"
        lines.append(f"{prefix} [{t['turn_type']}]: {t['content'][:300]}")
    return "\n".join(lines)


def _profile(state: MentorState) -> LearningProfile:
    """Deserialise learning profile from state string; return blank on failure."""
    try:
        return LearningProfile.model_validate_json(state["learning_profile_json"])
    except Exception:
        return LearningProfile()


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 1 — process_input
# Sync, no LLM. Gate before any Groq call.
# ═══════════════════════════════════════════════════════════════════════════════

def process_input(state: MentorState) -> dict:
    """
    Validate inputs and add the student's submission as the first conversation turn.

    Adding the submission to conversation_history here (not in the service layer)
    keeps the graph self-contained — the graph, not the caller, owns history.
    """
    missing = []
    if not state["problem"].strip():
        missing.append("problem statement")
    if not state["code"].strip():
        missing.append("code")
    if missing:
        return {"error": f"Missing required fields: {', '.join(missing)}"}

    # Build the student's opening turn from the submission fields
    new_turns: list[dict] = []

    if not state.get("student_reply"):
        # Initial code submission
        new_turns.append({
            "role":      "student",
            "content":   (
                f"**Problem:** {state['problem']}\n\n"
                f"**Code:**\n```\n{state['code']}\n```\n\n"
                f"**My approach:** {state['intuition'] or '(not provided)'}"
            ),
            "turn_type": "submission",
        })
    else:
        # Follow-up reply to a mentor guiding question
        new_turns.append({
            "role":      "student",
            "content":   state["student_reply"],
            "turn_type": "reply",
        })

    return {
        "problem":              state["problem"].strip(),
        "code":                 state["code"].strip(),
        "intuition":            state["intuition"].strip(),
        "error":                None,
        "conversation_history": new_turns,   # operator.add appends
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 2 — router_agent
#
# ── Why this is the agentic core ──────────────────────────────────────────────
# The router reads BOTH workflow state AND learning profile context, then
# decides the next action at runtime. The path through the graph is never
# fixed at compile time — it emerges from the interaction of:
#   • What's been done (action_history)
#   • What's been found (analysis outputs, misconception)
#   • What the student knows historically (learning profile)
#   • What the student just said (student_reply)
#   • Whether the student is making progress (understanding_level)
#
# ── Agentic routing strategy ──────────────────────────────────────────────────
# The router enforces the core pedagogical rule:
#   NEVER jump to hints without first trying guiding questions.
#   The student's exploration is more valuable than speed.
#
# ── Hard loop guard ───────────────────────────────────────────────────────────
# The Python-level MAX_ITERATIONS guard is NOT redundant with the router's
# own END_SESSION logic — it is the safety net for when the LLM miscounts
# or gets confused by complex state. Always enforce in code, not just in prompt.
# ═══════════════════════════════════════════════════════════════════════════════

_ROUTER_SYSTEM = """\
You are a routing agent for a Socratic coding mentor with full pedagogical state.
You can see the concept graph, local confusion, reasoning stage, reveal level, and response mode.
Choose the SINGLE best next action based on this complete picture.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CRITICAL: ONE STUDENT-FACING OUTPUT PER CYCLE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Internal nodes (CODE_ANALYSIS, INTUITION_ANALYSIS) run without student output.
Every other node produces output → stop the cycle.
Do NOT chain: question → hint, discovery → hint, hint → reflection.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PRIORITY ORDER (first match wins)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. code_notes empty?
   → CODE_ANALYSIS

2. approach_analysis empty OR (student_reply received AND INTUITION_ANALYSIS not in last 3 actions)?
   → INTUITION_ANALYSIS  ← updates concept graph, response_mode, local confusion

3. learning_goal_resolved is True?
   → ASK_GUIDING_QUESTION  [STOP — will generate SUMMARY, not a question]

4. current_response_mode is CONFIRMATION or REINFORCEMENT?
   → ASK_GUIDING_QUESTION  [STOP — will confirm/reinforce the breakthrough, not ask]

5. active_local_confusion is NOT "none" (or response_mode is CLARIFICATION)?
   → GENERATE_HINT  ← resolve the IMMEDIATE confusion first

6. student reply shows independent insight not present in any prior hint?
   → ASSESS_DISCOVERY  [STOP]

7. stuck_turn_count == 0 AND current_unresolved_concept has no guiding question yet?
   → ASK_GUIDING_QUESTION  [STOP]

8. stuck_turn_count == 1?
   → GENERATE_HINT  [STOP]  ← one reply with no progress → give a hint

9. stuck_turn_count == 2?
   → ESCALATE_HINT  [STOP]  ← two replies with no progress → stronger hint

10. stuck_turn_count >= 3?
    → ESCALATE_HINT  [STOP]  ← three+ replies stuck → paradigm reframe; consider naming technique

11. all concept graph nodes resolved OR reasoning_stage = "mastery" OR 3+ exchanges?
    → REFLECTION  [STOP]

11. understanding_level = "high" or "medium" OR iteration_count >= 9?
    → UPDATE_PROFILE

12. UPDATE_PROFILE in action_history?
    → END_SESSION

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
HARD CONSTRAINTS
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• Never hint on a concept already marked True in the concept graph.
• Never ask a new guiding question after a breakthrough (CONFIRMATION/REINFORCEMENT/SUMMARY mode).
• Never skip UPDATE_PROFILE before END_SESSION.
• If active_local_confusion is set: always resolve it before advancing the concept graph.
• If recent_breakthrough_detected is True: use CONFIRMATION/REINFORCEMENT, not another question.

Return ONLY valid JSON:
{"next_action": "<ACTION>", "reasoning": "<response_mode | resolved nodes | active gap | why this action>"}"""


async def router_agent(state: MentorState) -> dict:
    """
    Runs at the start of every loop cycle. The heart of the agentic system.

    How state influences the decision:
    • action_history tells it what has already happened (prevents repetition)
    • learning_profile_json tells it what the student knows across sessions
    • student_reply tells it whether this is a follow-up turn
    • understanding_level (from reflect) tells it whether to end or escalate
    • misconception + hint_history tell it how stuck the student is

    Python-first routing: deterministic decisions resolved in O(1) without LLM.
    LLM only called for the one genuinely ambiguous decision: ASSESS_DISCOVERY vs
    ASK_GUIDING_QUESTION (requires judgment about whether a reply shows independent insight).
    All other paths are pure state checks — zero latency.
    """
    iteration = state["iteration_count"]

    def _ret(action: str, reason: str) -> dict:
        return {
            "next_action":      action,
            "router_reasoning": f"[Python] {reason}",
            "iteration_count":  iteration + 1,
        }

    # ── Hard stop ─────────────────────────────────────────────────────────────
    if iteration >= MAX_ITERATIONS:
        return _ret("END_SESSION", f"MAX_ITERATIONS ({MAX_ITERATIONS}) reached")

    # ── One-step guard ────────────────────────────────────────────────────────
    if state.get("guidance", "").strip():
        already_updated = "UPDATE_PROFILE" in state.get("action_history", [])
        return _ret("END_SESSION" if already_updated else "UPDATE_PROFILE",
                    "student-facing output already produced this cycle")

    action_history  = state.get("action_history", [])
    recent_actions  = action_history[-3:]
    has_reply       = bool(state.get("student_reply", "").strip())
    code_ready      = bool(state.get("code_notes", "").strip())
    intuition_ready = bool(state.get("approach_analysis", "").strip())

    # ── Step 1: analysis ──────────────────────────────────────────────────────
    needs_intuition = (
        not intuition_ready
        or (has_reply and "INTUITION_ANALYSIS" not in recent_actions
            and "ANALYZE_COMBINED" not in recent_actions)
    )

    if not code_ready and not intuition_ready:
        # First submission — run both in parallel
        return _ret("ANALYZE_COMBINED", "first submission: parallel code + intuition analysis")

    if not code_ready:
        return _ret("CODE_ANALYSIS", "code not yet analyzed")

    if needs_intuition:
        return _ret("INTUITION_ANALYSIS", "intuition analysis needed for this reply")

    # ── Step 2: post-analysis routing (all state is now populated) ────────────
    mode  = state.get("current_response_mode", "QUESTION")
    stuck = state.get("stuck_turn_count", 0)

    # Learning goal fully resolved → summary
    if state.get("learning_goal_resolved", False):
        return _ret("ASK_GUIDING_QUESTION", "learning goal resolved → summary response")

    # Confirmation / reinforcement → don't ask another question
    if mode in {"CONFIRMATION", "REINFORCEMENT"}:
        return _ret("ASK_GUIDING_QUESTION", f"response mode is {mode}")

    # Local confusion — route based on TYPE:
    # Direct-answer types (clarification/syntax/implementation/complexity) → hint resolves it
    # Wrong-approach types (abstraction/invariant) → ask a redirecting question first
    local_conf = state.get("active_local_confusion", "none")
    if local_conf in {"clarification", "syntax", "implementation", "complexity"}:
        return _ret("GENERATE_HINT", f"local confusion ({local_conf}) — answer directly")
    if local_conf in {"abstraction", "invariant"}:
        return _ret("ASK_GUIDING_QUESTION", f"wrong/misaligned approach ({local_conf}) — redirect with question first")

    # Technique named → ALWAYS ask WHY, never give a hint at this point
    if detect_named_technique(state.get("student_reply", "")):
        return _ret("ASK_GUIDING_QUESTION", "student named a technique → ask why it's valid here")

    # Hypothesis offered → ALWAYS engage with it, never skip to next planned concept
    # When a student proposes an idea, the mentor MUST evaluate it before continuing.
    # Without this guard the router falls through to LLM which may pick ASSESS_DISCOVERY
    # and skip engaging with the hypothesis entirely.
    student_reply_text = state.get("student_reply", "")
    if (student_reply_text
            and is_hypothesis(student_reply_text)
            and not detect_named_technique(student_reply_text)):
        return _ret("ASK_GUIDING_QUESTION", "student offered a hypothesis — must engage before advancing")

    # Stuck tracking → escalate automatically
    # A question MUST have been asked before a hint is given — never skip straight to hint.
    questions_asked = sum(
        1 for t in state.get("conversation_history", [])
        if t.get("turn_type") == "guiding_question"
    )
    if stuck >= 2 and questions_asked >= 1:
        return _ret("ESCALATE_HINT", f"stuck {stuck} turns after question → escalate")
    if stuck == 1 and questions_asked >= 1:
        return _ret("GENERATE_HINT", "stuck 1 turn after question → give hint")

    # All concepts resolved → reflect
    concept_graph = parse_concept_graph(state.get("concept_graph_json", ""))
    if all_concepts_resolved(concept_graph) or state.get("reasoning_stage") == "mastery":
        return _ret("REFLECTION", "all concepts resolved or mastery stage")

    # Update / end
    if "UPDATE_PROFILE" in action_history:
        return _ret("END_SESSION", "profile already updated")

    understanding = state.get("understanding_level", "unknown")
    if understanding in {"high", "medium"} or iteration >= 9:
        return _ret("UPDATE_PROFILE", f"understanding={understanding}, wrapping up")

    # ── Step 3: LLM for the one ambiguous decision ────────────────────────────
    # Remaining question: ASSESS_DISCOVERY vs ASK_GUIDING_QUESTION
    # Python can't reliably judge whether a reply is a genuine independent discovery
    # without reading it carefully — this is the only case that needs LLM judgment.
    profile_ctx     = profile_to_prompt_context(_profile(state))
    hints_count     = len(state.get("hint_history", []))
    prior_questions = [
        t["content"][:120]
        for t in state.get("conversation_history", [])
        if t.get("turn_type") == "guiding_question"
    ]
    latest_reply    = state.get("student_reply", "").strip()

    state_summary = (
        f"━━ REMAINING DECISION ━━\n"
        f"Choose between: ASSESS_DISCOVERY or ASK_GUIDING_QUESTION\n\n"
        f"  student_reply:              {repr(latest_reply[:200]) if latest_reply else '[NONE]'}\n"
        f"  current_unresolved_concept: {state.get('current_unresolved_concept') or '(none)'}\n"
        f"  current_response_mode:      {mode}\n"
        f"  hints_given:                {hints_count}\n"
        f"  questions_asked:            {len(prior_questions)}\n"
        f"  discoveries_this_session:   {state.get('discovery_this_session', [])}\n\n"
        f"  CONCEPT GRAPH:\n{concept_graph_summary(concept_graph)}\n\n"
        f"  prior_questions:\n"
        + ("\n".join(f"    [{i+1}] {q}" for i, q in enumerate(prior_questions)) or "    (none)")
        + f"\n\n━━ LEARNING PROFILE ━━\n{profile_ctx}"
    )

    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _ROUTER_SYSTEM},
            {"role": "user",   "content": state_summary},
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
    )

    data   = _parse_json(response.choices[0].message.content)
    action = data.get("next_action", "ASK_GUIDING_QUESTION")

    valid = {
        "ASSESS_DISCOVERY", "ASK_GUIDING_QUESTION",
        # Safety net: allow any valid action in case the LLM disagrees with Python
        "CODE_ANALYSIS", "INTUITION_ANALYSIS", "GENERATE_HINT",
        "ESCALATE_HINT", "REFLECTION", "UPDATE_PROFILE", "END_SESSION",
        "ANALYZE_COMBINED",
    }
    if action not in valid:
        action = "ASK_GUIDING_QUESTION"

    return {
        "next_action":      action,
        "router_reasoning": f"[LLM] {data.get('reasoning', '')}",
        "iteration_count":  iteration + 1,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 3 — analyze_code
# Technical-only analysis. No pedagogical judgment here.
# ═══════════════════════════════════════════════════════════════════════════════

_CODE_SYSTEM = """\
You are a code analysis engine. Analyze the technical aspects AND assess whether this is the optimal approach.

For is_optimal: true only if no fundamentally better algorithm exists for this problem class.
  A solution is NOT optimal if a different algorithmic strategy yields a strictly better
  worst-case complexity (e.g. O(n²) → O(n), O(K log n) → O(n log(range/ε))).
  Constant-factor improvements do NOT make a solution non-optimal.

For optimal_approach_hint: if not optimal, describe the KEY INSIGHT that enables the better
  approach — in behavioral terms, without naming the technique.
  GOOD: "for any candidate answer d, you can count the stations needed in O(n) without placing them;
         this count has a monotonic property — if d works, any larger d also works"
  GOOD: "storing each seen value allows checking its complement instantly, eliminating the inner scan"
  BAD:  "use binary search on the answer" (names the technique)
  BAD:  "use a hashmap" (names the data structure)
  Leave empty string "" if is_optimal is true.

Return ONLY a valid JSON object:
{
  "complexity": "Time: O(?) — <reason> | Space: O(?) — <reason> | Optimal: O(?) — <reason>",
  "code_notes": "<2-3 sentence internal assessment: logical correctness, edge cases, core approach>",
  "is_optimal": <true|false>,
  "optimal_approach_hint": "<behavioral description of the insight toward optimal, or empty string>"
}"""


async def analyze_code(state: MentorState) -> dict:
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _CODE_SYSTEM},
            {"role": "user",   "content": f"Problem:\n{state['problem']}\n\nCode:\n```\n{state['code']}\n```"},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    data = _parse_json(response.choices[0].message.content)
    return {
        "complexity":            data["complexity"],
        "code_notes":            data["code_notes"],
        "solution_is_optimal":   bool(data.get("is_optimal", True)),
        "optimal_approach_hint": data.get("optimal_approach_hint", ""),
        "action_history":        ["CODE_ANALYSIS"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 3b — analyze_combined
# Runs analyze_code and analyze_intuition in PARALLEL on the first submission.
# The Python router routes here when both code_notes and approach_analysis are
# empty — saves one full router cycle and one sequential LLM wait.
# ═══════════════════════════════════════════════════════════════════════════════

async def analyze_combined(state: MentorState) -> dict:
    """
    Sequential code → intuition analysis in a single graph node.
    Saves two router cycles vs the old approach without losing analysis quality.

    analyze_intuition MUST run after analyze_code because it needs:
      • code_notes (for understanding what the code does)
      • solution_is_optimal + optimal_approach_hint (for building the right concept graph
        when the student asks "is this optimal?")
    Running them in parallel would give analyze_intuition empty/default values for these.
    """
    code_result = await analyze_code(state)

    # Build an updated state dict with code analysis results so analyze_intuition
    # has full context — especially solution_is_optimal and optimal_approach_hint.
    state_with_code = {**state, **code_result}

    intuition_result = await analyze_intuition(state_with_code)

    merged = {**code_result, **intuition_result}
    merged["action_history"] = (
        code_result["action_history"] + intuition_result["action_history"]
    )
    return merged


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 4 — analyze_intuition
# Reads the student's THINKING against what the code actually does.
# The learning profile context lets it calibrate its assessment.
# ═══════════════════════════════════════════════════════════════════════════════

_INTUITION_SYSTEM = """\
You are the pedagogical analysis engine for a Socratic coding mentor.
Your output drives ALL future routing and mentoring decisions — be precise.

You have TWO modes:
  INITIAL (concept_graph is empty): Build the concept graph from scratch for this problem.
  UPDATE  (concept_graph already set): Update it based on what the student just said.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
TECHNIQUE NAMED (when [TECHNIQUE NAMED] signal is present)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
When the student names a technique, FIRST assess: is it actually applicable to this problem?

CASE A — technique IS applicable (genuinely useful for this problem):
  • This is a partial breakthrough. Mark "knows_technique_name" node True.
  • Set current_unresolved_concept to WHY the technique is valid here:
      → What invariant or monotonic property enables it?
      → What structural condition makes it applicable?
  • Do NOT set it to implementation details.
  • reasoning_stage = "invariant" or "elimination"
  • response_mode = QUESTION

CASE B — technique is NOT applicable, or a random/tangential guess:
  • Do NOT treat it as a breakthrough.
  • Set active_local_confusion = "conceptual"
  • Set response_mode = CLARIFICATION
  • current_learning_goal = redirect back to the actual concept being explored
  • The mentor should briefly address WHY it doesn't fit and redirect

EXAMPLE:
  Problem: 3Sum (find triplets summing to zero, sorted array)
  Student: "yeah what about binary search?"
  → Binary search finds ONE target value, not three numbers summing to a constraint.
  → CASE B: clarification needed, redirect back to two-pointer / elimination reasoning

  Problem: Find minimum max distance (gas stations, K additions)
  Student: "maybe binary search on the answer?"
  → Binary search on the answer space is directly applicable.
  → CASE A: partial breakthrough, ask WHY it's valid (monotonic property)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STUDENT STATE ASSESSMENT (do this FIRST, before building or updating the graph)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

STEP 1 — READ WHAT THE STUDENT ACTUALLY SAID RIGHT NOW.
Before touching the concept graph, identify:
  (a) Did the student propose a hypothesis or idea? ("maybe X", "what about Y", "could we Z")
  (b) Did the student ask a clarification question? ("how?", "where?", "what does X mean?")
  (c) Did the student demonstrate understanding of something?
  (d) Did the student express confusion or give a wrong answer?

If (a) — hypothesis proposed:
  → Set current_unresolved_concept = "evaluate_student_hypothesis: <their idea in 5 words>"
  → Set response_mode = QUESTION (the mentor must address the hypothesis, not skip it)
  → Do NOT advance the concept graph until the hypothesis is engaged with.

If (b) — clarification question:
  → Set active_local_confusion = "clarification"
  → Set response_mode = CLARIFICATION

If (c) — demonstrated understanding:
  → Mark that concept True in the graph (regardless of order — evidence-based, not order-based)
  → Advance current_unresolved_concept to the next unresolved node
  → Set response_mode = CONFIRMATION or QUESTION depending on how complete the understanding is

If (d) — confusion or wrong answer:
  → Keep current_unresolved_concept unchanged
  → Set appropriate confusion type

STEP 2 — ACTIVE BOTTLENECK TRACKING.
If prior conversation is provided:
  1. Read it to identify ALL concepts already demonstrated across the conversation.
     Demonstrated = student correctly named, explained, or affirmed it in any prior turn.
     Demonstrated = student correctly answered the mentor's question about it.
  2. Mark ALL demonstrated concepts as TRUE — regardless of order in the graph.
  3. current_unresolved_concept MUST be a concept NOT yet demonstrated.
  4. NEVER set current_unresolved_concept to something already covered — even if the
     graph was just rebuilt. Check the conversation first.

STEP 3 — PATH FIXATION GUARD.
If the student's reply addresses a concept LATER in the planned order than the current target:
  → Mark all intermediate unresolved concepts as True (the student has effectively skipped them)
  → Advance current_unresolved_concept to match where the student actually is
  → Follow the student's reasoning path, not the pre-planned order

This is the MOST IMPORTANT section in this prompt.
A mentor who ignores what the student said and continues its script is not a mentor.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
INITIAL BUILD — CONCEPT NODE ORDERING (CRITICAL)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
On the FIRST build (INITIAL mode, no student reply yet), node order MUST be:
  1. Current approach nodes FIRST — what does the student need to notice about
     their OWN code? (complexity, scalability, what happens at scale)
  2. Transition node — can the student see there might be a fundamentally better way?
  3. Optimal approach nodes — only after the student has engaged with the above.

WRONG/UNRELATED APPROACH in student's intuition:
If the student's stated intuition describes an approach that is fundamentally wrong
or unrelated to what the problem actually requires (e.g. "use bubble sort" for a
pair-finding problem, "use recursion" for a linear scan problem):
  • Place a misconception node FIRST in the concept graph:
    e.g. "bubble_sort_doesnt_address_pair_finding" or "why_stated_approach_is_misaligned"
  • Set current_unresolved_concept to that node
  • Set active_local_confusion = "abstraction"
  • The mentor's FIRST question will then redirect from the wrong approach
    before any other guidance proceeds.
  This ensures the student isn't silently guided away from a wrong belief they still hold.

This ensures the FIRST mentor question is always about the student's own code,
not about an optimal solution they haven't discovered yet.

EVEN IF solution_is_optimal=False: do NOT jump to optimal approach nodes immediately.
The student must first understand WHY their own approach is limited before being
guided toward what's better. The journey matters.

REVEAL LEVEL on INITIAL build: reveal_level_adjustment = 0 ALWAYS.
No concepts have been explored yet. The student has demonstrated nothing beyond
writing the code. Never advance reveal level on the first analysis.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
OPTIMALITY CONTEXT (read carefully before building the concept graph)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
The input includes "Solution optimality" and optionally an "OPTIMALITY CONCERN SIGNAL".

Case A — solution is OPTIMAL:
  Build concept graph around what the student currently understands and their gaps.
  Guide them toward correctness and implementation quality.

Case B — solution is SUBOPTIMAL, NO concern signal:
  First help with correctness/implementation gaps in the current approach.
  Then include ONE concept node at the end: "current_approach_has_better_alternative"
  so the mentor can naturally prompt them toward the better approach after fixing the current one.

Case C — solution is SUBOPTIMAL AND [OPTIMALITY CONCERN SIGNAL] is present:
  The student already knows their approach may not be optimal and is explicitly asking.
  • Do NOT build nodes about how the current approach works — they understand it (they wrote it).
  • Build ALL concept nodes around the path to the better approach using the
    "Direction toward optimal" hint provided in the input.
  • Set current_learning_goal to: understanding why the current approach is limited
    and how a fundamentally different strategy avoids that limitation.
  • confusion_type = "complexity"

EXAMPLE (Case C) — greedy gas stations, student asks "is this solution optimal?":
  WRONG nodes: "adding_stations_to_largest_gap", "heap_update_correctness"
  RIGHT nodes: "greedy_cost_grows_with_k", "feasibility_check_is_linear",
               "answer_space_is_monotonic", "search_over_answer_avoids_k_iterations"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
CONCEPT GRAPH RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Build 3-6 specific conceptual nodes for THIS problem in pedagogical order.
Each node is a concrete insight the student must reach — not a topic label.

Good node names (specific, behavioral):
  "complement_relationship"     — student sees target - num = complement
  "inner_loop_cost"             — connecting nested scan to O(n²)
  "lookup_can_be_constant"      — stored values allow O(1) check
  "single_pass_sufficiency"     — one forward scan is enough
  "greedy_cost_grows_with_k"    — O(K log n) blows up when K is large
  "feasibility_check_is_linear" — given a max distance d, stations needed is computable in O(n)
  "answer_space_is_monotonic"   — if d works, any d' > d also works

Bad node names (too generic):
  "hashmap", "two pointers", "optimization", "algorithm", "binary search"

Mark each node True only if the student's code/intuition/reply demonstrates it.
Nodes must be in the order a student would naturally discover them.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LOCAL CONFUSION (check the LATEST REPLY carefully)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
active_local_confusion — what the student is blocked on RIGHT NOW:
  "implementation" — right idea, wrong detail (scope, order, off-by-one, etc.)
  "complexity"     — misunderstanding about time/space costs
  "abstraction"    — can't connect their code to the abstract concept
  "invariant"      — doesn't see what property holds/breaks
  "clarification"  — asking a specific "does X work like this?" question
  "syntax"         — language/API question
  "none"           — no immediate blockage; proceed with learning goal

confusion_type — overall approach classification:
  "conceptual"     — fundamentally wrong or incomplete high-level approach
  "implementation" — right approach, wrong detail
  "clarification"  — asking a specific question
  "complexity"     — complexity misconception
  "syntax"         — language question

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REASONING STAGE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  "exploration" — trying things, no clear direction yet
  "invariant"   — working toward what stays true at each step
  "elimination" — working toward what can be skipped/reduced
  "mechanism"   — understands concept, needs to see HOW
  "mastery"     — demonstrates full understanding

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REVEAL LEVEL ADJUSTMENT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Current level is given to you. Adjust ONLY when:
  +1: Student demonstrates clear understanding of current unresolved concept
  -1: Never (understanding doesn't go backwards)
   0: No clear progress

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESPONSE MODE — choose ONE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
QUESTION      — student still exploring; a Socratic question will advance them
CONFIRMATION  — student just demonstrated understanding. This includes:
                • Insight signals: "oh", "i see", "so only", "that means", "got it", "exactly"
                • CORRECT FACTUAL ANSWERS to the mentor's last question:
                  e.g. mentor asked "how many iterations?" → student said "cubic" or "n³"
                  e.g. mentor asked "what's the complexity?" → student said "O(n²)"
                  e.g. mentor asked about lookup speed → student said "constant lookup" or "O(1)"
                  e.g. mentor asked about a property → student named or affirmed it correctly
                • SHORT AFFIRMATIVE ANSWERS that name the key concept:
                  "constant lookup", "O(1)", "constant time", "complement", "two pointers",
                  "would be constant", "that's O(1)", "sorted so constant" — these ARE breakthroughs.
                  A short answer that correctly names or affirms the property being discussed
                  IS a breakthrough even if it contains no emotional signals or question marks.
                  DO NOT ask the same question again after a student correctly affirms the concept.
CLARIFICATION — student asked a direct question ("means?", "how?", "why?",
                "how do I X?", "where do I store?", "what should I use?", "like an array or stack?")
                Also set active_local_confusion to "clarification"
REINFORCEMENT — student is partially correct; acknowledge then nudge forward (no question)
SUMMARY       — ALL concept_graph nodes are now True; wrap up the session

recent_breakthrough_detected: true if the reply contains a clear conceptual leap OR
  a correct factual answer to the mentor's most recent question
learning_goal_resolved: true if ALL concept_graph nodes are True after your update

Return ONLY a valid JSON object:
{
  "approach_analysis": "<what student correctly understands — specific, 1-2 sentences>",
  "misconception": "<single most important gap RIGHT NOW, or null>",
  "hint_level": <1|2|3>,
  "confusion_type": "<conceptual|implementation|clarification|complexity|syntax>",
  "active_local_confusion": "<implementation|complexity|abstraction|invariant|clarification|syntax|none>",
  "current_learning_goal": "<the active conceptual thread — one sentence>",
  "current_unresolved_concept": "<first False node name from concept graph>",
  "reasoning_stage": "<exploration|invariant|elimination|mechanism|mastery>",
  "concept_graph": {"<concept_name>": <true|false>, ...},
  "reveal_level_adjustment": <-1|0|1>,
  "progression_note": "<one-line milestone if understanding advanced, else empty string>",
  "response_mode": "<QUESTION|CONFIRMATION|CLARIFICATION|REINFORCEMENT|SUMMARY>",
  "recent_breakthrough_detected": <true|false>,
  "learning_goal_resolved": <true|false>
}"""


async def analyze_intuition(state: MentorState) -> dict:
    """
    Dual-mode analysis node:
    • INITIAL call (concept_graph_json empty): builds the graph from scratch
    • UPDATE call (after student reply): updates existing graph, detects local confusion

    Returns all pedagogical state fields so the router has full context for
    every subsequent routing decision.
    """
    profile_ctx    = profile_to_prompt_context(_profile(state))
    existing_graph = state.get("concept_graph_json", "")
    current_reveal = state.get("mentor_reveal_level", 0)
    latest_reply   = state.get("student_reply", "") or ""

    # Python-level pre-signal: explicit clarification-seeking language detected?
    # Injected into the prompt so the LLM classifies short "means?" messages correctly.
    clarification_presignal = is_clarification_request(latest_reply)

    # Use prior conversation to determine which concepts were already demonstrated.
    # This is the key input for ACTIVE BOTTLENECK TRACKING — without it the LLM
    # rebuilds concepts as False even when the student already resolved them.
    prior_conv = _recent_conversation(state, n=10)
    has_prior_conversation = bool(state.get("conversation_history"))

    if not existing_graph and has_prior_conversation:
        # Graph was reset (new request) but conversation exists — must use history
        # to correctly mark already-demonstrated concepts as True.
        mode_context = (
            "MODE: REBUILD WITH HISTORY — the concept graph was reset but prior conversation exists.\n"
            "Build the concept graph AND use the prior conversation to mark concepts already\n"
            "demonstrated as True. NEVER set current_unresolved_concept to something already\n"
            "covered in the conversation history.\n"
        )
    elif not existing_graph:
        mode_context = "MODE: INITIAL — build the concept graph from scratch. No prior conversation.\n"
    else:
        mode_context = (
            f"MODE: UPDATE — the concept graph already exists (shown below). "
            f"Update it based on the student's latest reply. Do NOT rebuild from scratch.\n"
            f"EXISTING CONCEPT GRAPH:\n{existing_graph}\n"
        )

    is_optimal      = state.get("solution_is_optimal", True)
    optimal_hint    = state.get("optimal_approach_hint", "")
    optimality_ctx  = (
        "Solution optimality: OPTIMAL — no fundamentally better approach exists.\n"
        if is_optimal else
        f"Solution optimality: SUBOPTIMAL — a fundamentally better approach exists.\n"
        f"Direction toward optimal (behavioral, no technique names): {optimal_hint}\n"
    )

    # Detect whether the student's intuition is an optimality/scalability concern
    intuition_text  = state.get("intuition", "") or ""
    optimality_keywords = {
        "optimal", "scalable", "scalability", "tle", "time limit", "better approach",
        "improve", "efficient", "efficiency", "complexity", "faster", "too slow",
        "best approach", "best solution", "can we do better", "is there a better",
    }
    intuition_is_concern = any(kw in intuition_text.lower() for kw in optimality_keywords)
    concern_signal = (
        "[OPTIMALITY CONCERN SIGNAL: student's intuition expresses concern about their approach's "
        "optimality or scalability — build concept graph toward the better approach, NOT toward "
        "explaining how the current approach works]\n"
        if (intuition_is_concern and not is_optimal) else ""
    )

    user_msg = (
        f"{mode_context}\n"
        f"Problem:\n{state['problem']}\n\n"
        f"Code:\n```\n{state['code']}\n```\n\n"
        f"Code analysis (internal):\n{state['code_notes']}\n"
        f"{optimality_ctx}"
        + concern_signal
        + f"\nStudent's stated intuition: {intuition_text or '(not provided)'}\n"
        f"Student's latest reply: {latest_reply or '(none — initial submission)'}\n"
        + (f"[CLARIFICATION PRE-SIGNAL: student reply matches clarification-seeking pattern — "
           f"strongly consider CLARIFICATION mode and active_local_confusion='clarification']\n"
           if clarification_presignal else "")
        + (f"[TECHNIQUE NAMED: student independently named '{detect_named_technique(latest_reply)}'. "
           f"This is a PARTIAL breakthrough — they have the label, not the structural understanding. "
           f"Set current_unresolved_concept to WHY this technique is valid here "
           f"(invariant, monotonic property, structural enabling condition). "
           f"Do NOT set it to implementation details.]\n"
           if detect_named_technique(latest_reply) else "")
        + (f"[HYPOTHESIS SIGNAL: student proposed an idea — '{latest_reply[:80]}'. "
           f"Set current_unresolved_concept = 'evaluate_student_hypothesis: {latest_reply[:50]}'. "
           f"Set response_mode = QUESTION. Do NOT skip to the next planned concept.]\n"
           if (latest_reply and is_hypothesis(latest_reply) and not detect_named_technique(latest_reply)) else "")
        + f"\nCurrent learning goal: {state.get('current_learning_goal') or '(not yet set)'}\n"
        f"Current unresolved concept: {state.get('current_unresolved_concept') or '(not yet set)'}\n"
        f"Current reveal level: {current_reveal} — {reveal_description(current_reveal)}\n\n"
        + (f"Prior conversation (ACTIVE BOTTLENECK TRACKING — mark demonstrated concepts True):\n{prior_conv}\n\n"
           if has_prior_conversation else "")
        + f"Student learning profile:\n{profile_ctx}"
    )
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _INTUITION_SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.3,
    )
    data = _parse_json(response.choices[0].message.content)

    # Validate and clamp all enum fields
    valid_confusion = {"conceptual", "implementation", "clarification", "complexity", "syntax"}
    confusion_type = data.get("confusion_type", "conceptual")
    if confusion_type not in valid_confusion:
        confusion_type = "conceptual"

    local_confusion = data.get("active_local_confusion", "none")
    if local_confusion not in VALID_CONFUSION_TYPES:
        local_confusion = "none"

    stage = data.get("reasoning_stage", "exploration")
    if stage not in VALID_STAGES:
        stage = "exploration"

    # Response mode — override with CLARIFICATION if pre-signal fired and LLM chose QUESTION
    response_mode = data.get("response_mode", "QUESTION")
    if response_mode not in VALID_RESPONSE_MODES:
        response_mode = "QUESTION"
    if clarification_presignal and response_mode == "QUESTION":
        response_mode = "CLARIFICATION"
        local_confusion = "clarification"

    recent_breakthrough = bool(data.get("recent_breakthrough_detected", False))
    learning_resolved   = bool(data.get("learning_goal_resolved", False))

    # Merge concept graph (new concepts can be added; True never reverts to False)
    new_graph_raw = data.get("concept_graph", {})
    existing_parsed = parse_concept_graph(existing_graph)
    merged_graph = merge_concept_graph(existing_parsed, new_graph_raw)
    merged_graph_json = serialize_concept_graph(merged_graph)

    # Override learning_goal_resolved if the merged graph tells us definitively
    if all_concepts_resolved(merged_graph):
        learning_resolved = True
        response_mode = "SUMMARY"

    # Apply reveal level adjustment (bounded 0–5)
    # On initial build (no student reply yet) reveal level must stay at 0 —
    # the student has demonstrated nothing yet beyond writing the code.
    is_initial_build = not latest_reply
    adjustment = 0 if is_initial_build else int(data.get("reveal_level_adjustment", 0))
    new_reveal = clamp_reveal_level(current_reveal + adjustment)

    # Derive next unresolved concept from the merged graph
    unresolved = next_unresolved(merged_graph)
    new_unresolved = unresolved or data.get("current_unresolved_concept", "")

    # Record a progression milestone if understanding advanced
    progression = []
    note = data.get("progression_note", "").strip()
    if note:
        progression.append(note)

    # ── Stuck turn counter (Python, not LLM) ─────────────────────────────────
    # Progress = concept resolved OR milestone note OR concept changed OR breakthrough
    # OR student named a technique (tentative "so binary search?" still counts as progress).
    prev_unresolved  = state.get("current_unresolved_concept", "")
    concept_changed  = bool(new_unresolved) and new_unresolved != prev_unresolved
    named_technique  = bool(detect_named_technique(latest_reply))
    progress_made    = bool(note) or concept_changed or recent_breakthrough or named_technique

    if progress_made:
        new_stuck_count = 0
    else:
        new_stuck_count = state.get("stuck_turn_count", 0) + 1

    return {
        "approach_analysis":              data["approach_analysis"],
        "misconception":                  data.get("misconception"),
        "hint_level":                     max(1, min(3, int(data.get("hint_level", 1)))),
        "confusion_type":                 confusion_type,
        "active_local_confusion":         local_confusion,
        "current_learning_goal":          data.get("current_learning_goal", ""),
        "current_unresolved_concept":     new_unresolved,
        "reasoning_stage":                stage,
        "concept_graph_json":             merged_graph_json,
        "mentor_reveal_level":            new_reveal,
        "conceptual_progression_history": progression,  # operator.add appends
        "current_response_mode":          response_mode,
        "recent_breakthrough_detected":   recent_breakthrough,
        "learning_goal_resolved":         learning_resolved,
        "stuck_turn_count":               new_stuck_count,
        "action_history":                 ["INTUITION_ANALYSIS"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 5 — assess_discovery
#
# ── Why discovery tracking matters ───────────────────────────────────────────
# Independent discovery produces deeper understanding than being told.
# When a student works out a key insight themselves — even partially — that
# concept becomes THEIRS. The mentor should:
#   • Explicitly acknowledge it ("You actually just identified the key insight")
#   • Record it in the learning profile for future reference
#   • Use it to calibrate routing (this student doesn't need as much buildup
#     toward this concept in future sessions)
#
# The node only marks something as a discovery if the student arrived at it
# WITHOUT being told — checking hint_history guards against re-crediting
# something the mentor already revealed.
# ═══════════════════════════════════════════════════════════════════════════════

_DISCOVERY_SYSTEM = """\
You are analyzing whether a student independently discovered a meaningful concept.

A "discovery" requires that:
1. The student's code, intuition, or reply shows the concept — even partially or implicitly.
2. The concept was NOT already given to the student in a previous hint.

Check the hint history carefully — do NOT mark something as a discovery if
the student was told it in a prior hint.

Examples of meaningful independent discoveries:
  - Recognizing that complement lookup avoids the inner loop (Two Sum)
  - Using two pointers on a sorted array without being told
  - Identifying that a problem has overlapping subproblems (DP insight)
  - Realizing indices/positions must be preserved before sorting

Return ONLY a valid JSON object:
{
  "discovery_detected": true | false,
  "concept": "<normalized concept name, e.g. 'complement lookup'>",
  "evidence": "<what in their code/intuition/reply shows the independent insight>"
}
If no genuine discovery: {"discovery_detected": false, "concept": "", "evidence": ""}"""


async def assess_discovery(state: MentorState) -> dict:
    """
    Checks whether the student independently surfaced a key concept.

    When a discovery is confirmed:
    • Adds concept to discovery_this_session (persisted by update_profile later)
    • Adds a warm acknowledgment turn to conversation_history
    • Sets guidance + is_guiding_question so the frontend shows the acknowledgment

    The acknowledgment is brief — the goal is to reinforce without over-praising
    or interrupting the student's momentum.
    """
    prior_hints = "\n".join(state.get("hint_history", [])) or "(none)"
    user_msg = (
        f"Problem:\n{state['problem']}\n\n"
        f"Student's code:\n```\n{state['code']}\n```\n\n"
        f"Student's intuition: {state.get('intuition') or '(not provided)'}\n"
        f"Student's latest reply: {state.get('student_reply') or '(none)'}\n\n"
        f"Hints already given (do NOT credit student for these):\n{prior_hints}"
    )
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _DISCOVERY_SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    data = _parse_json(response.choices[0].message.content)

    if not data.get("discovery_detected"):
        return {"action_history": ["ASSESS_DISCOVERY"]}

    concept  = data.get("concept", "")
    evidence = data.get("evidence", "")

    # One sentence — reinforce the discovery without turning it into a speech
    ack_text = f"You just independently arrived at **{concept}** — that's the key insight here, and you found it yourself."
    ack_turn = {
        "role":      "mentor",
        "content":   ack_text,
        "turn_type": "discovery_acknowledgment",
    }

    # Mark the discovered concept as resolved in the concept graph.
    # We match by looking for a graph key whose words substantially overlap
    # with the concept name — handles minor naming differences.
    existing_graph = parse_concept_graph(state.get("concept_graph_json", ""))
    concept_lower  = concept.lower().replace(" ", "_")
    updated_graph  = dict(existing_graph)
    for key in updated_graph:
        if key.lower().replace("-", "_") == concept_lower or concept_lower in key.lower():
            updated_graph[key] = True
            break

    # Advance reveal level by 1 when student independently discovers a concept
    new_reveal = clamp_reveal_level(state.get("mentor_reveal_level", 0) + 1)

    return {
        "guidance":               ack_text,
        "is_guiding_question":    False,
        "discovery_this_session": [concept],
        "conversation_history":   [ack_turn],
        "concept_graph_json":     serialize_concept_graph(updated_graph),
        "mentor_reveal_level":    new_reveal,
        "conceptual_progression_history": [f"independently discovered: {concept}"],
        "action_history":         ["ASSESS_DISCOVERY"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 6 — guide_with_question
#
# ── The pedagogical core of this system ───────────────────────────────────────
# This is where "coding mentor" becomes genuinely different from "answer machine."
# Instead of telling the student what to do, we ask a question that:
#   • References their ACTUAL code (not a generic hint)
#   • Creates cognitive dissonance that leads toward the insight
#   • Leaves the discovery in the student's hands
#
# BAD: "Have you considered using a hashmap?"
# GOOD: "Every time you find a number, you calculate exactly what its complement
#        needs to be. If you already had an instant way to check whether you'd
#        seen that complement before, would you still need to scan the whole array?"
#
# The learning profile context enables the question to be adaptive:
# • If a misconception recurs across sessions, the question can gently surface it
# • Pattern names are never used — only behavioral descriptions and invariants
# ═══════════════════════════════════════════════════════════════════════════════

_CONFIRM_SYSTEM = """\
You are a Socratic coding mentor. The student just demonstrated understanding.
DO NOT ask a question. Respond based on the mode given.

Mode guide:
  CONFIRMATION  — Student had a breakthrough. Affirm their specific insight in 1-2 sentences.
                  Reference their exact wording or code detail if possible.
  REINFORCEMENT — Student partially correct. Acknowledge what they got right (1 sentence),
                  then give ONE small forward nudge. No question.
  SUMMARY       — All learning goals are complete. Affirm what they now understand (1 sentence).
                  Optionally mention one edge case to keep in mind. End with a period.

Rules:
• NO questions whatsoever. Always end with a period.
• 1-2 sentences maximum.
• Specific to their actual insight — no generic "great job!" praise.
• Do NOT name algorithmic patterns (two pointers, hashmap, etc.) unless the student already named them.
• Do NOT introduce a new concept or pivot to the next thing — just confirm and stop.

GOOD (CONFIRMATION): "Exactly — your earlier condition found the floor value, but this problem only wants exact integer roots."
GOOD (REINFORCEMENT): "Right, the search space is shrinking each step — the remaining question is what condition tells you the exact root was found."
GOOD (SUMMARY): "Yes — your binary search now correctly returns the root only when the power matches exactly. You might also think about m = 0 as an edge case."

BAD: "What is the difference between <= and ==?"  (question — not allowed here)
BAD: "Great job! Now let's think about the next step..."  (pivoting — not allowed here)

Before writing, verify: "Am I about to acknowledge something they actually demonstrated?"
If the confirmation would describe an insight they haven't shown → reframe to REINFORCEMENT.

Return ONLY a valid JSON object: {"response": "<your 1-2 sentence confirmation, no question>"}"""


async def _build_confirmation_response(state: MentorState, mode: str) -> dict:
    """
    Generate a non-question mentor response for CONFIRMATION, REINFORCEMENT, or SUMMARY modes.
    Called by guide_with_question when current_response_mode is not QUESTION.
    """
    latest_reply  = state.get("student_reply", "").strip()
    concept_graph = parse_concept_graph(state.get("concept_graph_json", ""))
    progression   = format_progression_history(state.get("conceptual_progression_history", []))

    user_msg = (
        f"Mode: {mode} — {describe_response_mode(mode)}\n\n"
        f"Problem: {state['problem']}\n\n"
        f"Student's code:\n```\n{state['code']}\n```\n\n"
        f"Student's latest reply: {latest_reply or '(none)'}\n\n"
        f"What student understands: {state.get('approach_analysis', '(not analyzed)')}\n"
        f"Active learning goal: {state.get('current_learning_goal') or '(not set)'}\n"
        f"Concept graph:\n{concept_graph_summary(concept_graph)}\n\n"
        f"Conceptual milestones:\n{progression}"
    )
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _CONFIRM_SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.35,
    )
    text = _parse_json(response.choices[0].message.content).get("response", "")

    turn_type = {
        "CONFIRMATION":  "confirmation",
        "REINFORCEMENT": "reinforcement",
        "SUMMARY":       "reflection",
    }.get(mode, "confirmation")

    mentor_turn = {"role": "mentor", "content": text, "turn_type": turn_type}
    return {
        "guidance":             text,
        "is_guiding_question":  False,
        "conversation_history": [mentor_turn],
        "action_history":       ["ASK_GUIDING_QUESTION"],
    }


_GUIDE_SYSTEM = """\
You are a Socratic coding mentor. Ask ONE short question targeting the student's NEXT conceptual gap.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REASON BEFORE RESPONDING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Before writing the question, work through this in the "reasoning" field:
  1. What has the student ALREADY demonstrated understanding of?
     (implementation details they used correctly, concepts they explained, reasoning they showed)
     → Do NOT ask about any of these.
  2. What is their ACTUAL unresolved bottleneck?
     Focus on: scalability barriers, invariant gaps, search-space reasoning, feasibility transitions.
  3. What is the NEXT SMALLEST conceptual leap from where they are right now?
  4. Verify: "Am I about to ask about something they already understand?"
     → If yes, discard that question and target the next harder gap.

Distinguish carefully between:
  • implementation understanding  (they know HOW to code it)
  • optimization understanding    (they see WHY it's slow)
  • invariant understanding       (they see WHAT stays true)
  • search-space reasoning        (they see WHAT can be eliminated)
  • feasibility reasoning         (they can CHECK a candidate without constructing it)

CRITICAL — if the TARGET CONCEPT is a misconception or wrong-approach node
  (e.g. "why_stated_approach_is_misaligned", "bubble_sort_doesnt_address_X"):
  → The student holds a wrong belief. Address it HEAD-ON with a short redirecting question.
  → Do NOT silently pivot to the correct approach without acknowledging the wrong one.
  → Ask a question that makes the student SEE why their approach doesn't fit.
  GOOD: "Bubble sort reorders elements — but this problem asks you to find pairs summing to a target. How does reordering help with that?"
  GOOD: "Recursion breaks a problem into smaller versions of itself — does this problem have that recursive structure?"
  BAD:  Ignoring the wrong approach and asking about something unrelated.

CRITICAL — if the student's concern is about SCALABILITY, COMPLEXITY, or OPTIMALITY
  (e.g. "is this scalable?", "is this optimal?", "is this solution optimal?", "will this TLE?"):
  → Their bottleneck is NOT about how the current code works — they already understand it (they wrote it).
  → Do NOT ask about mechanics of their existing implementation.
  → Ask about: what happens to runtime when the variable (K, N, etc.) is very large,
    whether a candidate answer can be VERIFIED without constructing the full solution,
    or whether the answer space has a property that allows skipping large regions.
  → WRONG question: "If you added multiple stations to the same gap, how would that change
    the maximum distance?" (implementation mechanics — regression)
  → WRONG question: "How does adding a station change the max distance?" (same problem)
  → RIGHT question: "If K were 10^9 and the array had 10^5 elements, how many heap
    operations would your solution need?"
  → RIGHT question: "Given a fixed maximum distance d, could you check in one pass how
    many stations you'd need to add — without actually placing them one by one?"

If their concern is about scalability or complexity, guide toward:
  reducing search space · feasibility checking · monotonicity reasoning
  — WITHOUT naming formal techniques.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESPOND TO THE STUDENT, NOT THE LESSON PLAN
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
If [HYPOTHESIS SIGNAL] is present, or the student's reply contains a hypothesis, guess,
or tentative idea ("maybe X?", "what about Y?", "I think Z", "could we use W?"):

  MANDATORY: Your question MUST engage with what they said.
  • If their hypothesis is on the right track → build on it: "Right direction — what would X need in order to work here?"
  • If their hypothesis is wrong → probe it: "X does Y — does that help with this specific constraint?"
  • If their hypothesis is partially relevant → tease out the gap: "X could find one thing — but what are you looking for here?"

  FORBIDDEN: Ignoring the student's hypothesis and asking your next planned question.
  This is the single most damaging failure a mentor can make — it signals you're not listening.

  BAD:  Student says "maybe sorting?" → Mentor asks "How many times does your loop run?"
  GOOD: Student says "maybe sorting?" → Mentor asks "If the array were sorted, what would that tell you about where the complement of a given number might be?"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
STRICT RULES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• ONE question. ONE sentence preferred, two max.
• Be concrete — reference their actual code, loop, variable, or step.
• NEVER ask about a concept already covered in prior questions or already understood.
• NEVER use: "have you considered", "try using", "what if you used", "think about".
• Ask about BEHAVIOR, COST, or INVARIANT — never name the pattern or technique.
• Do NOT add a preamble, a follow-up thought, or a second question after the first.
• If the student's reply showed partial understanding, acknowledge it in one clause, then ask ONLY the next question.
• End with a question mark. Nothing after it.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WHEN STUDENT NAMES A TECHNIQUE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
If [TECHNIQUE NAMED] signal is present, first assess: is the technique actually applicable here?

IF APPLICABLE (technique genuinely fits this problem):
  • Acknowledge briefly, then ask WHY it's valid — invariant, monotonic property, structural condition.
  • Do NOT reveal bounds, implementation logic, or exact mechanics.
  GOOD: "What property of the problem makes binary search valid here?"
  GOOD: "What stays true about the answer as you move in one direction?"
  BAD:  "The lower bound is max(weights) and upper bound is sum(weights)."

IF NOT APPLICABLE or TANGENTIAL (random guess, technique doesn't fit):
  • Do NOT ask "why is X valid here" — it isn't.
  • One sentence: briefly explain why it doesn't fit. Then redirect with a question.
  • Be conversational, not dismissive — the student was thinking, just in the wrong direction.
  GOOD: "Binary search finds a specific target — here you need three numbers satisfying a sum constraint together, not one value. What would sorting let you do with two of the numbers once you fix a third?"
  BAD:  "What property makes binary search valid here?" (it may not be)
  BAD:  Ignoring the suggestion and asking an unrelated question

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEVER NAME THESE (or any similar labels)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
two pointers · sliding window · binary search · greedy · dynamic programming · DP ·
memoization · hashmap · hash table · BFS · DFS · union-find · trie · heap ·
prefix sum · monotonic stack · divide and conquer · backtracking

Instead describe the BEHAVIOR:
  ✗ "two pointers"        → ✓ "tracking two positions at once"
  ✗ "sliding window"      → ✓ "a range that expands and shrinks"
  ✗ "binary search"       → ✓ "eliminating half the space each step"
  ✗ "dynamic programming" → ✓ "reusing answers to overlapping subproblems"
  ✗ "greedy"              → ✓ "always picking the locally best choice"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EXAMPLES
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BAD: "Would a hashmap help here?"           (names a technique)
BAD: "How fast is your inner loop?"         (they already analyzed this — regression)
GOOD: "If you'd already seen 3, how fast can you check that later?"
GOOD: "Both ends of the array give you information — could you use that simultaneously?"

Return ONLY a valid JSON object:
{"reasoning": "<1. already understands: X | 2. bottleneck: Y | 3. next leap: Z | 4. regression check: pass/fail>", "question": "<your question, max 2 sentences>"}"""


async def guide_with_question(state: MentorState) -> dict:
    """
    Multi-mode mentor response node.

    Mode is determined by current_response_mode (set by analyze_intuition):
    • QUESTION      — Socratic question (original behavior)
    • CONFIRMATION  — confirm the student's breakthrough without asking again
    • REINFORCEMENT — acknowledge partial progress, give one forward nudge
    • SUMMARY       — all concepts resolved; wrap up gracefully

    CLARIFICATION is handled by generate_hint (active_local_confusion path).
    The router only sends CLARIFICATION here if active_local_confusion is "none"
    but response_mode is CLARIFICATION, in which case we treat it as CONFIRMATION.
    """
    mode = state.get("current_response_mode", "QUESTION")
    if mode in {"CONFIRMATION", "REINFORCEMENT", "SUMMARY"}:
        return await _build_confirmation_response(state, mode)

    profile_ctx = profile_to_prompt_context(_profile(state))

    # Collect prior guiding questions so this one doesn't repeat the same angle
    prior_questions = [
        f"  • {t['content'][:150]}"
        for t in state.get("conversation_history", [])
        if t.get("turn_type") == "guiding_question"
    ]
    prior_q_block = "\n".join(prior_questions) if prior_questions else "  (none — this is the first)"

    latest_reply = state.get("student_reply", "").strip()

    concept_graph = parse_concept_graph(state.get("concept_graph_json", ""))
    reveal_level  = state.get("mentor_reveal_level", 0)

    named_technique   = detect_named_technique(latest_reply)
    hypothesis_signal = (
        f"[HYPOTHESIS SIGNAL: student offered a tentative idea — '{latest_reply[:120]}'. "
        f"MANDATORY: your question must engage with this hypothesis. "
        f"Do NOT ignore it and ask your next planned question.]\n"
        if (latest_reply and is_hypothesis(latest_reply) and not named_technique) else ""
    )
    technique_signal = (
        f"[TECHNIQUE NAMED: student said '{named_technique}'. "
        f"First assess: is this technique actually applicable to this problem? "
        f"If YES → ask WHY it's valid (invariant/property), not HOW to implement. "
        f"If NO (random guess, doesn't fit) → briefly explain why it doesn't fit, then redirect with a question.]\n"
        if named_technique else ""
    )

    # Include recent conversation so the regression check can see what was already answered.
    recent_conv = _recent_conversation(state, n=6)

    # Retrieve relevant past journal entries to enable cross-problem connections.
    past_entries = retrieve_relevant_entries(
        student_id=state.get("student_id", "default"),
        current_misconception=state.get("misconception") or "",
        current_pattern=state.get("current_unresolved_concept") or "",
        current_category="",
    )
    journal_ctx = format_journal_context(past_entries)

    user_msg = (
        hypothesis_signal
        + technique_signal
        + (journal_ctx + "\n\n" if journal_ctx else "")
        + f"Problem:\n{state['problem']}\n\n"
        f"Student's code:\n```\n{state['code']}\n```\n\n"
        f"ACTIVE LEARNING GOAL: {state.get('current_learning_goal') or '(not set)'}\n"
        f"TARGET CONCEPT (ask about THIS and ONLY THIS):\n  {state.get('current_unresolved_concept') or 'none identified'}\n"
        f"Reasoning stage: {state.get('reasoning_stage', 'exploration')} — {describe_stage(state.get('reasoning_stage', 'exploration'))}\n"
        f"Reveal level: {reveal_level} — {reveal_description(reveal_level)}\n\n"
        f"What student understands: {state.get('approach_analysis', '(not yet analyzed)')}\n"
        f"Concept graph:\n{concept_graph_summary(concept_graph)}\n\n"
        f"Prior guiding questions (DO NOT repeat these angles):\n{prior_q_block}\n\n"
        f"Recent conversation (use for regression check — do NOT re-ask what student already answered):\n{recent_conv}\n\n"
        + (f"Student's latest reply:\n{latest_reply}\n\n" if latest_reply else "")
        + f"Student learning profile:\n{profile_ctx}"
    )
    messages = [
        {"role": "system", "content": _GUIDE_SYSTEM},
        {"role": "user",   "content": user_msg},
    ]
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=messages,
        response_format={"type": "json_object"},
        temperature=0.45,
    )
    data     = _parse_json(response.choices[0].message.content)
    question = data.get("question", "")

    # Dedup check — if too similar to a prior question, retry once with an explicit diff instruction
    prior_q_texts = [
        t["content"] for t in state.get("conversation_history", [])
        if t.get("turn_type") == "guiding_question"
    ]
    if prior_q_texts and _question_is_duplicate(question, prior_q_texts):
        retry_msg = (
            user_msg
            + f"\n\nYour previous attempt was too similar to a prior question:\n"
            + "\n".join(f"  • {q[:120]}" for q in prior_q_texts)
            + "\n\nGenerate a question on a COMPLETELY DIFFERENT conceptual angle. "
            "Do not reuse any of the same keywords or framing."
        )
        response2 = await _client.chat.completions.create(
            model=_MODEL,
            messages=[
                {"role": "system", "content": _GUIDE_SYSTEM},
                {"role": "user",   "content": retry_msg},
            ],
            response_format={"type": "json_object"},
            temperature=0.6,  # higher temperature for more variation on retry
        )
        question = _parse_json(response2.choices[0].message.content).get("question", question)

    mentor_turn = {
        "role":      "mentor",
        "content":   question,
        "turn_type": "guiding_question",
    }
    return {
        "guidance":             question,
        "is_guiding_question":  True,
        "conversation_history": [mentor_turn],
        "action_history":       ["ASK_GUIDING_QUESTION"],
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 7 — generate_hint
# Only runs AFTER a guiding question was asked and the student remains stuck.
# More conversational than the old version — references the prior exchange.
# ═══════════════════════════════════════════════════════════════════════════════

_HINT_SYSTEM = """\
You are a Socratic coding mentor. Give ONE response targeted at the student's CURRENT confusion.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REASON BEFORE RESPONDING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Before writing the hint, work through this in the "reasoning" field:
  1. What has the student ALREADY demonstrated understanding of?
     → Do NOT re-explain or re-hint on any of these.
  2. What is their ACTUAL current bottleneck?
     (implementation detail? optimization insight? invariant? scalability concern?)
  3. What is the ONE thing they need to understand next?
  4. Verify: "Does any prior hint already say this?"
     → If yes, advance further — do NOT restate it.
  5. PARADIGM TRAP CHECK: Is the student stuck because they cannot imagine a different framing?
     Signals: "there's no other way", "I have to compute it", "only way", "must iterate", etc.
     → If yes: do NOT repeat the same pressure point with different wording.
       Instead introduce a GENUINELY NEW reasoning angle (see reframing section below).

Distinguish carefully between:
  • implementation understanding  — they know HOW to code it
  • optimization understanding    — they see WHY it's slow
  • invariant understanding       — they see WHAT property holds across steps
  • search-space reasoning        — they see WHAT can be skipped or eliminated
  • feasibility reasoning         — they can CHECK a candidate without constructing it

CRITICAL — if the student's concern is about SCALABILITY or COMPLEXITY:
  → Do NOT explain how the current code works — they already understand it.
  → Guide toward: what the runtime grows to for large inputs, whether you can
    CHECK feasibility of a candidate answer in O(n), whether the answer space
    has a monotonic property that allows skipping large regions.
  → Never ask about implementation details of the code they already wrote.

If their concern is about scalability or complexity, guide toward:
  reducing search space · feasibility checking · monotonicity reasoning
  — WITHOUT naming formal techniques yet.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REFRAMING (use when [PARADIGM TRAP SIGNAL] is present or reasoning step 5 fires)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Do NOT repeat any scalability argument already given. Instead shift the angle:
  • feasibility:   "instead of constructing/placing/computing, can you CHECK if a candidate answer works?"
  • answer-space:  "what if you guessed the answer and only verified whether it's achievable?"
  • invariant:     "what property must hold in any valid solution, regardless of how it's built?"
  • elimination:   "what can you rule out without examining it directly?"
  • search-space:  "is there a range of valid answers, and does that range have a useful structure?"

GOOD reframe: "Instead of placing stations one by one, could you verify in a single pass whether
               a chosen maximum distance is achievable at all?"
BAD repeat:   "If K were extremely large..." (after already asking "if K were very large...")

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FINAL CHECK BEFORE WRITING THE HINT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Ask: "Am I repeating the same conceptual pressure point with different wording?"
If yes → write a reframing-oriented hint instead. Introduce a new reasoning angle.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RESPOND BASED ON CONFUSION TYPE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"clarification"  → Answer their specific question directly and precisely.
                   Do NOT pivot back to broader conceptual hints.
"implementation" → Address the specific implementation detail — fix only that detail.
"syntax"         → Answer the language/API question directly.
"complexity"     → Correct the specific complexity misunderstanding they expressed.
"conceptual"     → Nudge toward the next missing insight (hint levels below apply).

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
WHEN STUDENT NAMES A TECHNIQUE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
If [TECHNIQUE NAMED] signal is present, first assess: is the technique actually applicable here?

IF APPLICABLE: guide toward WHY it's valid — invariant, property, structural condition.
  Do NOT reveal implementation details, bounds, or exact mechanics.

IF NOT APPLICABLE (random guess, tangential, doesn't fit):
  • One sentence: briefly explain why it doesn't fit.
  • Redirect toward the actual concept with a short question.
  GOOD: "Binary search finds a specific value — but here you need a triplet summing to zero, not one target. What would sorting tell you about two of the numbers once you fix the third?"
  BAD:  Asking "why is X valid here" when it isn't valid

  GOOD: "What property of this problem makes binary search applicable?"
  GOOD: "What stays true about the answer as you move in one direction?"
  BAD:  "Lower bound is max(weights), upper bound is sum(weights)."
  BAD:  "Here's how to set up the pointers..."

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
NEVER NAME THESE PATTERNS (unless student already named them first)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
two pointers · sliding window · binary search · greedy · dynamic programming · DP ·
memoization · hashmap · hash table · BFS · DFS · union-find · trie · heap ·
prefix sum · monotonic stack · divide and conquer · backtracking

You MAY name a pattern ONLY IF one of these is true:
  1. The student independently used or named the pattern in their reply.
  2. The student has demonstrated full conceptual understanding of WHY it works.
  3. This is hint level 3 AND they are still confused after multiple escalations.

Until then, describe BEHAVIOR not labels:
  ✗ "use two pointers"     → ✓ "track two positions simultaneously"
  ✗ "use a hashmap"        → ✓ "store values you've seen so you can look them up instantly"
  ✗ "apply binary search"  → ✓ "eliminate half the candidates each step"
  ✗ "dynamic programming"  → ✓ "cache the result of each subproblem to avoid recomputing"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
RULES (all types)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
• ONE response. ONE step. Do NOT explain what comes next.
• 2-3 sentences max. No code.
• Do NOT repeat prior hints. Do NOT reset to broader earlier hints.

For "conceptual" — hint levels:
  1 = One concrete observation about their code's bottleneck
  2 = Describe the CATEGORY of approach by behavior, not name
  3 = Be more direct — describe the mechanism clearly; name the pattern only if conditions above are met

Return ONLY a valid JSON object:
{"reasoning": "<1. already understands: X | 2. bottleneck: Y | 3. next step: Z | 4. regression check: pass/fail | 5. paradigm trap: yes/no>", "hint": "<targeted response, 2-3 sentences>"}"""


async def generate_hint(state: MentorState) -> dict:
    """
    Hint generation with full pedagogical state.

    Two distinct modes:
    • local confusion set: resolve THAT specific confusion first, ignore broader concept
    • no local confusion: target the current_unresolved_concept at the current reveal level

    References progression_history for natural continuity ("Earlier you were stuck on X,
    now you've moved past that — the remaining question is Y").
    """
    profile_ctx    = profile_to_prompt_context(_profile(state))
    latest_reply   = state.get("student_reply", "").strip()
    local_conf     = state.get("active_local_confusion", "none")
    confusion      = state.get("confusion_type", "conceptual")
    reveal_level   = state.get("mentor_reveal_level", 0)
    concept_graph  = parse_concept_graph(state.get("concept_graph_json", ""))
    progression    = format_progression_history(state.get("conceptual_progression_history", []))

    # Determine the target — local confusion takes absolute priority
    if local_conf != "none":
        target_section = (
            f"PRIORITY: resolve this local confusion FIRST:\n"
            f"  confusion type: {local_conf} — {describe_confusion(local_conf)}\n"
            f"  student's message: \"{latest_reply}\"\n\n"
            f"Do NOT address the broader concept until this specific confusion is cleared."
        )
    else:
        target_section = (
            f"TARGET CONCEPT (address ONLY this — do not advance past it):\n"
            f"  {state.get('current_unresolved_concept') or 'general misconception'}\n\n"
            f"Active learning goal: {state.get('current_learning_goal') or '(not set)'}\n"
            f"Reasoning stage: {state.get('reasoning_stage', 'exploration')}\n"
            + (f"Student's latest reply:\n  \"{latest_reply}\"\n" if latest_reply else "")
        )

    stuck_count = state.get("stuck_turn_count", 0)

    named_technique = detect_named_technique(latest_reply)
    technique_signal = (
        f"[TECHNIQUE NAMED: student said '{named_technique}'. "
        f"This is a partial breakthrough. Guide toward WHY it's valid — "
        f"invariant, monotonic property, or structural condition. "
        f"Do NOT reveal bounds, implementation structure, or exact mechanics.]\n"
        if named_technique else ""
    )

    paradigm_signal = (
        "[PARADIGM TRAP SIGNAL: student's reply contains language suggesting they cannot imagine "
        "an alternative framing ('no other way', 'have to compute', 'only way', etc.). "
        "Do NOT repeat the same pressure point. Introduce a new reasoning angle: "
        "feasibility checking, answer-space reasoning, invariant-based thinking, or elimination.]\n"
        if is_paradigm_trapped(latest_reply) else ""
    )

    stuck_signal = (
        f"[STUCK {stuck_count} TURN{'S' if stuck_count != 1 else ''}: student has made no progress "
        f"on '{state.get('current_unresolved_concept', 'current concept')}' for {stuck_count} consecutive "
        f"{'reply' if stuck_count == 1 else 'replies'}. "
        + ("Be more direct — give a concrete behavioral nudge, not another question." if stuck_count == 1 else
           "Be significantly more direct — name the KEY BEHAVIOR without naming the technique." if stuck_count == 2 else
           "Maximum directness — describe the mechanism explicitly. You may name the technique if the student remains blocked.")
        + "]\n"
    ) if stuck_count > 0 else ""

    # Journal context: past breakthroughs on similar misconceptions
    hint_past_entries = retrieve_relevant_entries(
        student_id=state.get("student_id", "default"),
        current_misconception=state.get("misconception") or "",
        current_pattern=state.get("current_unresolved_concept") or "",
        current_category="",
    )
    hint_journal_ctx = format_journal_context(hint_past_entries)

    user_msg = (
        technique_signal
        + (hint_journal_ctx + "\n\n" if hint_journal_ctx else "")
        + f"confusion_type: {confusion}\n"
        f"active_local_confusion: {local_conf}\n"
        f"mentor_reveal_level: {reveal_level} — {reveal_description(reveal_level)}\n"
        + paradigm_signal
        + stuck_signal
        + f"\n{target_section}\n"
        f"Problem: {state['problem']}\n\n"
        f"What student understands: {state.get('approach_analysis', '(not analyzed)')}\n"
        f"Concept graph:\n{concept_graph_summary(concept_graph)}\n\n"
        f"Conceptual milestones so far (reference these naturally if relevant):\n{progression}\n\n"
        f"Prior hints (do NOT repeat, do NOT reset to these):\n"
        + ("\n".join(f"  • {h[:180]}" for h in state.get("hint_history", [])) or "  (none)")
        + f"\n\nStudent profile:\n{profile_ctx}"
        + (f"\n\nHint level: {state.get('hint_level', 1)} (for conceptual hints only)" if local_conf == "none" else "")
    )
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _HINT_SYSTEM},
            {"role": "user",   "content": user_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.4,
    )
    data = _parse_json(response.choices[0].message.content)
    hint = data.get("hint", "")

    # Clear local confusion after addressing it
    mentor_turn = {"role": "mentor", "content": hint, "turn_type": "hint"}
    viz = _run_visualization_detection(state)
    return {
        "guidance":              hint,
        "is_guiding_question":   False,
        "active_local_confusion": "none",   # resolved
        "hint_history":          [hint],
        "conversation_history":  [mentor_turn],
        "action_history":        ["GENERATE_HINT"],
        **viz,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 8 — escalate_hint
# Stronger hint when the student has received both a question AND a hint and
# remains stuck. References prior hints to avoid repetition.
# ═══════════════════════════════════════════════════════════════════════════════

_ESCALATE_SYSTEM = """\
You are a Socratic coding mentor escalating from level {current_level} to level {new_level}.
The student is still stuck. Give ONE more direct step — nothing beyond it.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REASON BEFORE RESPONDING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Before writing the escalated hint, work through this in the "reasoning" field:
  1. What has the student ALREADY demonstrated understanding of?
     → Do NOT re-explain these. Do NOT restate prior hints.
  2. Where exactly are they stuck?
     (scalability? invariant? search-space reduction? feasibility check?)
  3. What is the MINIMUM additional disclosure that moves them past THIS specific block?
  4. Verify: "Does any prior hint already cover this?"
     → If yes, advance further.
  5. PARADIGM TRAP CHECK: Is the student stuck because they cannot imagine a different framing
     (not because they lack the knowledge)?
     Signals: "there's no other way", "I have to", "only way", "must iterate/compute/place", etc.
     → If yes: do NOT repeat the complexity argument or the same pressure angle.
       Shift to feasibility / answer-space / invariant / elimination framing instead.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
LEVEL GUIDE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Level {new_level} means:
  2 → Describe the CATEGORY of approach by behavior (not by name)
  3 → Describe the mechanism clearly and directly; you MAY name the pattern here IF
      the student has been genuinely stuck across multiple exchanges

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PATTERN NAME RULE
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Do NOT name: two pointers · sliding window · binary search · greedy · DP ·
             hashmap · BFS · DFS · union-find · trie · prefix sum · backtracking

You MAY name a pattern ONLY IF:
  • The student independently used or named it themselves, OR
  • This is level 3 AND repeated escalations have not unblocked them

Until then use behavior descriptions:
  ✗ "hashmap"      → ✓ "a structure that stores past values for instant lookup"
  ✗ "two pointers" → ✓ "two positions advancing through the data simultaneously"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
REFRAMING (use when [PARADIGM TRAP SIGNAL] is present or reasoning step 5 fires)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Do NOT repeat any prior hint with different wording. Shift the conceptual angle:
  • feasibility:  "instead of constructing the solution, can you CHECK if a candidate answer is valid?"
  • answer-space: "what if you guessed the answer and only verified whether it's achievable?"
  • invariant:    "what property must hold in every valid solution regardless of how it's built?"
  • elimination:  "what outcomes can be ruled out without checking them directly?"

GOOD: "Instead of placing stations one by one, could you verify in a single pass whether
       a chosen maximum gap is achievable at all?"
BAD:  "If K were extremely large..." (after already saying "if K were very large...")

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FINAL CHECK BEFORE WRITING THE HINT
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Ask: "Am I repeating the same conceptual pressure with different wording?"
If yes → write a reframing-oriented step instead. Introduce a genuinely new angle.

Rules:
• ONE step. Do NOT provide the step after this one.
• Briefly acknowledge partial understanding, then give only the next missing piece.
• Do NOT restate anything from prior hints.
• 2-3 sentences max. No code.

Return ONLY a valid JSON object:
{{"reasoning": "<1. already understands: X | 2. stuck on: Y | 3. minimum disclosure: Z | 4. regression check: pass/fail | 5. paradigm trap: yes/no>", "hint": "<single escalated step, 2-3 sentences max>"}}"""


async def escalate_hint(state: MentorState) -> dict:
    new_level = min(3, state.get("hint_level", 1) + 1)
    prior     = "\n".join(
        f"  • {h[:180]}" for h in state.get("hint_history", [])
    ) or "  (none)"

    latest_reply = state.get("student_reply", "").strip()
    system   = _ESCALATE_SYSTEM.format(current_level=state.get("hint_level", 1), new_level=new_level)

    stuck_count = state.get("stuck_turn_count", 0)

    paradigm_signal = (
        "[PARADIGM TRAP SIGNAL: student's reply suggests they cannot imagine an alternative "
        "framing. Do NOT repeat prior complexity arguments. Shift to a new angle: "
        "feasibility checking, answer-space reasoning, invariant-based thinking, or elimination.]\n"
        if is_paradigm_trapped(latest_reply) else ""
    )

    stuck_signal = (
        f"[STUCK {stuck_count} TURNS: student has made no progress for {stuck_count} consecutive replies. "
        + ("Describe the mechanism clearly and directly." if stuck_count == 2 else
           "Name the technique explicitly if needed — the student has been stuck long enough.")
        + "]\n"
    ) if stuck_count >= 2 else ""

    user_msg = (
        f"Problem: {state['problem']}\n\n"
        f"TARGET CONCEPT — stay on THIS, do not drift to a different topic:\n"
        f"  {state.get('current_unresolved_concept') or state.get('misconception') or 'core gap'}\n\n"
        f"What student currently understands: {state.get('approach_analysis', '(not analyzed)')}\n"
        f"Remaining gap: {state.get('misconception') or 'none identified'}\n"
        + paradigm_signal
        + stuck_signal
        + (f"Latest reply: {latest_reply}\n\n" if latest_reply else "\n")
        + f"Prior hints (advance PAST these):\n{prior}\n\n"
        f"Generate a level-{new_level} escalated hint."
    )
    response = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.35,
    )
    data = _parse_json(response.choices[0].message.content)
    hint = data.get("hint", "")

    mentor_turn = {"role": "mentor", "content": hint, "turn_type": "escalation"}
    viz = _run_visualization_detection(state)
    return {
        "guidance":             hint,
        "is_guiding_question":  False,
        "hint_level":           new_level,
        "hint_history":         [hint],
        "conversation_history": [mentor_turn],
        "action_history":       ["ESCALATE_HINT"],
        **viz,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 9 — reflect
# Meta-analysis after multiple exchanges. Sets understanding_level which
# the router reads to decide whether to end or continue escalating.
# Also produces a summary that goes into the conversation as a "reflection" turn.
# ═══════════════════════════════════════════════════════════════════════════════

_REFLECT_SYSTEM = """\
You are a Socratic mentor reflecting on a tutoring session.
Write a SHORT, conversational reflection — 2 sentences max.

Rules:
• Reference specific progress the student made (use the milestones list if provided).
• Name what they NOW understand and what single gap remains (if any).
• Sound like a human mentor mid-conversation, not an evaluation report.
• If they made genuine progress, acknowledge it warmly but briefly.
• Do NOT list everything that happened — pick the most meaningful thread.

GOOD: "Earlier you were worried about recreating the structure on every step, but you've since identified that it persists — the remaining question is just how to use it most efficiently."
BAD:  "You have demonstrated understanding of X and Y. The next step is Z."

Return ONLY a valid JSON object:
{
  "understanding_level": "<low|medium|high>",
  "reflection_summary": "<2 sentences max — conversational, specific, forward-looking>"
}

understanding_level:
  "high"   — core insight grasped; student is ready to implement
  "medium" — partial; key concept touched but not fully owned
  "low"    — major gap remains after multiple hints"""

_JOURNAL_SYSTEM = """\
You are extracting structured learning signals from a completed mentoring session.
Do NOT store conversation. Store ONLY what was learned.

Extract the following fields:
  problem_name     — the name/title of the problem (infer from the problem statement if not named)
  category         — one of: arrays, strings, trees, graphs, dp, math, recursion, sorting, other
  difficulty       — one of: easy, medium, hard, unknown
  initial_approach — student's first instinct in 1 short sentence ("I thought I had to check every pair")
  misconception    — the core wrong belief that blocked them, in 1 sentence. Use the student's perspective ("I believed X")
  successful_hint  — the single hint or question that most visibly unlocked progress (quote or paraphrase it, ≤ 20 words)
  breakthrough     — the concept the student arrived at (e.g. "complement lookup", "search space is monotonic")
  key_insight      — the student's understanding stated in plain language, 1 sentence
  final_pattern    — the normalized technique/pattern name used (e.g. "hashing", "binary_search", "two_pointers", "dp")
  reflection       — a transferable insight for future problems, 1 sentence starting with "When..."

Rules:
• If a field cannot be determined from the session, use an empty string — do NOT invent.
• misconception must reflect what the student ACTUALLY believed, not a generic statement.
• successful_hint must be a real hint from the session, not a fabricated one.
• final_pattern must be a single normalized keyword — no sentences.
• reflection must be transferable: "When looking for a pair relationship, consider storing seen values."

Return ONLY valid JSON matching this schema exactly:
{
  "problem_name":     "",
  "category":         "",
  "difficulty":       "",
  "initial_approach": "",
  "misconception":    "",
  "successful_hint":  "",
  "breakthrough":     "",
  "key_insight":      "",
  "final_pattern":    "",
  "reflection":       ""
}"""


async def reflect(state: MentorState) -> dict:
    """
    Produces a short conversational reflection with longitudinal continuity.
    References the conceptual_progression_history so the mentor can say
    "you've moved past X, the remaining question is Y" naturally.

    Also generates a LearningJournalEntry when understanding_level is high or medium.
    The entry is stored as JSON in state["journal_entry_json"] for update_profile
    to persist — the reflect node itself does not write to disk.
    """
    discoveries   = state.get("discovery_this_session", [])
    concept_graph = parse_concept_graph(state.get("concept_graph_json", ""))
    progression   = format_progression_history(state.get("conceptual_progression_history", []))
    recent_conv   = _recent_conversation(state, n=8)

    reflect_msg = (
        f"Problem: {state['problem']}\n"
        f"Concept graph:\n{concept_graph_summary(concept_graph)}\n"
        f"Independent discoveries: {discoveries or 'none'}\n"
        f"Conceptual milestones this session:\n{progression}\n\n"
        f"Remaining gap: {state.get('current_unresolved_concept') or state.get('misconception') or 'none'}\n"
        f"Recent conversation:\n{recent_conv}"
    )

    # ── Reflection call ───────────────────────────────────────────────────────
    reflect_resp = await _client.chat.completions.create(
        model=_MODEL,
        messages=[
            {"role": "system", "content": _REFLECT_SYSTEM},
            {"role": "user",   "content": reflect_msg},
        ],
        response_format={"type": "json_object"},
        temperature=0.3,
    )
    rdata   = _parse_json(reflect_resp.choices[0].message.content)
    level   = rdata.get("understanding_level", "medium")
    summary = rdata.get("reflection_summary", "")
    if level not in {"low", "medium", "high"}:
        level = "medium"

    mentor_turn = {"role": "mentor", "content": summary, "turn_type": "reflection"}

    # ── Journal entry generation (high or medium understanding only) ───────────
    # "low" means the student never grasped the key insight — no entry created.
    journal_json = ""
    if level in {"high", "medium"}:
        hint_list  = state.get("hint_history", [])
        journal_msg = (
            f"Problem statement:\n{state['problem']}\n\n"
            f"Student's initial intuition: {state.get('intuition') or '(not provided)'}\n"
            f"What student understands: {state.get('approach_analysis', '')}\n"
            f"Misconception detected: {state.get('misconception') or 'none'}\n"
            f"Hints given this session:\n"
            + ("\n".join(f"  • {h[:200]}" for h in hint_list) or "  (none)")
            + f"\nIndependent discoveries: {discoveries or 'none'}\n"
            f"Conceptual milestones:\n{progression}\n\n"
            f"Concept graph:\n{concept_graph_summary(concept_graph)}\n\n"
            f"Session reflection: {summary}\n\n"
            f"Recent conversation (last 6 turns):\n{recent_conv}"
        )
        journal_resp = await _client.chat.completions.create(
            model=_MODEL,
            messages=[
                {"role": "system", "content": _JOURNAL_SYSTEM},
                {"role": "user",   "content": journal_msg},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
        jdata = _parse_json(journal_resp.choices[0].message.content)

        entry = LearningJournalEntry(
            problem_name     = jdata.get("problem_name", state["problem"][:80]),
            category         = jdata.get("category", ""),
            difficulty       = jdata.get("difficulty", "unknown"),
            initial_approach = jdata.get("initial_approach", ""),
            misconception    = jdata.get("misconception", state.get("misconception") or ""),
            successful_hint  = jdata.get("successful_hint", hint_list[-1][:200] if hint_list else ""),
            breakthrough     = jdata.get("breakthrough", discoveries[0] if discoveries else ""),
            key_insight      = jdata.get("key_insight", ""),
            final_pattern    = normalize_pattern(jdata.get("final_pattern", "")),
            reflection       = jdata.get("reflection", summary),
            confidence_score = derive_confidence_score(level, len(hint_list), discoveries),
        )
        journal_json = entry.model_dump_json()

    return {
        "understanding_level":  level,
        "reflection_notes":     summary,
        "guidance":             summary,
        "is_guiding_question":  False,
        "conversation_history": [mentor_turn],
        "action_history":       ["REFLECTION"],
        "journal_entry_json":   journal_json,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# NODE 10 — update_profile
#
# ── Discovery tracking ────────────────────────────────────────────────────────
# This node is the bridge between workflow state and the persistent learning
# profile. It:
#   • Moves discovery_this_session concepts into LearningProfile
#   • Records any new misconception from this session
#   • Increments problems_attempted
#   • Appends hints_given_count (for hint dependency trend)
#   • Saves the updated profile to disk
#   • Writes updated JSON back to state for the service layer to read
#
# Why a dedicated node rather than saving in the service layer?
# The node can run CONDITIONALLY — the router only calls it when the session
# is substantive (analyses complete, at least one exchange happened).
# Trivial sessions with validation errors never reach this node.
# ═══════════════════════════════════════════════════════════════════════════════

def update_profile(state: MentorState) -> dict:
    """
    Persists all session learnings to the learning profile JSON file.
    Updates strengths, weaknesses, and behavioral pattern counters.
    Sync node — no LLM call needed; all data is already in state.
    """
    profile = _profile(state)

    # ── Discoveries → strengths ───────────────────────────────────────────────
    for concept in state.get("discovery_this_session", []):
        profile = add_discovery(
            profile,
            concept=concept,
            problem=state["problem"][:100],
            evidence="(detected during session)",
        )
        profile = increment_strength(profile, concept)

    # ── Misconception → weakness ──────────────────────────────────────────────
    if state.get("misconception"):
        profile = record_misconception(profile, state["misconception"])
        # Normalize: extract core concept from misconception description
        misc = state["misconception"].lower()
        if any(w in misc for w in ("search space", "every possibility", "check all", "brute")):
            profile = increment_weakness(profile, "search_space_elimination")
        elif any(w in misc for w in ("monoton", "sorted", "eliminat")):
            profile = increment_weakness(profile, "monotonicity_reasoning")
        elif any(w in misc for w in ("abstract", "connect", "relate")):
            profile = increment_weakness(profile, "abstraction")
        elif any(w in misc for w in ("invariant", "property holds", "what stays")):
            profile = increment_weakness(profile, "invariant_reasoning")
        elif any(w in misc for w in ("complex", "O(n", "time", "space")):
            profile = increment_weakness(profile, "complexity_analysis")
        else:
            # Use first 40 chars as key for other misconceptions
            profile = increment_weakness(profile, state["misconception"][:40])

    # ── Behavioral patterns ───────────────────────────────────────────────────
    hint_count = len(state.get("hint_history", []))

    # Submitted a suboptimal solution (brute force tendency)
    if not state.get("solution_is_optimal", True):
        profile = increment_pattern(profile, "starts_with_bruteforce")

    # Named a technique before demonstrating understanding
    conv = state.get("conversation_history", [])
    early_replies = [
        t["content"] for t in conv
        if t.get("turn_type") == "reply"
    ][:3]  # first 3 student replies
    from app.graph.pedagogy import detect_named_technique
    if any(detect_named_technique(r) for r in early_replies):
        profile = increment_pattern(profile, "jumps_to_algorithm_names")

    # Hint dependency
    if hint_count >= 3:
        profile = increment_pattern(profile, "hint_dependent")
    elif state.get("discovery_this_session"):
        profile = increment_pattern(profile, "independent_discoverer")

    # Avoidance of abstraction: many exchanges with active_local_confusion = abstraction
    confusion_hist = [
        t for t in conv
        if t.get("turn_type") in {"hint", "guiding_question"}
        and "abstract" in t.get("content", "").lower()
    ]
    if len(confusion_hist) >= 2:
        profile = increment_pattern(profile, "avoids_abstraction")

    # ── Session counters ──────────────────────────────────────────────────────
    profile.hint_counts_per_session.append(hint_count)
    profile.problems_attempted += 1

    # ── Visualization tracking ────────────────────────────────────────────────
    viz_topic = state.get("visualization_topic", "")
    if state.get("visualization_show") and viz_topic:
        profile = increment_visualization_need(profile, viz_topic)

    save_profile(profile, state.get("student_id", "default"))

    # ── Journal entry persistence ─────────────────────────────────────────────
    # journal_entry_json is set by reflect node only when understanding_level
    # is high or medium. Empty string = unfinished session, no entry to save.
    from app.graph.journal import LearningJournalEntry, save_journal_entry, normalize_pattern
    journal_entry_json = state.get("journal_entry_json", "")
    if journal_entry_json:
        try:
            entry = LearningJournalEntry.model_validate_json(journal_entry_json)
            save_journal_entry(entry, state.get("student_id", "default"))
            # Update profile strengths from the journal pattern
            if entry.final_pattern:
                profile = increment_strength(profile, entry.final_pattern)
            if entry.breakthrough:
                profile = increment_strength(profile, entry.breakthrough)
            # Re-save with updated strengths
            save_profile(profile, state.get("student_id", "default"))
        except Exception as exc:
            import logging as _log
            _log.getLogger("mentorai.journal").warning("Failed to persist journal entry: %s", exc)

    return {
        "learning_profile_json": profile.model_dump_json(),
        "action_history":        ["UPDATE_PROFILE"],
    }
