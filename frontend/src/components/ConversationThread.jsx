// Chat-style conversation thread showing all mentor-student exchanges.
// Each turn_type gets a distinct visual treatment so students can scan
// the rhythm of the session at a glance.
// Escalation turns are collapsed by default — click to reveal.

import { useState } from "react";

const TURN_META = {
  submission:               { icon: "📝", label: "Your Submission",    bg: "bg-blue-950/30 border-blue-800",      textColor: "text-blue-100",   role: "student" },
  reply:                    { icon: "💬", label: "Your Reply",          bg: "bg-blue-950/30 border-blue-800",      textColor: "text-blue-100",   role: "student" },
  guiding_question:         { icon: "❓", label: "Mentor Question",     bg: "bg-amber-950/30 border-amber-700",    textColor: "text-amber-100",  role: "mentor"  },
  hint:                     { icon: "💡", label: "Hint",                bg: "bg-emerald-950/30 border-emerald-800", textColor: "text-emerald-100", role: "mentor" },
  escalation:               { icon: "🔺", label: "Stronger Hint",       bg: "bg-orange-950/30 border-orange-700",  textColor: "text-orange-100", role: "mentor"  },
  discovery_acknowledgment: { icon: "✨", label: "Discovery!",           bg: "bg-violet-950/30 border-violet-700",  textColor: "text-violet-100", role: "mentor"  },
  reflection:               { icon: "📊", label: "Session Reflection",  bg: "bg-gray-800/60 border-gray-600",      textColor: "text-gray-200",   role: "mentor"  },
};

function Turn({ turn }) {
  const [escalationOpen, setEscalationOpen] = useState(false);

  const meta = TURN_META[turn.turn_type] ?? {
    icon: "•",
    label: turn.turn_type,
    bg: "bg-gray-800 border-gray-700",
    textColor: "text-gray-200",
    role: turn.role,
  };

  const isStudent = turn.role === "student";

  // Escalation turns are hidden behind a toggle
  if (turn.turn_type === "escalation") {
    return (
      <div className="flex justify-start">
        <div className="max-w-[88%]">
          <button
            onClick={() => setEscalationOpen((v) => !v)}
            className="
              flex items-center gap-2 text-xs font-medium
              text-orange-400 hover:text-orange-300
              border border-orange-800/50 hover:border-orange-700
              bg-orange-950/20 hover:bg-orange-950/40
              rounded-lg px-3 py-1.5 transition-colors duration-150
            "
          >
            <span>{escalationOpen ? "▾" : "▸"}</span>
            <span>🔺 Stronger hint</span>
            <span className="text-orange-600/70">{escalationOpen ? "— click to hide" : "— click to reveal"}</span>
          </button>

          {escalationOpen && (
            <div className={`mt-2 rounded-xl border px-4 py-3 ${meta.bg}`}>
              <div className="flex items-center gap-1.5 mb-1.5">
                <span className="text-sm">{meta.icon}</span>
                <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">
                  {meta.label}
                </span>
              </div>
              <p className={`text-sm leading-relaxed whitespace-pre-wrap ${meta.textColor}`}>
                {turn.content}
              </p>
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className={`flex ${isStudent ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-[88%] rounded-xl border px-4 py-3 ${meta.bg}`}>
        <div className="flex items-center gap-1.5 mb-1.5">
          <span className="text-sm">{meta.icon}</span>
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">
            {meta.label}
          </span>
        </div>
        <p className={`text-sm leading-relaxed whitespace-pre-wrap ${meta.textColor}`}>
          {turn.content}
        </p>
      </div>
    </div>
  );
}

export default function ConversationThread({ turns, loading }) {
  if (!turns || turns.length === 0) {
    return (
      <div className="rounded-lg border border-gray-700 bg-gray-800/50 p-6 text-center">
        <p className="text-3xl mb-3">🧑‍🏫</p>
        <p className="text-gray-400 text-sm">
          Submit your code and thinking above to start the mentoring session.
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      {turns.map((turn, i) => (
        <Turn key={i} turn={turn} />
      ))}
      {loading && (
        <div className="flex items-center gap-2 text-gray-500 text-sm pl-1">
          <span className="animate-spin select-none">⟳</span>
          <span>Mentor is thinking…</span>
        </div>
      )}
    </div>
  );
}
