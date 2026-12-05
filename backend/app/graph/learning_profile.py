# ─────────────────────────────────────────────────────────────────────────────
# Learning Progress State — the mentor's long-term memory of the student.
#
# ── Why TWO types of state? ───────────────────────────────────────────────────
# MentorState (workflow state) resets each request — it tracks what's happening
# right now in a single problem session.
# LearningProfile (this file) accumulates across ALL sessions — it tracks WHO
# the student is as a learner: what they've independently discovered, what
# misconceptions recur, whether their hint dependency is improving.
#
# This separation mirrors how a human tutor thinks:
#   Short-term: "Where are they stuck in THIS problem?"
#   Long-term:  "What patterns do I see across all our sessions?"
#
# ── Why discovery tracking matters pedagogically ─────────────────────────────
# Independent discovery produces deeper, more durable understanding than being
# shown an answer. A concept the student worked out themselves is one they truly
# own. The mentor should:
#   • Reference prior discoveries naturally ("You found complement lookup before...")
#   • Use discoveries to calibrate escalation speed (can be more direct faster)
#   • Celebrate and reinforce moments of genuine insight
#
# ── Storage choice (JSON file) ───────────────────────────────────────────────
# Simple, human-readable, zero infrastructure. The student can inspect their
# own learning profile — educational transparency is a feature.
# To scale to multi-user: replace load/save with a real database layer;
# nothing else in the codebase changes.
# ─────────────────────────────────────────────────────────────────────────────

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

# Path: backend/app/graph/ → backend/ → backend/data/
DATA_DIR      = Path(__file__).parent.parent.parent / "data"
PROFILES_DIR  = DATA_DIR / "profiles"
# Legacy path kept for backward compatibility
PROFILE_PATH  = DATA_DIR / "learning_profile.json"


def _profile_path(student_id: str) -> Path:
    safe_id = "".join(c for c in student_id if c.isalnum() or c in "-_")[:64] or "default"
    return PROFILES_DIR / f"{safe_id}.json"


# ── Data models ───────────────────────────────────────────────────────────────

class DiscoveredConcept(BaseModel):
    """
    A concept the student independently arrived at without being told.

    Tracking the EVIDENCE field is important: it records exactly what in
    the student's code or intuition revealed the discovery. This lets the
    mentor reference it naturally: "Last time, you realized on your own
    that storing complements avoids the inner loop — this problem has a
    similar pattern..."
    """
    concept: str           # normalised name, e.g. "complement lookup", "two pointers"
    problem_context: str   # which problem triggered it (brief description)
    evidence: str = ""     # what in code/intuition showed the independent discovery
    discovered_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class MisconceptionRecord(BaseModel):
    """
    A recurring pattern of incorrect or incomplete thinking.

    Tracking occurrences lets the mentor respond differently the second or
    third time a misconception appears: gentle reference rather than surprise.
    The mentor should reference these supportively, NOT punitively:
      ✓ "I notice you're again assuming the array is sorted — worth double-checking."
      ✗ "You keep making this mistake."
    """
    description: str
    occurrences: int = 1
    resolved: bool = False    # True when not seen for 2+ sessions
    first_seen: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    last_seen: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class LearningProfile(BaseModel):
    """
    The student's complete learning history, persisted across all sessions.

    The router reads a compact summary of this to:
      • Skip slow Socratic buildup for concepts the student already owns
      • Reference known misconceptions before they reappear
      • Assess whether hint dependency is improving over time
    """
    discovered_concepts: list[DiscoveredConcept] = []
    misconceptions: list[MisconceptionRecord] = []
    hint_counts_per_session: list[int] = []  # 0=solved alone, high=dependent
    problems_attempted: int = 0
    last_updated: str = ""

    # ── Profile-aware counters ────────────────────────────────────────────────
    # strengths: concepts the student has independently discovered across sessions.
    #   Key = normalized concept name. Value = times independently discovered.
    #   High count → mentor can reference this concept and escalate faster.
    strengths: dict[str, int] = {}

    # weaknesses: concepts/reasoning types the student repeatedly struggles with.
    #   Key = normalized concept/reasoning key. Value = times observed struggling.
    #   High count → mentor should change teaching style, not repeat same approach.
    weaknesses: dict[str, int] = {}

    # patterns: recurring behavioral tendencies observed across sessions.
    #   Known keys:
    #     "starts_with_bruteforce"    — submitted suboptimal O(n²+) solution
    #     "jumps_to_algorithm_names"  — names technique before understanding WHY
    #     "avoids_abstraction"        — prefers concrete code, resists abstract reasoning
    #     "hint_dependent"            — session required 3+ hints to progress
    #     "independent_discoverer"    — made at least one discovery without hints
    patterns: dict[str, int] = {}

    # visualization_needed: topics where the student repeatedly needed a visualizer.
    #   Key = catalog topic key (e.g. "binary_search", "recursion").
    #   Value = number of sessions where a visualization was recommended for that topic.
    #   High count → offer visualization earlier in future sessions on this topic.
    visualization_needed: dict[str, int] = {}


# ── Persistence ───────────────────────────────────────────────────────────────

def load_profile(student_id: str = "default") -> LearningProfile:
    """Load from disk; return a blank profile on first run or corruption."""
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    path = _profile_path(student_id)
    if path.exists():
        try:
            return LearningProfile(**json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            pass
    # Legacy fallback: migrate old single-file profile if it exists
    if PROFILE_PATH.exists():
        try:
            return LearningProfile(**json.loads(PROFILE_PATH.read_text(encoding="utf-8")))
        except Exception:
            pass
    return LearningProfile()


def save_profile(profile: LearningProfile, student_id: str = "default") -> None:
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    profile.last_updated = datetime.now(timezone.utc).isoformat()
    _profile_path(student_id).write_text(profile.model_dump_json(indent=2), encoding="utf-8")


def add_discovery(profile: LearningProfile, concept: str, problem: str, evidence: str) -> LearningProfile:
    """
    Add a discovery only if it isn't already tracked.
    Deduplication prevents re-logging the same concept across sessions.
    """
    existing = [c.concept.lower() for c in profile.discovered_concepts]
    if concept.lower() not in existing:
        profile.discovered_concepts.append(
            DiscoveredConcept(concept=concept, problem_context=problem, evidence=evidence)
        )
    return profile


def record_misconception(profile: LearningProfile, description: str) -> LearningProfile:
    """
    Increment count if misconception already tracked; add new record otherwise.

    Uses canonical category matching (from journal.canonicalize_misconception) so
    that LLM paraphrases of the same underlying misconception collapse to one entry
    rather than creating dozens of near-duplicate records.

    Fallback: if no canonical category matches, deduplicate on first 60 chars.
    """
    # Import here to avoid circular imports at module load time
    from app.graph.journal import canonicalize_misconception
    if not description or description.lower() == "null":
        return profile

    canonical = canonicalize_misconception(description)
    now = datetime.now(timezone.utc).isoformat()

    for m in profile.misconceptions:
        existing_canon = canonicalize_misconception(m.description)
        if existing_canon and existing_canon == canonical:
            m.occurrences += 1
            m.last_seen = now
            return profile

    # No match — store with canonical description if one was found,
    # otherwise store the original (capped to avoid unbounded growth)
    stored = canonical if canonical and len(canonical) < 60 else description[:120]
    profile.misconceptions.append(MisconceptionRecord(description=stored))
    return profile


def increment_strength(profile: LearningProfile, concept: str) -> LearningProfile:
    key = concept.lower().strip().replace(" ", "_")
    profile.strengths[key] = profile.strengths.get(key, 0) + 1
    return profile


def increment_weakness(profile: LearningProfile, concept: str) -> LearningProfile:
    key = concept.lower().strip().replace(" ", "_")[:50]
    profile.weaknesses[key] = profile.weaknesses.get(key, 0) + 1
    return profile


def increment_pattern(profile: LearningProfile, pattern: str) -> LearningProfile:
    profile.patterns[pattern] = profile.patterns.get(pattern, 0) + 1
    return profile


def increment_visualization_need(profile: LearningProfile, topic: str) -> LearningProfile:
    """Record that a visualization was recommended for this topic this session."""
    key = topic.lower().strip()
    profile.visualization_needed[key] = profile.visualization_needed.get(key, 0) + 1
    return profile


# ── LLM context builder ───────────────────────────────────────────────────────

def profile_to_prompt_context(profile: LearningProfile) -> str:
    """
    Generates a USER LEARNING PROFILE block for injection into mentor prompts.

    Includes strengths, weaknesses, patterns, and concrete adaptation rules
    so the mentor adjusts HOW it teaches without revealing solutions earlier.
    """
    lines = ["━━ USER LEARNING PROFILE ━━"]

    # Strengths — concepts discovered independently, sorted by count
    if profile.strengths:
        top = sorted(profile.strengths.items(), key=lambda x: -x[1])[:6]
        lines.append("Strengths (independently discovered):")
        for concept, count in top:
            lines.append(f"  {concept.replace('_', ' ')}: {count}x")
    else:
        lines.append("Strengths: none recorded yet")

    # Weaknesses — recurring struggle areas, sorted by count
    if profile.weaknesses:
        top = sorted(profile.weaknesses.items(), key=lambda x: -x[1])[:5]
        lines.append("Weaknesses (recurring struggles):")
        for concept, count in top:
            lines.append(f"  {concept.replace('_', ' ')}: {count}x")
    else:
        lines.append("Weaknesses: none recorded yet")

    # Behavioral patterns
    if profile.patterns:
        lines.append("Recurring patterns:")
        for pattern, count in sorted(profile.patterns.items(), key=lambda x: -x[1]):
            lines.append(f"  {pattern.replace('_', ' ')}: {count}x")

    # Hint dependency trend
    recent = profile.hint_counts_per_session[-5:]
    if recent:
        avg = sum(recent) / len(recent)
        trend = "improving" if len(recent) >= 2 and recent[-1] < recent[0] else "stable"
        lines.append(f"Hint dependency: {avg:.1f} avg/session ({trend})")

    lines.append("")
    lines.append("━━ ADAPTATION RULES ━━")

    # Strength-based rules: known concepts → escalate faster
    strong = [k for k, v in profile.strengths.items() if v >= 2]
    if strong:
        lines.append(f"• Student already owns: {', '.join(s.replace('_',' ') for s in strong[:4])}.")
        lines.append("  → Skip slow buildup for these. Reference them as known foundations.")

    # Weakness-based rules: recurring struggles → change style
    weak_high = [(k, v) for k, v in profile.weaknesses.items() if v >= 3]
    if weak_high:
        for concept, count in weak_high[:3]:
            c = concept.replace("_", " ")
            if "abstraction" in concept or "abstract" in concept:
                lines.append(f"• '{c}' is a recurring weakness ({count}x) → use concrete examples (arrays of 3-4 elements) before asking abstract questions.")
            elif "search_space" in concept or "elimination" in concept:
                lines.append(f"• '{c}' is a recurring weakness ({count}x) → use small elimination examples before abstract reasoning.")
            elif "monoton" in concept:
                lines.append(f"• '{c}' is a recurring weakness ({count}x) → demonstrate monotonicity with a tiny 3-element example first.")
            else:
                lines.append(f"• '{c}' is a recurring weakness ({count}x) → try a different teaching angle; prior approach hasn't worked.")

    # Pattern-based rules
    if profile.patterns.get("jumps_to_algorithm_names", 0) >= 2:
        lines.append("• Student frequently names techniques before understanding WHY → always ask structural property before acknowledging the name.")
    if profile.patterns.get("starts_with_bruteforce", 0) >= 3:
        lines.append("• Student consistently starts brute-force → ask about efficiency early in the session.")
    if profile.patterns.get("hint_dependent", 0) >= 3:
        lines.append("• Student often needs many hints → be patient; use more concrete stepping stones.")
    if profile.patterns.get("independent_discoverer", 0) >= 2:
        lines.append("• Student has a track record of independent discovery → give them more space before hinting.")
    if profile.patterns.get("avoids_abstraction", 0) >= 2:
        lines.append("• Student resists abstract reasoning → anchor all questions to specific lines of their code.")

    # Visualization history — topics where this student needed visual aids
    if profile.visualization_needed:
        top_viz = sorted(profile.visualization_needed.items(), key=lambda x: -x[1])[:4]
        lines.append("Visualization history (topics needing visual aids):")
        for topic, count in top_viz:
            lines.append(f"  {topic.replace('_', ' ')}: {count}x")
        lines.append("  → For these topics, offer a visualizer earlier if student shows confusion.")

    if len(lines) <= 10:
        lines.append("• No strong patterns yet — use default teaching strategy.")

    lines.append("")
    lines.append("Use the above to influence HOW you teach. Never reveal solutions earlier because of profile data.")

    return "\n".join(lines)


# ── Session-end persistence ───────────────────────────────────────────────────
# Pure Python, no LLM call. Moved out of the old LangGraph update_profile node
# when the pipeline was collapsed to 2 calls/message — the logic itself is
# unchanged.

def apply_session_learnings(
    profile: LearningProfile,
    *,
    discoveries: list[str],
    misconception: str | None,
    solution_is_optimal: bool,
    hint_count: int,
    conversation_history: list[dict],
    visualization_show: bool,
    visualization_topic: str,
    problem: str,
) -> LearningProfile:
    """
    Updates strengths/weaknesses/behavioral-pattern counters and session
    counters on `profile` from one completed mentor turn/session. Caller is
    responsible for calling save_profile() afterward.
    """
    from app.graph.pedagogy import detect_named_technique

    for concept in discoveries:
        profile = add_discovery(profile, concept=concept, problem=problem[:100], evidence="(detected during session)")
        profile = increment_strength(profile, concept)

    if misconception:
        profile = record_misconception(profile, misconception)
        misc = misconception.lower()
        if any(w in misc for w in ("search space", "every possibility", "check all", "brute")):
            profile = increment_weakness(profile, "search_space_elimination")
        elif any(w in misc for w in ("monoton", "sorted", "eliminat")):
            profile = increment_weakness(profile, "monotonicity_reasoning")
        elif any(w in misc for w in ("abstract", "connect", "relate")):
            profile = increment_weakness(profile, "abstraction")
        elif any(w in misc for w in ("invariant", "property holds", "what stays")):
            profile = increment_weakness(profile, "invariant_reasoning")
        elif any(w in misc for w in ("complex", "o(n", "time", "space")):
            profile = increment_weakness(profile, "complexity_analysis")
        else:
            profile = increment_weakness(profile, misconception[:40])

    if not solution_is_optimal:
        profile = increment_pattern(profile, "starts_with_bruteforce")

    early_replies = [t["content"] for t in conversation_history if t.get("turn_type") == "reply"][:3]
    if any(detect_named_technique(r) for r in early_replies):
        profile = increment_pattern(profile, "jumps_to_algorithm_names")

    if hint_count >= 3:
        profile = increment_pattern(profile, "hint_dependent")
    elif discoveries:
        profile = increment_pattern(profile, "independent_discoverer")

    confusion_hist = [
        t for t in conversation_history
        if t.get("turn_type") in {"hint", "guiding_question"} and "abstract" in t.get("content", "").lower()
    ]
    if len(confusion_hist) >= 2:
        profile = increment_pattern(profile, "avoids_abstraction")

    profile.hint_counts_per_session.append(hint_count)
    profile.problems_attempted += 1

    if visualization_show and visualization_topic:
        profile = increment_visualization_need(profile, visualization_topic)

    return profile
