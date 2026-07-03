// VisualizationCard — Phase 5B: Adaptive Visualization Assistant
//
// Renders only when visualization_recommendation.show === true.
// Appears below the last mentor message as a secondary learning aid.
// The mentor remains the primary teacher; this card augments, not replaces.
//
// Design rules:
//   • Distinct visual identity (teal/cyan) — visually separated from mentor cards
//   • One-click link to the external visualizer (opens in new tab)
//   • Shows WHY the recommendation was made (the "reason" field)
//   • Dismissible so the student can focus on the conversation

import { useState } from "react";

export default function VisualizationCard({ recommendation }) {
  const [dismissed, setDismissed] = useState(false);

  // Only render when the backend says to show, and user hasn't dismissed
  if (!recommendation?.show || dismissed) return null;

  const { title, url, reason } = recommendation;

  return (
    <div className="
      rounded-xl border border-cyan-700 bg-cyan-950/30
      px-4 py-3.5 flex flex-col gap-2.5
      animate-in fade-in duration-300
    ">
      {/* Header row */}
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <span className="text-base shrink-0">🎬</span>
          <span className="text-xs font-bold uppercase tracking-wider text-cyan-400">
            Visualization Recommended
          </span>
        </div>
        <button
          onClick={() => setDismissed(true)}
          aria-label="Dismiss visualization recommendation"
          className="
            shrink-0 text-xs text-cyan-700 hover:text-cyan-400
            transition-colors duration-150 leading-none mt-0.5
          "
        >
          ✕
        </button>
      </div>

      {/* Resource title */}
      <p className="text-sm font-semibold text-cyan-100 leading-snug">
        {title}
      </p>

      {/* Reason */}
      {reason && (
        <div className="flex items-start gap-2">
          <span className="text-cyan-600 text-xs shrink-0 mt-0.5">Why?</span>
          <p className="text-xs text-cyan-300/80 leading-relaxed">{reason}</p>
        </div>
      )}

      {/* CTA */}
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="
          mt-0.5 self-start inline-flex items-center gap-1.5
          rounded-lg border border-cyan-600 bg-cyan-900/50
          hover:bg-cyan-800/60 hover:border-cyan-500
          px-3.5 py-1.5 text-xs font-semibold text-cyan-200
          transition-colors duration-150
        "
      >
        Open Visualization
        <span className="text-cyan-500" aria-hidden>↗</span>
      </a>
    </div>
  );
}
