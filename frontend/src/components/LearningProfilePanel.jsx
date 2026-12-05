// Shows the student's cross-session learning profile:
//   ✨ Concepts they independently discovered (chips)
//   ⚠️  Recurring misconceptions the mentor is watching
//   📈 Problems attempted

function DiscoveryChip({ concept }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs font-medium px-2.5 py-1 rounded-full bg-violet-500/15 border border-violet-500/40 text-violet-200">
      ✨ {concept}
    </span>
  );
}

function MisconceptionRow({ text, occurrences }) {
  return (
    <li className="flex items-start gap-2 text-sm text-amber-200">
      <span className="mt-0.5 text-amber-500">⚠️</span>
      <span className="leading-snug flex-1">{text}</span>
      {occurrences > 1 && (
        <span className="shrink-0 text-xs text-amber-500 font-mono">×{occurrences}</span>
      )}
    </li>
  );
}

export default function LearningProfilePanel({ discoveries, misconceptions, problemsAttempted }) {
  const hasDiscoveries  = discoveries && discoveries.length > 0;
  const hasMisconceptions = misconceptions && misconceptions.filter((m) => !m.resolved).length > 0;

  if (!hasDiscoveries && !hasMisconceptions && !problemsAttempted) return null;

  return (
    <div className="rounded-2xl border border-white/10 bg-gray-900/40 backdrop-blur-sm p-4 flex flex-col gap-4 animate-fade-in-up">
      <h3 className="text-xs font-bold uppercase tracking-widest text-gray-400">
        Your Learning Profile
      </h3>

      {/* Discoveries */}
      {hasDiscoveries && (
        <div>
          <p className="text-xs text-gray-500 mb-2 font-medium">Independently discovered</p>
          <div className="flex flex-wrap gap-2">
            {discoveries.map((d, i) => (
              <DiscoveryChip key={i} concept={typeof d === "string" ? d : d.concept} />
            ))}
          </div>
        </div>
      )}

      {/* Active misconceptions */}
      {hasMisconceptions && (
        <div>
          <p className="text-xs text-gray-500 mb-2 font-medium">Patterns to watch</p>
          <ul className="flex flex-col gap-1.5">
            {misconceptions
              .filter((m) => !m.resolved)
              .map((m, i) => (
                <MisconceptionRow
                  key={i}
                  text={m.description}
                  occurrences={m.occurrences}
                />
              ))}
          </ul>
        </div>
      )}

      {/* Problems attempted */}
      {!!problemsAttempted && (
        <p className="text-xs text-gray-500">
          <span className="text-gray-300 font-medium">{problemsAttempted}</span>{" "}
          {problemsAttempted === 1 ? "problem" : "problems"} attempted total
        </p>
      )}
    </div>
  );
}
