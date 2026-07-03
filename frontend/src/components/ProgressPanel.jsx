// ProgressPanel — shows confidence score trend and pattern breakdown
// Data comes from GET /api/progress/:studentId (rule-derived, not LLM)
// Fetched once on mount and whenever studentId changes.

import { useEffect, useState } from "react";

const CONFIDENCE_LABELS = ["", "Lots of help", "Some hints", "Good progress", "Strong grasp", "Independent"];
const CONFIDENCE_COLORS = ["", "bg-red-500", "bg-orange-500", "bg-yellow-500", "bg-lime-500", "bg-emerald-500"];
const CONFIDENCE_TEXT   = ["", "text-red-400", "text-orange-400", "text-yellow-400", "text-lime-400", "text-emerald-400"];

function ScoreDot({ score, active }) {
  return (
    <span className={`w-2 h-2 rounded-full ${active ? CONFIDENCE_COLORS[score] : "bg-gray-700"}`} />
  );
}

function TrendBar({ session, index }) {
  const score = session.confidence_score ?? 0;
  const heightPct = (score / 5) * 100;
  const label = session.problem_name || `Session ${index + 1}`;
  return (
    <div className="flex flex-col items-center gap-1 group relative" style={{ minWidth: "28px" }}>
      {/* Tooltip */}
      <div className="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 hidden group-hover:flex
        flex-col items-center z-10 pointer-events-none">
        <div className="bg-gray-800 border border-gray-600 rounded px-2 py-1.5 text-xs whitespace-nowrap shadow-lg">
          <p className="font-semibold text-gray-200 truncate max-w-[160px]">{label}</p>
          {session.final_pattern && (
            <p className="text-gray-400">{session.final_pattern.replace(/_/g, " ")}</p>
          )}
          <p className={`font-medium ${CONFIDENCE_TEXT[score]}`}>
            {CONFIDENCE_LABELS[score]}
          </p>
        </div>
        <span className="border-4 border-transparent border-t-gray-600" />
      </div>
      {/* Bar */}
      <div className="w-5 bg-gray-700 rounded-sm overflow-hidden" style={{ height: "48px" }}>
        <div
          className={`w-full rounded-sm transition-all duration-500 ${CONFIDENCE_COLORS[score]}`}
          style={{ height: `${heightPct}%`, marginTop: `${100 - heightPct}%` }}
        />
      </div>
      {/* Score label */}
      <span className={`text-xs font-bold ${CONFIDENCE_TEXT[score]}`}>{score}</span>
    </div>
  );
}

function PatternBadge({ pattern, count }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full
      bg-violet-900/40 border border-violet-700 text-violet-300">
      {pattern.replace(/_/g, " ")}
      <span className="text-violet-500 font-mono">×{count}</span>
    </span>
  );
}

export default function ProgressPanel({ studentId }) {
  const [data,    setData]    = useState(null);
  const [loading, setLoading] = useState(false);
  const [error,   setError]   = useState(null);

  useEffect(() => {
    if (!studentId) return;
    setLoading(true);
    setError(null);
    fetch(`/api/progress/${encodeURIComponent(studentId)}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [studentId]);

  if (loading) return (
    <div className="rounded-xl border border-gray-700 bg-gray-800/40 px-4 py-3">
      <p className="text-xs text-gray-500 animate-pulse">Loading progress…</p>
    </div>
  );

  if (error) return (
    <div className="rounded-xl border border-red-900 bg-red-950/20 px-4 py-3">
      <p className="text-xs text-red-400">Could not load progress: {error}</p>
    </div>
  );

  if (!data || data.total_sessions === 0) return (
    <div className="rounded-xl border border-gray-700 bg-gray-800/40 px-4 py-4">
      <h3 className="text-xs font-bold uppercase tracking-widest text-gray-400 mb-2">
        Progress
      </h3>
      <p className="text-xs text-gray-600">No completed sessions yet. Finish a problem to see your trend.</p>
    </div>
  );

  const { sessions, pattern_counts, avg_confidence, total_sessions } = data;

  // Trend direction — compare first half avg to second half avg
  const mid = Math.floor(sessions.length / 2);
  const firstHalf  = sessions.slice(0, mid || 1).map(s => s.confidence_score);
  const secondHalf = sessions.slice(mid).map(s => s.confidence_score);
  const avg1 = firstHalf.reduce((a, b) => a + b, 0) / firstHalf.length;
  const avg2 = secondHalf.reduce((a, b) => a + b, 0) / secondHalf.length;
  const trend = sessions.length >= 3
    ? (avg2 - avg1 > 0.3 ? "↑ improving" : avg2 - avg1 < -0.3 ? "↓ declining" : "→ steady")
    : null;

  const sortedPatterns = Object.entries(pattern_counts).sort((a, b) => b[1] - a[1]);

  return (
    <div className="rounded-xl border border-gray-700 bg-gray-800/40 px-4 py-4 flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h3 className="text-xs font-bold uppercase tracking-widest text-gray-400">Progress</h3>
        <div className="flex items-center gap-3">
          {trend && (
            <span className={`text-xs font-medium ${
              trend.startsWith("↑") ? "text-emerald-400" :
              trend.startsWith("↓") ? "text-red-400" : "text-gray-400"
            }`}>{trend}</span>
          )}
          <span className="text-xs text-gray-500">
            avg <span className={`font-bold ${CONFIDENCE_TEXT[Math.round(avg_confidence)]}`}>
              {avg_confidence}
            </span> / 5
          </span>
          <span className="text-xs text-gray-600">{total_sessions} session{total_sessions !== 1 ? "s" : ""}</span>
        </div>
      </div>

      {/* Confidence bar chart */}
      <div>
        <p className="text-xs text-gray-500 mb-2">Confidence per session</p>
        <div className="flex items-end gap-1.5 flex-wrap">
          {sessions.map((s, i) => (
            <TrendBar key={i} session={s} index={i} />
          ))}
        </div>
        <div className="flex justify-between mt-1">
          <span className="text-xs text-gray-700">earliest</span>
          <span className="text-xs text-gray-700">latest</span>
        </div>
      </div>

      {/* Pattern breakdown */}
      {sortedPatterns.length > 0 && (
        <div>
          <p className="text-xs text-gray-500 mb-2">Patterns practiced</p>
          <div className="flex flex-wrap gap-1.5">
            {sortedPatterns.map(([pattern, count]) => (
              <PatternBadge key={pattern} pattern={pattern} count={count} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}