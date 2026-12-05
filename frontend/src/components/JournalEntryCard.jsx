// JournalEntryCard — Phase 6: Personal Learning Journal
//
// Shown at the end of a session when the mentor captured a learning event.
// Renders only when journal_entry.created === true in the API response.
//
// Design intent:
//   • Celebratory but quiet — a milestone, not a trophy
//   • Shows only the signal fields: breakthrough, pattern, reflection
//   • Confidence dots give the student a sense of how solidly they grasped it
//   • Dismissible so it doesn't block the conversation

import { useState } from "react";

const CONFIDENCE_LABELS = ["", "Needed lots of help", "Some hints needed", "Good progress", "Strong grasp", "Independent discovery"];

function ConfidenceDots({ score }) {
  return (
    <div className="flex items-center gap-1.5">
      {[1, 2, 3, 4, 5].map((n) => (
        <span
          key={n}
          className={`w-2 h-2 rounded-full transition-colors ${
            n <= score ? "bg-emerald-400" : "bg-gray-700"
          }`}
        />
      ))}
      <span className="text-xs text-gray-500 ml-1">
        {CONFIDENCE_LABELS[score] ?? ""}
      </span>
    </div>
  );
}

function Row({ label, value }) {
  if (!value) return null;
  return (
    <div className="flex flex-col gap-0.5">
      <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
        {label}
      </span>
      <p className="text-sm text-gray-200 leading-snug">{value}</p>
    </div>
  );
}

export default function JournalEntryCard({ entry }) {
  const [dismissed, setDismissed] = useState(false);

  if (!entry?.created || dismissed) return null;

  const { problem_name, breakthrough, final_pattern, reflection, confidence_score } = entry;

  return (
    <div className="
      rounded-2xl border border-emerald-500/30 bg-emerald-500/10 backdrop-blur-sm
      px-4 py-4 flex flex-col gap-3
      animate-fade-in-up
    ">
      {/* Header */}
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-base">📓</span>
          <span className="text-xs font-bold uppercase tracking-wider text-emerald-400">
            Learning Captured
          </span>
        </div>
        <button
          onClick={() => setDismissed(true)}
          aria-label="Dismiss journal entry"
          className="text-xs text-emerald-800 hover:text-emerald-400 transition-colors leading-none mt-0.5"
        >
          ✕
        </button>
      </div>

      {/* Problem name */}
      {problem_name && (
        <p className="text-sm font-semibold text-emerald-100">{problem_name}</p>
      )}

      {/* Core signals */}
      <div className="flex flex-col gap-2.5 border-t border-emerald-900 pt-3">
        <Row label="Breakthrough"       value={breakthrough} />
        <Row label="Pattern learned"    value={final_pattern?.replace(/_/g, " ")} />
        <Row label="Transferable insight" value={reflection} />
      </div>

      {/* Confidence score */}
      {confidence_score > 0 && (
        <div className="border-t border-emerald-900 pt-2.5">
          <span className="text-xs text-gray-500 block mb-1.5">Confidence</span>
          <ConfidenceDots score={confidence_score} />
        </div>
      )}

      {/* Footer note */}
      <p className="text-xs text-emerald-800/70 mt-0.5">
        Saved to your learning journal · MentorAI will reference this on similar problems
      </p>
    </div>
  );
}