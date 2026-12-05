from fastapi import APIRouter, HTTPException
from app.graph.journal import _journal_path, LearningJournalEntry, load_journal

router = APIRouter()


@router.get("/journal/{student_id}")
def get_journal(student_id: str):
    """
    Returns the student's full learning journal — every captured entry in
    full detail (initial approach, misconception, successful hint,
    breakthrough, key insight, reflection), newest first.

    Unlike /progress, which returns rule-derived summary stats for charting,
    this endpoint returns the raw entries for a history/browsing view.
    """
    entries = load_journal(student_id)
    entries.sort(key=lambda e: e.timestamp, reverse=True)
    return {"entries": [e.model_dump() for e in entries], "total": len(entries)}


@router.get("/progress/{student_id}")
def get_progress(student_id: str):
    """
    Returns the student's confidence score trend and pattern breakdown
    derived from their learning journal JSONL.

    All data is rule-derived (confidence_score, final_pattern, timestamp) —
    no LLM inference happens here.
    """
    path = _journal_path(student_id)
    if not path.exists():
        return {"sessions": [], "pattern_counts": {}, "avg_confidence": None}

    sessions = []
    pattern_counts: dict[str, int] = {}

    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entry = LearningJournalEntry.model_validate_json(line)
        except Exception:
            continue

        sessions.append({
            "timestamp":       entry.timestamp,
            "problem_name":    entry.problem_name,
            "confidence_score": entry.confidence_score,
            "final_pattern":   entry.final_pattern,
            "category":        entry.category,
            "difficulty":      entry.difficulty,
        })

        if entry.final_pattern:
            pattern_counts[entry.final_pattern] = pattern_counts.get(entry.final_pattern, 0) + 1

    avg = round(sum(s["confidence_score"] for s in sessions) / len(sessions), 2) if sessions else None

    return {
        "sessions":       sessions,
        "pattern_counts": pattern_counts,
        "avg_confidence": avg,
        "total_sessions": len(sessions),
    }