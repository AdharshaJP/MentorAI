// NotebookJournalView — the "Learning Journal" nav tab.
//
// Deliberately breaks from the rest of the app's dark glass theme: light
// cream paper, ruled lines, warm ink, a handwriting accent font for
// headings. Combines what used to be two separate dark-themed panels
// (ProgressPanel, JournalHistoryPanel) into one notebook-styled view.
//
// `refreshKey` is bumped by the parent whenever a session completes, so
// this view refetches fresh data without the student needing to reload.

import { useEffect, useState } from "react";

const CONFIDENCE_LABELS = ["", "Needed lots of help", "Some hints needed", "Good progress", "Strong grasp", "Independent discovery"];
const CONFIDENCE_INK    = ["", "text-rose-400", "text-amber-400", "text-yellow-400", "text-lime-400", "text-emerald-400"];
const CONFIDENCE_FILL   = ["", "bg-rose-400", "bg-amber-400", "bg-yellow-400", "bg-lime-500", "bg-emerald-500"];

function ConfidenceDots({ score }) {
  return (
    <div className="flex items-center gap-1">
      {[1, 2, 3, 4, 5].map((n) => (
        <span
          key={n}
          className={`w-2 h-2 rounded-full ${n <= score ? CONFIDENCE_FILL[score] : "bg-paper-300"}`}
        />
      ))}
    </div>
  );
}

function formatDate(iso) {
  try {
    return new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  } catch {
    return iso;
  }
}

function TrendBar({ session, index }) {
  const score = session.confidence_score ?? 0;
  const heightPct = (score / 5) * 100;
  const label = session.problem_name || `Session ${index + 1}`;
  return (
    <div className="flex flex-col items-center gap-1 group relative" style={{ minWidth: "26px" }}>
      <div className="absolute bottom-full mb-2 left-1/2 -translate-x-1/2 hidden group-hover:flex flex-col items-center z-10 pointer-events-none">
        <div className="bg-black/90 text-paper-ink rounded px-2 py-1.5 text-xs whitespace-nowrap shadow-lg font-sans border border-paper-300">
          <p className="font-semibold truncate max-w-[160px]">{label}</p>
          {session.final_pattern && <p className="text-paper-ink-soft">{session.final_pattern.replace(/_/g, " ")}</p>}
        </div>
      </div>
      <div className="w-4 bg-paper-200 rounded-sm overflow-hidden border border-paper-300" style={{ height: "44px" }}>
        <div className={`w-full rounded-sm ${CONFIDENCE_FILL[score]}`} style={{ height: `${heightPct}%`, marginTop: `${100 - heightPct}%` }} />
      </div>
      <span className={`text-xs font-bold font-sans ${CONFIDENCE_INK[score]}`}>{score}</span>
    </div>
  );
}

function PatternBadge({ pattern, count }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-full bg-paper-200/70 border border-paper-300 text-paper-ink-soft font-sans">
      {pattern.replace(/_/g, " ")}
      <span className="font-mono text-paper-ink/60">×{count}</span>
    </span>
  );
}

function JournalField({ label, value }) {
  if (!value) return null;
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-[10px] font-semibold uppercase tracking-wide text-paper-ink-soft font-sans">{label}</span>
      <p className="text-sm text-paper-ink font-serif leading-snug">{value}</p>
    </div>
  );
}

function JournalPage({ entry }) {
  const [open, setOpen] = useState(false);
  const score = entry.confidence_score || 0;

  return (
    <div
      className="rounded-lg border border-paper-300 bg-paper-50 shadow-sm shadow-paper-300/40 overflow-hidden"
      style={{
        backgroundImage:
          "repeating-linear-gradient(to bottom, transparent, transparent 27px, rgba(236,226,204,0.14) 28px)",
      }}
    >
      <button onClick={() => setOpen((v) => !v)} className="w-full flex items-center justify-between gap-3 px-4 py-3 text-left hover:bg-paper-100/60 transition-colors">
        <div className="min-w-0">
          <p className="font-hand text-xl text-paper-ink leading-none truncate">{entry.problem_name || "Untitled problem"}</p>
          <p className="text-[11px] text-paper-ink-soft font-sans mt-0.5">
            {formatDate(entry.timestamp)}
            {entry.final_pattern && ` · ${entry.final_pattern.replace(/_/g, " ")}`}
          </p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <ConfidenceDots score={score} />
          <span className="text-paper-ink-soft text-xs font-sans">{open ? "▲" : "▼"}</span>
        </div>
      </button>

      {open && (
        <div className="px-4 pb-4 pt-1 flex flex-col gap-3 border-t border-paper-300/70 animate-fade-in-up">
          <JournalField label="Initial approach" value={entry.initial_approach} />
          <JournalField label="Misconception" value={entry.misconception} />
          <JournalField label="Successful hint" value={entry.successful_hint} />
          <JournalField label="Breakthrough" value={entry.breakthrough} />
          <JournalField label="Key insight" value={entry.key_insight} />
          <JournalField label="Transferable insight" value={entry.reflection} />
        </div>
      )}
    </div>
  );
}

export default function NotebookJournalView({ studentId, refreshKey }) {
  const [progress, setProgress] = useState(null);
  const [entries,  setEntries]  = useState(null);
  const [loading,  setLoading]  = useState(false);
  const [error,    setError]    = useState(null);

  useEffect(() => {
    if (!studentId) return;
    setLoading(true);
    setError(null);
    Promise.all([
      fetch(`/api/progress/${encodeURIComponent(studentId)}`).then((r) => r.json()),
      fetch(`/api/journal/${encodeURIComponent(studentId)}`).then((r) => r.json()),
    ])
      .then(([progressData, journalData]) => {
        setProgress(progressData);
        setEntries(journalData.entries ?? []);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [studentId, refreshKey]);

  return (
    <div
      className="min-h-[70vh] rounded-2xl bg-paper-100 border border-paper-300 shadow-inner px-6 py-6 sm:px-10 sm:py-8"
      style={{
        backgroundImage:
          "repeating-linear-gradient(to bottom, transparent, transparent 31px, rgba(236,226,204,0.07) 32px)",
      }}
    >
      <div className="flex items-baseline gap-3 mb-6 border-b-2 border-paper-line pb-3">
        <span className="text-2xl">📓</span>
        <h1 className="font-hand text-4xl text-paper-ink leading-none">My Learning Journal</h1>
        {progress?.total_sessions > 0 && (
          <span className="text-paper-ink-soft text-sm font-sans ml-auto">
            {progress.total_sessions} session{progress.total_sessions !== 1 ? "s" : ""} · avg {progress.avg_confidence}/5
          </span>
        )}
      </div>

      {loading && <p className="text-paper-ink-soft font-sans text-sm animate-pulse">Turning the pages…</p>}
      {error && <p className="text-rose-700 font-sans text-sm">Could not load your journal: {error}</p>}

      {!loading && !error && (!entries || entries.length === 0) && (
        <div className="text-center py-16">
          <p className="text-5xl mb-3">✏️</p>
          <p className="font-hand text-2xl text-paper-ink-soft">Nothing written yet.</p>
          <p className="text-sm text-paper-ink-soft font-sans mt-1">
            Finish a mentoring session and your first entry will appear here.
          </p>
        </div>
      )}

      {!loading && progress?.sessions?.length > 0 && (
        <div className="mb-8">
          <h2 className="font-hand text-2xl text-paper-ink mb-3">Progress so far</h2>
          <div className="rounded-lg border border-paper-300 bg-paper-50 px-4 py-4">
            <div className="flex items-end gap-1.5 flex-wrap mb-1">
              {progress.sessions.map((s, i) => <TrendBar key={i} session={s} index={i} />)}
            </div>
            <div className="flex justify-between">
              <span className="text-xs text-paper-ink-soft/70 font-sans">earliest</span>
              <span className="text-xs text-paper-ink-soft/70 font-sans">latest</span>
            </div>
            {Object.keys(progress.pattern_counts || {}).length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-4 pt-3 border-t border-paper-300/70">
                {Object.entries(progress.pattern_counts)
                  .sort((a, b) => b[1] - a[1])
                  .map(([pattern, count]) => <PatternBadge key={pattern} pattern={pattern} count={count} />)}
              </div>
            )}
          </div>
        </div>
      )}

      {!loading && entries?.length > 0 && (
        <div>
          <h2 className="font-hand text-2xl text-paper-ink mb-3">Entries</h2>
          <div className="flex flex-col gap-3">
            {entries.map((entry, i) => <JournalPage key={`${entry.timestamp}-${i}`} entry={entry} />)}
          </div>
        </div>
      )}
    </div>
  );
}
