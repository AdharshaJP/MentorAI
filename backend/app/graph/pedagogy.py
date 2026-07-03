# ─────────────────────────────────────────────────────────────────────────────
# Pedagogical state management utilities.
#
# This module separates pedagogical reasoning from node implementations.
# Every helper here answers a question about the student's current state
# that a human tutor would naturally track:
#
#   • What does the student understand so far? (concept graph)
#   • What specific thing are they confused about RIGHT NOW? (local confusion)
#   • How much can the mentor reveal at this point? (reveal level)
#   • Where are they in the reasoning chain? (reasoning stage)
#
# ── Why a concept graph instead of topic labels ───────────────────────────────
# Topic labels ("binary search", "DP") are mentor abstractions — they don't
# reflect what the student actually grasps. A concept graph tracks the
# specific conceptual nodes that must be resolved for understanding:
#
#   BAD state: "student struggles with binary search"
#   GOOD state: "student understands search space reduction but not
#                the invariant that keeps the answer in the remaining range"
#
# ── Why reveal levels matter ──────────────────────────────────────────────────
# Naming a technique (e.g., "two pointers") collapses the student's exploration
# prematurely. A student who discovers the behavior themselves and then learns
# the name owns it. A student given the name first just pattern-matches.
# Reveal levels enforce the sequence: behavior → invariant → mechanism → name.
# ─────────────────────────────────────────────────────────────────────────────

import json
import re
from typing import Optional


# ── Concept Graph ──────────────────────────────────────────────────────────────
# The concept graph is a dict of {concept_label: bool} where True = student
# has demonstrated understanding of that concept. It is:
#   • Problem-specific — built by analyze_intuition from the problem statement
#   • Incremental — updated each time the student makes progress
#   • Authoritative — future hints target ONLY unresolved (False) nodes
#
# Example for Two Sum:
#   {
#     "complement_relationship": True,   ← student sees target - num = complement
#     "inner_loop_cost": False,          ← hasn't connected nested scan to O(n²)
#     "lookup_can_be_constant": False,   ← hasn't seen that storage enables O(1) check
#     "single_pass_sufficiency": False,  ← hasn't realized one pass is enough
#   }

def parse_concept_graph(json_str: str) -> dict:
    """Deserialize concept graph from state; return empty dict on missing/corrupt."""
    if not json_str:
        return {}
    try:
        return json.loads(json_str)
    except Exception:
        return {}


def serialize_concept_graph(graph: dict) -> str:
    return json.dumps(graph)


def merge_concept_graph(existing: dict, update: dict) -> dict:
    """
    Merge an update into the existing graph.
    Concepts can only move from False → True (understanding doesn't go backwards).
    New concepts in the update are added.
    """
    merged = dict(existing)
    for concept, understood in update.items():
        if concept not in merged:
            merged[concept] = understood
        elif understood:
            merged[concept] = True  # never un-mark a concept as understood
    return merged


def get_unresolved(graph: dict) -> list[str]:
    return [k for k, v in graph.items() if not v]


def get_resolved(graph: dict) -> list[str]:
    return [k for k, v in graph.items() if v]


def next_unresolved(graph: dict) -> Optional[str]:
    """Return the first unresolved concept (insertion order = pedagogical order)."""
    unresolved = get_unresolved(graph)
    return unresolved[0] if unresolved else None


def concept_graph_summary(graph: dict) -> str:
    """Compact text block for injection into prompts."""
    if not graph:
        return "  (not yet built — will be populated after first INTUITION_ANALYSIS)"
    lines = []
    for concept, understood in graph.items():
        mark = "✓" if understood else "✗"
        lines.append(f"  {mark} {concept}")
    return "\n".join(lines)


def all_concepts_resolved(graph: dict) -> bool:
    return bool(graph) and all(graph.values())


# ── Reveal Levels ──────────────────────────────────────────────────────────────
# Controls how much the mentor is allowed to disclose at each stage.
# The level advances when the student demonstrates understanding;
# it can also advance under persistent struggle (last resort).
#
# Level 0 — Questions only. No hints, no behavior descriptions.
# Level 1 — Conceptual nudges. Describe behavior, never name the technique.
# Level 2 — Invariant guidance. What stays true? What changes?
# Level 3 — Abstract strategy. Describe the mechanism without naming it.
# Level 4 — Technique names allowed. Student has earned the label.
# Level 5 — Implementation guidance allowed. Full clarity.

REVEAL_DESCRIPTIONS = {
    0: "questions only — no behavior descriptions, no hints",
    1: "behavioral nudges — describe effects and costs, never name techniques",
    2: "invariant guidance — what property holds/breaks across the iteration",
    3: "mechanism description — explain HOW it works without naming it",
    4: "technique names now allowed — student has demonstrated understanding",
    5: "implementation guidance allowed — provide concrete direction",
}


def reveal_description(level: int) -> str:
    return REVEAL_DESCRIPTIONS.get(max(0, min(5, level)), REVEAL_DESCRIPTIONS[3])


def can_name_technique(level: int) -> bool:
    """Pattern names (two pointers, DP, etc.) only at level 4+."""
    return level >= 4


def can_give_implementation(level: int) -> bool:
    return level >= 5


def clamp_reveal_level(level: int) -> int:
    return max(0, min(5, level))


# ── Local Confusion Types ──────────────────────────────────────────────────────
# When a student replies, they may not be confused about the high-level concept
# at all — they may have a very specific, local confusion that must be resolved
# before they can make progress. The mentor must address THAT first.
#
# Local confusion types:
#   implementation — right approach, wrong detail (scope, order, indexing, etc.)
#   complexity     — misunderstanding about time/space costs
#   abstraction    — can't connect their concrete code to the abstract idea
#   invariant      — doesn't see what property is preserved or violated
#   clarification  — specific "does X work like this?" question
#   syntax         — language or API question unrelated to the algorithm
#   none           — no immediate blockage; continue with learning goal

CONFUSION_DESCRIPTIONS = {
    "implementation": "right approach, wrong implementation detail (scope, order, indexing, etc.)",
    "complexity":     "misunderstanding about time or space trade-offs",
    "abstraction":    "can't connect their concrete code to the abstract idea",
    "invariant":      "doesn't see what property is preserved or violated across iterations",
    "clarification":  "specific 'does X work like this?' or 'how does Y behave?' question",
    "syntax":         "language or API question unrelated to the algorithm",
    "none":           "no immediate local blockage — continue with active learning goal",
}

VALID_CONFUSION_TYPES = set(CONFUSION_DESCRIPTIONS.keys())


def describe_confusion(confusion_type: str) -> str:
    return CONFUSION_DESCRIPTIONS.get(confusion_type, "unclassified confusion")


# ── Reasoning Stages ──────────────────────────────────────────────────────────
# The reasoning stage describes WHERE in the conceptual chain the student is.
# It drives the TYPE of question/hint that's most useful right now.
#
# exploration  — trying things, hasn't identified the key insight area
# invariant    — working toward "what stays true at each step"
# elimination  — working toward "what can be ruled out"
# mechanism    — understands the concept, working out HOW to implement it
# mastery      — has demonstrated the full reasoning chain

STAGE_DESCRIPTIONS = {
    "exploration": "early; student is building intuition without a clear direction",
    "invariant":   "student is discovering what property holds across iterations",
    "elimination": "student is working out what can be skipped or reduced",
    "mechanism":   "student understands the concept, needs to see how it works",
    "mastery":     "student has demonstrated full understanding",
}

VALID_STAGES = set(STAGE_DESCRIPTIONS.keys())


def describe_stage(stage: str) -> str:
    return STAGE_DESCRIPTIONS.get(stage, "unknown stage")


# ── Progression History Formatter ─────────────────────────────────────────────

def format_progression_history(history: list[str], max_entries: int = 5) -> str:
    """Compact block of recent conceptual milestones for prompt injection."""
    recent = history[-max_entries:]
    if not recent:
        return "  (no milestones yet)"
    return "\n".join(f"  → {entry}" for entry in recent)


# ── Response Modes ─────────────────────────────────────────────────────────────
# Controls HOW the mentor responds to the student's current state.
# Selected by analyze_intuition; consumed by guide_with_question.
#
# QUESTION      — default; student still exploring; ask a Socratic question
# CONFIRMATION  — student just demonstrated a breakthrough; affirm briefly
# CLARIFICATION — student asked a direct question; answer it directly
# REINFORCEMENT — student partially correct; acknowledge then nudge forward
# SUMMARY       — all concept graph nodes resolved; wrap up the session

RESPONSE_MODES = {
    "QUESTION":       "ask a Socratic question to advance the student's reasoning",
    "CONFIRMATION":   "confirm the student's breakthrough and reinforce the insight",
    "CLARIFICATION":  "answer the student's direct confusion question briefly and directly",
    "REINFORCEMENT":  "acknowledge what they got right, then give one small forward nudge",
    "SUMMARY":        "all concepts resolved — wrap up the session gracefully",
}

VALID_RESPONSE_MODES = set(RESPONSE_MODES.keys())


def describe_response_mode(mode: str) -> str:
    return RESPONSE_MODES.get(mode, RESPONSE_MODES["QUESTION"])


# ── Clarification Detection ───────────────────────────────────────────────────
# Fast regex pre-signal for explicit clarification-seeking language.
# Passed as context into analyze_intuition so the LLM is less likely to
# misclassify short "means?" / "how?" messages as conceptual replies.

_CLARIFICATION_RE = re.compile(
    r"\bmeans?\b"
    r"|\bhow\s*\?"
    r"|\bwhy\s*\?"
    r"|\bwhat does .{1,40} mean\b"
    r"|\bwhat do .{1,40} mean\b"
    r"|\bi'?m confused\b"
    r"|\bi don'?t (get|understand)\b"
    r"|\bcan you explain\b"
    r"|\bi don'?t follow\b"
    r"|^\s*(how|why|what)\s*\??\s*$"
    r"|\bhow do (i|we|you)\b"
    r"|\bwhere (do|can|should) (i|we)\b"
    r"|\bwhat (should|can|do) (i|we) use\b"
    r"|\blike (a |an )?(array|list|dict|set|stack|queue|map|hash)\b"
    r"|\b(array|stack|queue|dict|set|map|hash) or (a |an )?(array|stack|queue|dict|set|map|hash)\b",
    re.IGNORECASE,
)


def is_clarification_request(text: str) -> bool:
    """Return True if the student is explicitly asking for a clarification."""
    return bool(_CLARIFICATION_RE.search(text)) if text else False


# ── Paradigm Trap Detection ───────────────────────────────────────────────────
# Detects when a student is stuck NOT because they lack understanding, but because
# they cannot imagine an alternative framing of the problem.
# Signals the mentor to REFRAME rather than repeat the same pressure point.

_PARADIGM_TRAP_RE = re.compile(
    r"\bno (other|another) way\b"
    r"|\bhave to (compute|calculate|simulate|construct|place|build|iterate|scan)\b"
    r"|\bonly (way|option|choice|approach|solution)\b"
    r"|\bcan'?t (think|see|imagine|find) (of |another|a different|any other|how else)\b"
    r"|\bdon'?t see (another|any other|a different|how else|any way)\b"
    r"|\bcan'?t avoid\b"
    r"|\bmust (go through|iterate|scan|check all|check every|compute|build)\b"
    r"|\bno (way to|choice but)\b"
    r"|\bhas? to be (computed|built|constructed|simulated|calculated)\b"
    r"|\blinear search is the only\b"
    r"|\bi don'?t see (another|a different|any other|how)\b",
    re.IGNORECASE,
)


# ── Technique Name Detection ──────────────────────────────────────────────────
# When a student independently names an algorithmic technique, it is a PARTIAL
# breakthrough — they have the label but not yet the structural understanding.
# The mentor must next guide toward WHY the technique is valid (invariant, monotonic
# property, structural enabling condition) before any implementation discussion.

_TECHNIQUE_MAP = {
    "binary search":        r"\bbinary[- ]?search\b",
    "two pointers":         r"\btwo[- ]?pointer(s)?\b",
    "sliding window":       r"\bsliding[- ]?window\b",
    "sorting":              r"\bsort(ing|ed)?\b",
    "hashmap":              r"\bhash[- ]?(map|table|set)\b|\bdict(ionary)?\b",
    "greedy":               r"\bgreedy\b",
    "dynamic programming":  r"\bdynamic[- ]?programming\b|\b(?<![a-z])dp(?![a-z])\b",
    "BFS":                  r"\bbfs\b|\bbreadth[- ]?first\b",
    "DFS":                  r"\bdfs\b|\bdepth[- ]?first\b",
    "heap":                 r"\bheap\b|\bpriority[- ]?queue\b",
    "prefix sum":           r"\bprefix[- ]?sum\b",
    "monotonic stack":      r"\bmonotonic[- ]?stack\b",
    "backtracking":         r"\bbacktrack(ing)?\b",
    "union-find":           r"\bunion[- ]?find\b|\bdisjoint[- ]?set\b",
    "divide and conquer":   r"\bdivide[- ]?and[- ]?conquer\b",
}

_TECHNIQUE_RES = {
    name: re.compile(pattern, re.IGNORECASE)
    for name, pattern in _TECHNIQUE_MAP.items()
}


def detect_named_technique(text: str) -> Optional[str]:
    """
    Return the first technique name found in the text, or None.
    Used to detect when a student independently names a pattern — signals that
    the mentor should guide toward WHY it works, not HOW to implement it.
    """
    if not text:
        return None
    for name, pattern in _TECHNIQUE_RES.items():
        if pattern.search(text):
            return name
    return None


# ── Hypothesis Detection ──────────────────────────────────────────────────────
# Detects when a student is offering a hypothesis, guess, or tentative idea.
# When this fires, the mentor MUST address the hypothesis before advancing.
# Ignoring a student's hypothesis and moving to the next planned question is
# one of the most common and damaging mentor failures.

_HYPOTHESIS_RE = re.compile(
    r"\bmaybe\b"
    r"|\bperhaps\b"
    r"|\bcould (?:we|it|this|that)\b"
    r"|\bwhat (?:if|about)\b"
    r"|\bwould (?:it|this|that) (?:work|help|be)\b"
    r"|\bi think\b"
    r"|\bi guess\b"
    r"|\bpossibly\b"
    r"|\bor (?:maybe|perhaps)\b"
    r"|\bsomething like\b"
    r"|\bkind of\b"
    r"|\bnot sure but\b"
    r"|\bwould .{1,20} work\b",
    re.IGNORECASE,
)


def is_hypothesis(text: str) -> bool:
    """Return True if the student is offering a tentative hypothesis or guess."""
    return bool(_HYPOTHESIS_RE.search(text)) if text else False


def is_paradigm_trapped(text: str) -> bool:
    """
    Return True if the student's reply signals they cannot imagine an alternative approach.
    These students need conceptual REFRAMING, not repeated pressure on the same idea.
    """
    return bool(_PARADIGM_TRAP_RE.search(text)) if text else False
