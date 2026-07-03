// Renders the structured MentorFeedback object as distinct visual sections.
// Each field gets its own card so students can scan quickly:
//   top → what they got right (approach_analysis)
//   middle → complexity + misconception (diagnostic info)
//   bottom → guidance (the action item — most prominent)

const HINT_META = {
  1: { label: "Gentle Nudge",     color: "text-green-400",  bg: "bg-green-900/30 border-green-700",  dots: 1 },
  2: { label: "Directional Hint", color: "text-yellow-400", bg: "bg-yellow-900/30 border-yellow-700", dots: 2 },
  3: { label: "Structural Hint",  color: "text-red-400",    bg: "bg-red-900/30 border-red-700",      dots: 3 },
};

function HintLevelBadge({ level }) {
  const meta = HINT_META[level] ?? HINT_META[1];
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full border ${meta.bg} ${meta.color}`}>
      {Array.from({ length: 3 }).map((_, i) => (
        <span
          key={i}
          className={`w-1.5 h-1.5 rounded-full ${i < meta.dots ? "bg-current" : "bg-current opacity-20"}`}
        />
      ))}
      {meta.label}
    </span>
  );
}

function Section({ title, icon, children, className = "" }) {
  return (
    <div className={`rounded-lg border p-4 flex flex-col gap-2 ${className}`}>
      <h3 className="text-xs font-bold uppercase tracking-widest text-gray-400 flex items-center gap-1.5">
        <span>{icon}</span>{title}
      </h3>
      {children}
    </div>
  );
}

function ComplexityRow({ label, value }) {
  // Splits "Time: O(n²) — reason" into the O() part and the explanation
  const [badge, ...rest] = value.split("—");
  return (
    <div className="flex items-start gap-2 text-sm">
      <span className="font-mono text-purple-300 shrink-0 font-semibold">{badge.trim()}</span>
      {rest.length > 0 && (
        <span className="text-gray-400">— {rest.join("—").trim()}</span>
      )}
    </div>
  );
}

function ComplexitySection({ complexity }) {
  // Parse "Time: O(?) — reason | Space: O(?) — reason | Optimal: O(?) — reason"
  const parts = complexity.split("|").map((p) => p.trim()).filter(Boolean);
  return (
    <Section
      title="Complexity Analysis"
      icon="⚡"
      className="border-purple-800 bg-purple-950/20"
    >
      <div className="flex flex-col gap-1.5">
        {parts.map((part, i) => (
          <ComplexityRow key={i} value={part} />
        ))}
      </div>
    </Section>
  );
}

export default function ResponsePanel({ feedback, loading, error }) {
  return (
    <div className="flex flex-col gap-2 h-full">
      <h2 className="text-sm font-semibold text-gray-300 uppercase tracking-wide">
        Mentor Feedback
      </h2>

      <div className="flex-1 flex flex-col gap-4 overflow-y-auto scrollbar-thin min-h-[400px]">

        {/* Loading */}
        {loading && (
          <div className="flex items-center gap-3 text-gray-400 p-4">
            <span className="animate-spin text-xl select-none">⟳</span>
            <span>Your mentor is reviewing your submission…</span>
          </div>
        )}

        {/* Error */}
        {error && !loading && (
          <div className="rounded-lg border border-red-700 bg-red-900/30 p-4 text-red-300 text-sm">
            <p className="font-semibold mb-1">Something went wrong</p>
            <p className="text-red-400">{error}</p>
          </div>
        )}

        {/* Idle */}
        {!loading && !error && !feedback && (
          <div className="rounded-lg border border-gray-700 bg-gray-800/50 p-6 text-center">
            <p className="text-3xl mb-3">🧑‍🏫</p>
            <p className="text-gray-400 text-sm">
              Paste your problem, write your code, explain your thinking, then hit{" "}
              <strong className="text-gray-300">Get Feedback</strong>.
            </p>
          </div>
        )}

        {/* Structured feedback */}
        {!loading && !error && feedback && (
          <>
            {/* 1 — Approach Analysis */}
            <Section
              title="Approach Analysis"
              icon="🔍"
              className="border-blue-800 bg-blue-950/20"
            >
              <p className="text-sm text-gray-200 leading-relaxed">{feedback.approach_analysis}</p>
            </Section>

            {/* 2 — Complexity */}
            <ComplexitySection complexity={feedback.complexity} />

            {/* 3 — Misconception (only shown when the mentor found one) */}
            {feedback.misconception && (
              <Section
                title="Misconception Detected"
                icon="⚠️"
                className="border-amber-700 bg-amber-950/20"
              >
                <p className="text-sm text-amber-200 leading-relaxed">{feedback.misconception}</p>
              </Section>
            )}

            {/* 4 — Guidance (most prominent — this is what the student acts on) */}
            <Section
              title="Mentor Guidance"
              icon="💡"
              className="border-emerald-700 bg-emerald-950/20"
            >
              <div className="flex items-center justify-between mb-2">
                <HintLevelBadge level={feedback.hint_level} />
              </div>
              <p className="text-sm text-emerald-100 leading-relaxed font-medium">
                {feedback.guidance}
              </p>
            </Section>
          </>
        )}
      </div>
    </div>
  );
}
