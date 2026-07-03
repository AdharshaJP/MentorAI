# ─────────────────────────────────────────────────────────────────────────────
# Adaptive Visualization Assistant — Phase 5B
#
# ── Design philosophy ─────────────────────────────────────────────────────────
# Visualization is a SECONDARY learning aid, not a replacement for mentoring.
# It activates only when the student has a Visualization Gap — they understand
# the explanation but cannot form a mental model of the process.
#
# Escalation order (never skip):
#   1. Socratic question
#   2. Hint
#   3. Stronger hint / escalation
#   4. Visualization recommendation  ← this module
#
# ── Detection strategy ────────────────────────────────────────────────────────
# Two-track detection:
#   EXPLICIT: student explicitly says they cannot visualize something
#   IMPLICIT: same concept bottleneck persists after multiple interventions
#
# The implicit track uses Python state checks — no LLM call needed.
# The explicit track uses keyword matching against the student's reply.
# ─────────────────────────────────────────────────────────────────────────────

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

logger = logging.getLogger("mentorai.visualization")

# ── Log directory ─────────────────────────────────────────────────────────────
_LOG_DIR = Path(__file__).parent.parent.parent.parent / "logs" / "visualization_traces"


# ── Resource catalog ──────────────────────────────────────────────────────────
# Each entry has:
#   title     — shown to the student in the UI card
#   type      — always "visualization" for now; extensible to "video", "article"
#   url       — canonical public visualizer URL
#   keywords  — concept-graph node substrings that map to this topic
#
# URL policy: all URLs are well-known, stable, public educational tools.
# Never generate or guess URLs — only curated entries appear here.

CATALOG: dict[str, dict] = {
    "binary_search": {
        "title": "Binary Search Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/bst",
        "keywords": [
            "binary_search", "search_space", "eliminate_half",
            "monoton", "left_right_pointer", "mid_pointer",
            "answer_space", "feasibility_check",
        ],
    },
    "two_pointers": {
        "title": "Two Pointer Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/sorting",
        "keywords": [
            "two_pointer", "left_pointer", "right_pointer",
            "pointer_move", "shrink", "expand", "converge",
            "sliding_window", "window_expand", "window_shrink",
        ],
    },
    "trees": {
        "title": "Tree Traversal Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/bst",
        "keywords": [
            "tree", "bst", "traversal", "inorder", "preorder",
            "postorder", "dfs_tree", "left_child", "right_child",
            "height", "depth", "ancestor", "subtree",
        ],
    },
    "recursion": {
        "title": "Recursion Execution Visualizer",
        "type":  "visualization",
        "url":   "https://pythontutor.com/",
        "keywords": [
            "recursion", "recursive", "call_stack", "base_case",
            "stack_frame", "backtrack", "memoization", "overlapping_subproblem",
        ],
    },
    "graphs": {
        "title": "Graph Traversal Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/dfsbfs",
        "keywords": [
            "graph", "bfs", "dfs", "adjacency", "visited",
            "shortest_path", "connected_component", "cycle",
            "node", "edge", "neighbor",
        ],
    },
    "dynamic_programming": {
        "title": "DP State Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/dp",
        "keywords": [
            "dynamic_programming", "dp_table", "dp_state", "subproblem",
            "memoize", "bottom_up", "top_down", "knapsack", "lcs",
            "overlapping", "optimal_substructure",
        ],
    },
    "sorting": {
        "title": "Sorting Algorithm Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/sorting",
        "keywords": [
            "sort", "merge_sort", "quick_sort", "bubble_sort",
            "insertion_sort", "comparator", "partition",
        ],
    },
    "linked_list": {
        "title": "Linked List Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/list",
        "keywords": [
            "linked_list", "slow_pointer", "fast_pointer",
            "next_pointer", "node_pointer", "prev_node", "cycle_detection",
        ],
    },
    "heap": {
        "title": "Heap / Priority Queue Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/heap",
        "keywords": [
            "heap", "priority_queue", "min_heap", "max_heap",
            "heapify", "sift_up", "sift_down", "k_largest", "k_smallest",
        ],
    },
    "hashing": {
        "title": "Hash Table Visualizer",
        "type":  "visualization",
        "url":   "https://visualgo.net/en/hashtable",
        "keywords": [
            "hash", "hashmap", "hash_table", "collision",
            "complement_lookup", "lookup_can_be_constant",
            "store_seen", "seen_values", "constant_lookup",
        ],
    },
}


# ── Explicit visualization signal phrases ─────────────────────────────────────
# Matched against the student's latest reply.
# Ordered from most specific to least specific.

_EXPLICIT_SIGNALS: list[str] = [
    r"\bcan'?t\s+visuali[sz]",
    r"\bcannot\s+visuali[sz]",
    r"\bcan'?t\s+picture",
    r"\bcannot\s+picture",
    r"\bcan'?t\s+(see|understand)\s+(what'?s|how)\s+(happening|it\s+works|they\s+move)",
    r"\bdon'?t\s+(see|understand)\s+what'?s\s+happening",
    r"\bdon'?t\s+(understand|get)\s+how\s+the\s+(pointer|index|window|search|array|stack|queue|tree|graph)",
    r"\b(pointer|index|window|boundary|left|right)\s+(move|advance|shift|update)s?\s+(confus|unclear|hard|difficult|strange)",
    r"\brecursion\s+(is|feels)\s+(confus|hard|unclear|strange|weird)",
    r"\bsearch\s+space\s+(doesn'?t|does\s+not)\s+make\s+sense",
    r"\b(i\s+understand|understand)\s+the\s+(code|explanation|logic|hint)\s+but\s+(not|can'?t|cannot)\s+",
    r"\bcan'?t\s+(mentally\s+)?(model|follow|trace|track)",
    r"\bhard\s+to\s+(follow|trace|track|visuali[sz])",
    r"\bneed\s+(a\s+)?(visual|diagram|picture|animation)",
    r"\b(show|draw)\s+(me\s+)?(how|what|it)",
]
_EXPLICIT_RE = re.compile("|".join(_EXPLICIT_SIGNALS), re.IGNORECASE)


# ── Implicit trigger thresholds ───────────────────────────────────────────────
# These are Python state checks — zero LLM cost.
# Triggered when the student is stuck despite multiple interventions.

# Number of stuck turns after which visualization is offered
_IMPLICIT_STUCK_THRESHOLD = 3
# Minimum number of hints that must have been given before implicit trigger
_IMPLICIT_HINT_THRESHOLD  = 2


# ── Topic inference ───────────────────────────────────────────────────────────

def _topic_from_keywords(text: str) -> Optional[str]:
    """
    Match a free-form text string against catalog keywords.
    Returns the catalog key of the best match, or None.

    Uses normalized token overlap: the topic whose keywords most densely
    match the input wins. Ties broken by catalog order.
    """
    if not text:
        return None
    normalized = re.sub(r"[^a-z0-9_\s]", " ", text.lower())
    tokens = set(normalized.split())

    best_topic: Optional[str] = None
    best_score = 0
    for topic, entry in CATALOG.items():
        score = sum(
            1 for kw in entry["keywords"]
            if kw in normalized or kw.replace("_", " ") in normalized
            or any(kw.split("_")[0] in t for t in tokens)
        )
        if score > best_score:
            best_score = score
            best_topic = topic

    return best_topic if best_score > 0 else None


def _topic_from_concept_graph(concept_graph_json: str) -> Optional[str]:
    """
    Infer visualization topic from unresolved concept graph nodes.
    Returns the topic matching the most unresolved nodes.
    """
    try:
        graph: dict = json.loads(concept_graph_json) if concept_graph_json else {}
    except Exception:
        return None

    unresolved = [k for k, v in graph.items() if not v]
    if not unresolved:
        return None

    combined = " ".join(unresolved)
    return _topic_from_keywords(combined)


# ── Public API ────────────────────────────────────────────────────────────────

class VisualizationResult:
    """
    Immutable result of visualization detection for a single mentor turn.

    Attributes:
        show             — True if a visualization should be shown to the student
        topic            — catalog key (e.g. "binary_search"); empty string if show=False
        title            — human-readable title from catalog; empty string if show=False
        url              — resource URL; empty string if show=False
        reason           — one-sentence explanation for why this was triggered
        trigger_type     — "explicit" | "implicit" | "none"
        confidence       — 0–100 integer; >70 = high confidence
    """
    __slots__ = ("show", "topic", "title", "url", "reason", "trigger_type", "confidence")

    def __init__(
        self,
        show: bool,
        topic: str = "",
        title: str = "",
        url: str = "",
        reason: str = "",
        trigger_type: str = "none",
        confidence: int = 0,
    ):
        self.show         = show
        self.topic        = topic
        self.title        = title
        self.url          = url
        self.reason       = reason
        self.trigger_type = trigger_type
        self.confidence   = confidence

    def to_dict(self) -> dict:
        return {
            "show":         self.show,
            "topic":        self.topic,
            "title":        self.title,
            "url":          self.url,
            "reason":       self.reason,
            "trigger_type": self.trigger_type,
            "confidence":   self.confidence,
        }


_NO_VIZ = VisualizationResult(show=False)


def detect_visualization_need(
    student_reply: str,
    stuck_turn_count: int,
    hint_history: list[str],
    concept_graph_json: str,
    current_unresolved_concept: str,
    action_history: list[str],
) -> VisualizationResult:
    """
    Determine whether a visualization recommendation is warranted.

    Priority:
      1. Explicit: student directly expresses inability to visualize
      2. Implicit: same bottleneck after >= _IMPLICIT_STUCK_THRESHOLD stuck turns
                   AND >= _IMPLICIT_HINT_THRESHOLD hints have been given

    Returns _NO_VIZ (show=False) if neither condition is met.

    Design note: this function is pure Python — no LLM call. All signal
    detection uses regex and state counters so it is instantaneous and
    deterministic. The thresholds are calibrated to enforce the escalation
    order: question → hint → escalation → visualization.
    """
    hints_given = len(hint_history)

    # ── Track 1: Explicit signal ───────────────────────────────────────────────
    if student_reply and _EXPLICIT_RE.search(student_reply):
        # Find best topic from: reply text → concept graph → unresolved concept
        topic = (
            _topic_from_keywords(student_reply)
            or _topic_from_concept_graph(concept_graph_json)
            or _topic_from_keywords(current_unresolved_concept)
        )
        if topic and topic in CATALOG:
            entry = CATALOG[topic]
            return VisualizationResult(
                show=True,
                topic=topic,
                title=entry["title"],
                url=entry["url"],
                reason=f"Student expressed difficulty visualizing this concept.",
                trigger_type="explicit",
                confidence=90,
            )
        # Explicit signal but no matching topic — still fire with lower confidence
        # using best-effort generic resource
        fallback_topic = _topic_from_concept_graph(concept_graph_json) or "binary_search"
        entry = CATALOG.get(fallback_topic, CATALOG["binary_search"])
        return VisualizationResult(
            show=True,
            topic=fallback_topic,
            title=entry["title"],
            url=entry["url"],
            reason="Student expressed difficulty visualizing the concept.",
            trigger_type="explicit",
            confidence=70,
        )

    # ── Track 2: Implicit signal ───────────────────────────────────────────────
    # Require BOTH enough stuck turns AND enough prior hints.
    # This enforces: questions → hints → escalation → visualization.
    escalations_given = sum(1 for a in action_history if a == "ESCALATE_HINT")
    if (
        stuck_turn_count >= _IMPLICIT_STUCK_THRESHOLD
        and hints_given >= _IMPLICIT_HINT_THRESHOLD
        and escalations_given >= 1
    ):
        topic = (
            _topic_from_keywords(current_unresolved_concept)
            or _topic_from_concept_graph(concept_graph_json)
        )
        if topic and topic in CATALOG:
            entry = CATALOG[topic]
            return VisualizationResult(
                show=True,
                topic=topic,
                title=entry["title"],
                url=entry["url"],
                reason=(
                    f"Student has been stuck on this concept for {stuck_turn_count} turns "
                    f"despite {hints_given} hints — a visual aid may help bridge the gap."
                ),
                trigger_type="implicit",
                confidence=75,
            )

    return _NO_VIZ


# ── Trace logging ─────────────────────────────────────────────────────────────

def log_visualization_trace(
    student_id: str,
    result: VisualizationResult,
    student_reply: str,
    concept: str,
) -> None:
    """
    Append a JSON trace entry to logs/visualization_traces/<student_id>.jsonl.
    One JSON object per line (JSONL format) — easy to tail and grep.
    """
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(c for c in student_id if c.isalnum() or c in "-_")[:64] or "default"
        log_path = _LOG_DIR / f"{safe_id}.jsonl"

        entry = {
            "timestamp":              datetime.now(timezone.utc).isoformat(),
            "visualization_detected": result.show,
            "topic":                  result.topic,
            "reason":                 result.reason,
            "trigger_type":           result.trigger_type,
            "confidence":             result.confidence,
            "student_reply_excerpt":  (student_reply or "")[:120],
            "active_concept":         concept,
        }
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception as exc:
        logger.warning("Failed to write visualization trace: %s", exc)
