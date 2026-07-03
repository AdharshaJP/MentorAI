# ─────────────────────────────────────────────────────────────────────────────
# Personal Learning Journal — Phase 6
#
# ── Core idea ─────────────────────────────────────────────────────────────────
# Instead of storing "what was said", store "what was learned".
# Every solved problem produces one LearningJournalEntry: a compact record of
# the student's initial thinking, the misconception they held, the hint that
# unlocked them, the breakthrough they reached, and the transferable insight.
#
# ── When an entry is created ──────────────────────────────────────────────────
# Only when understanding_level is "high" or "medium" (set by the reflect node).
# Unfinished sessions — where the student never resolved the key insight — do
# NOT produce journal entries. Incomplete understanding is not a learning event.
#
# ── Storage format ───────────────────────────────────────────────────────────
# One JSONL file per student under data/journal/<student_id>.jsonl.
# JSONL = one JSON object per line. Easy to tail, grep, and stream.
# No database required; trivially readable by the student.
#
# ── Retrieval ─────────────────────────────────────────────────────────────────
# retrieve_relevant_entries() returns the top N most relevant past entries for
# the current problem, ranked by: same misconception → same pattern → same category.
# Used by the mentor to connect current learning to past breakthroughs.
# ─────────────────────────────────────────────────────────────────────────────

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

logger = logging.getLogger("mentorai.journal")

# ── Storage paths ─────────────────────────────────────────────────────────────
_DATA_DIR    = Path(__file__).parent.parent.parent / "data"
_JOURNAL_DIR = _DATA_DIR / "journal"
_LOG_DIR     = Path(__file__).parent.parent.parent.parent / "logs" / "learning_journal"


def _journal_path(student_id: str) -> Path:
    safe = "".join(c for c in student_id if c.isalnum() or c in "-_")[:64] or "default"
    return _JOURNAL_DIR / f"{safe}.jsonl"


# ── Schema ────────────────────────────────────────────────────────────────────

class LearningJournalEntry(BaseModel):
    """
    One solved-problem learning event. Stores learning signals, not conversation.

    Fields are intentionally compact — the goal is signal density, not narrative.
    Each field answers a specific pedagogical question:
      initial_approach   → what did the student START believing?
      misconception      → what wrong belief blocked them?
      successful_hint    → what single nudge unlocked progress?
      breakthrough       → what concept did they arrive at?
      key_insight        → the "aha" stated in the student's own terms
      final_pattern      → the normalized technique/pattern name (e.g. "hashing")
      reflection         → transferable insight for future problems
      confidence_score   → 1–5; derived from understanding_level + hints needed
    """
    timestamp:        str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    problem_name:     str = ""
    category:         str = ""   # e.g. "arrays", "trees", "graphs", "dp"
    difficulty:       str = ""   # "easy" | "medium" | "hard" | "unknown"
    initial_approach: str = ""
    misconception:    str = ""
    successful_hint:  str = ""
    breakthrough:     str = ""
    key_insight:      str = ""
    final_pattern:    str = ""   # normalized: "hashing", "two_pointers", "binary_search", etc.
    reflection:       str = ""
    confidence_score: int = 3    # 1 (needed many hints) → 5 (independent discovery)


# ── Canonical pattern normalisation ──────────────────────────────────────────
# Maps LLM-generated pattern descriptions to normalized keys.
# Used in retrieval ranking and profile strength updates.

_PATTERN_KEYWORDS: dict[str, list[str]] = {
    "hashing":           ["hash", "lookup", "complement", "seen values", "store previous", "constant time check"],
    "two_pointers":      ["two pointer", "left right", "converge", "both ends", "shrink window"],
    "binary_search":     ["binary search", "eliminate half", "search space", "monoton", "feasibility"],
    "sliding_window":    ["sliding window", "expand shrink", "window size", "subarray sum"],
    "dynamic_programming": ["dp", "dynamic programming", "subproblem", "memoiz", "bottom up", "top down", "overlapping"],
    "recursion":         ["recursion", "recursive", "call stack", "base case", "backtrack"],
    "greedy":            ["greedy", "locally optimal", "always pick", "max gap", "priority"],
    "sorting":           ["sort", "ordered", "comparator", "merge sort", "quick sort"],
    "graphs":            ["graph", "bfs", "dfs", "adjacency", "visited", "path", "cycle"],
    "trees":             ["tree", "bst", "traversal", "inorder", "subtree", "ancestor"],
    "heap":              ["heap", "priority queue", "min heap", "max heap", "k largest"],
    "prefix_sum":        ["prefix sum", "cumulative", "range sum", "precompute"],
    "stack":             ["stack", "monotonic stack", "last in first out", "push pop"],
}


def normalize_pattern(text: str) -> str:
    """Return the canonical pattern key that best matches the text, or empty string."""
    if not text:
        return ""
    lower = text.lower()
    for key, keywords in _PATTERN_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return key
    return ""


# ── Canonical misconception categories ───────────────────────────────────────
# Used by record_misconception (learning_profile) AND journal matching.
# Fixes the fragmentation problem: LLM generates different sentences each
# session for the same underlying misconception; these keyword sets collapse
# them to a single canonical key.

MISCONCEPTION_CATEGORIES: dict[str, list[str]] = {
    "brute_force_blindness": [
        "every pair", "every possibility", "inner loop", "nested loop",
        "only way", "brute force", "check all", "compare every",
        "no other way", "have to iterate",
    ],
    "constant_lookup_gap": [
        "constant time", "eliminate the inner", "stored values",
        "complement lookup", "instant lookup", "store and check",
        "lookup in o(1)", "eliminate inner scan",
    ],
    "sorting_assumption": [
        "array has to be sorted", "sorted before", "must sort first",
        "needs to be sorted",
    ],
    "complexity_blindness": [
        "time complexity", "does not consider the ineffi", "high complexity",
        "not efficient", "does not consider efficiency", "hasn't considered",
        "scale with", "large input",
    ],
    "abstraction_gap": [
        "abstract", "connect code", "relate to", "cannot picture",
        "visualize", "call stack", "recursive calls", "path list changes",
    ],
    "search_space_blindness": [
        "search space", "eliminate half", "monoton", "cannot skip",
        "must check all", "feasibility", "answer space",
    ],
    "invariant_blindness": [
        "invariant", "property holds", "what stays true", "what stays constant",
    ],
}


def canonicalize_misconception(description: str) -> str:
    """
    Map a free-form LLM misconception description to a canonical category key.
    Returns the category key if matched, otherwise returns a truncated form
    of the original (capped at 60 chars) as a fallback.
    """
    if not description or description.lower() == "null":
        return ""
    lower = description.lower()
    for key, keywords in MISCONCEPTION_CATEGORIES.items():
        if any(kw in lower for kw in keywords):
            return key
    # Fallback: keep first 60 chars — at least prevents pure duplicates
    return description[:60].lower().strip()


# ── Persistence ───────────────────────────────────────────────────────────────

def save_journal_entry(entry: LearningJournalEntry, student_id: str) -> None:
    """Append one entry to the student's JSONL journal file."""
    _JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    path = _journal_path(student_id)
    with path.open("a", encoding="utf-8") as f:
        f.write(entry.model_dump_json() + "\n")
    logger.info(
        "JOURNAL ENTRY [%s] problem=%r misconception=%r breakthrough=%r pattern=%r",
        student_id, entry.problem_name, entry.misconception,
        entry.breakthrough, entry.final_pattern,
    )
    _write_debug_log(student_id, entry)


def load_journal(student_id: str) -> list[LearningJournalEntry]:
    """Load all journal entries for a student. Returns [] on missing/corrupt."""
    path = _journal_path(student_id)
    if not path.exists():
        return []
    entries = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(LearningJournalEntry.model_validate_json(line))
        except Exception:
            pass
    return entries


# ── Retrieval ─────────────────────────────────────────────────────────────────

def retrieve_relevant_entries(
    student_id: str,
    current_misconception: str,
    current_pattern: str,
    current_category: str,
    limit: int = 3,
) -> list[LearningJournalEntry]:
    """
    Return up to `limit` past journal entries most relevant to the current problem.

    Ranking priority (first match wins the score):
      3 pts — same canonical misconception
      2 pts — same final pattern
      1 pt  — same problem category

    Only entries with a breakthrough (i.e. the student reached an insight)
    are returned — stub entries from partial sessions are excluded.

    Used by the mentor to surface: "Previously, you discovered X on a similar
    problem — does that idea apply here?"
    """
    entries = load_journal(student_id)
    if not entries:
        return []

    canon_misc    = canonicalize_misconception(current_misconception)
    canon_pattern = normalize_pattern(current_pattern)

    scored: list[tuple[int, LearningJournalEntry]] = []
    for e in entries:
        if not e.breakthrough:
            continue
        score = 0
        if canon_misc and canonicalize_misconception(e.misconception) == canon_misc:
            score += 3
        if canon_pattern and normalize_pattern(e.final_pattern) == canon_pattern:
            score += 2
        if current_category and e.category.lower() == current_category.lower():
            score += 1
        if score > 0:
            scored.append((score, e))

    scored.sort(key=lambda x: -x[0])
    return [e for _, e in scored[:limit]]


def format_journal_context(entries: list[LearningJournalEntry]) -> str:
    """
    Format retrieved journal entries as a prompt-injectable context block.
    Mentor uses this to reference past breakthroughs naturally.
    """
    if not entries:
        return ""
    lines = ["━━ RELEVANT PAST BREAKTHROUGHS (from student's journal) ━━"]
    for e in entries:
        lines.append(f"Problem: {e.problem_name}")
        if e.misconception:
            lines.append(f"  Initial misconception: {e.misconception}")
        if e.breakthrough:
            lines.append(f"  Breakthrough: {e.breakthrough}")
        if e.reflection:
            lines.append(f"  Transferable insight: {e.reflection}")
        lines.append("")
    lines.append(
        "Use these naturally if relevant: 'Previously, you discovered that [breakthrough] "
        "on [problem] — does a similar idea apply here?' Never force the connection."
    )
    return "\n".join(lines)


# ── Confidence score derivation ───────────────────────────────────────────────

def derive_confidence_score(
    understanding_level: str,
    hints_given: int,
    discoveries: list[str],
) -> int:
    """
    1 = needed many hints, low understanding
    5 = independent discovery, high understanding
    """
    base = {"high": 4, "medium": 3, "low": 2}.get(understanding_level, 2)
    if discoveries:
        base = min(5, base + 1)
    if hints_given >= 4:
        base = max(1, base - 1)
    elif hints_given == 0:
        base = min(5, base + 1)
    return base


# ── Debug trace logging ───────────────────────────────────────────────────────

def _write_debug_log(student_id: str, entry: LearningJournalEntry) -> None:
    try:
        _LOG_DIR.mkdir(parents=True, exist_ok=True)
        safe = "".join(c for c in student_id if c.isalnum() or c in "-_")[:64] or "default"
        log_path = _LOG_DIR / f"{safe}.jsonl"
        record = {
            "timestamp":       entry.timestamp,
            "journal_created": True,
            "problem":         entry.problem_name,
            "misconception":   entry.misconception,
            "breakthrough":    entry.breakthrough,
            "pattern":         entry.final_pattern,
            "confidence":      entry.confidence_score,
        }
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as exc:
        logger.warning("Failed to write journal debug log: %s", exc)