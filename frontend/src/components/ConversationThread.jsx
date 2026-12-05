// Chat-style conversation thread showing all mentor-student exchanges.
// Each turn_type gets a distinct visual treatment so students can scan
// the rhythm of the session at a glance.
// Escalation turns are collapsed by default — click to reveal.

import { useState } from "react";

const TURN_META = {
  submission:               { icon: "📝", label: "Your Submission",    bg: "bg-blue-500/10 border-blue-500/30",       textColor: "text-blue-100",   role: "student" },
  reply:                    { icon: "💬", label: "Your Reply",          bg: "bg-blue-500/10 border-blue-500/30",       textColor: "text-blue-100",   role: "student" },
  guiding_question:         { icon: "❓", label: "Mentor Question",     bg: "bg-amber-500/10 border-amber-500/30",     textColor: "text-amber-100",  role: "mentor"  },
  hint:                     { icon: "💡", label: "Hint",                bg: "bg-emerald-500/10 border-emerald-500/30", textColor: "text-emerald-100", role: "mentor" },
  escalation:               { icon: "🔺", label: "Stronger Hint",       bg: "bg-orange-500/10 border-orange-500/30",   textColor: "text-orange-100", role: "mentor"  },
  discovery_acknowledgment: { icon: "✨", label: "Discovery!",           bg: "bg-violet-500/10 border-violet-500/30",   textColor: "text-violet-100", role: "mentor"  },
  reflection:               { icon: "📊", label: "Session Reflection",  bg: "bg-white/5 border-white/10",              textColor: "text-gray-200",   role: "mentor"  },
};

function Avatar({ icon, isStudent }) {
  return (
    <div
      className={`
        w-7 h-7 shrink-0 rounded-full flex items-center justify-center text-xs
        ring-1 ring-inset
        ${isStudent
          ? "bg-gradient-to-br from-blue-500/30 to-blue-600/20 ring-blue-400/30"
          : "bg-gradient-to-br from-brand-500/30 to-violet-500/20 ring-brand-400/30"}
      `}
    >
      {icon}
    </div>
  );
}

function Turn({ turn }) {
  const [escalationOpen, setEscalationOpen] = useState(false);

  const meta = TURN_META[turn.turn_type] ?? {
    icon: "•",
    label: turn.turn_type,
    bg: "bg-white/5 border-white/10",
    textColor: "text-gray-200",
    role: turn.role,
  };

  const isStudent = turn.role === "student";

  // Escalation turns are hidden behind a toggle
  if (turn.turn_type === "escalation") {
    return (
      <div className="flex justify-start pl-10">
        <div className="max-w-[88%]">
          <button
            onClick={() => setEscalationOpen((v) => !v)}
            className="
              flex items-center gap-2 text-xs font-medium
              text-orange-400 hover:text-orange-300
              border border-orange-800/50 hover:border-orange-600/60
              bg-orange-950/20 hover:bg-orange-950/40
              rounded-lg px-3 py-1.5 transition-colors duration-150
            "
          >
            <span>{escalationOpen ? "▾" : "▸"}</span>
            <span>🔺 Stronger hint</span>
            <span className="text-orange-600/70">{escalationOpen ? "— click to hide" : "— click to reveal"}</span>
          </button>

          {escalationOpen && (
            <div className={`mt-2 rounded-2xl border backdrop-blur-sm px-4 py-3 animate-fade-in-up ${meta.bg}`}>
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
    <div className={`flex gap-2.5 ${isStudent ? "justify-end" : "justify-start"} animate-fade-in-up`}>
      {!isStudent && <Avatar icon={meta.icon} isStudent={false} />}
      <div className={`max-w-[85%] rounded-2xl border backdrop-blur-sm px-4 py-3 shadow-sm shadow-black/10 ${meta.bg}`}>
        <div className="flex items-center gap-1.5 mb-1.5">
          {isStudent && <span className="text-sm">{meta.icon}</span>}
          <span className="text-xs font-semibold text-gray-400 uppercase tracking-wide">
            {meta.label}
          </span>
        </div>
        <p className={`text-sm leading-relaxed whitespace-pre-wrap ${meta.textColor}`}>
          {turn.content}
        </p>
      </div>
      {isStudent && <Avatar icon="🙂" isStudent={true} />}
    </div>
  );
}

export default function ConversationThread({ turns, loading }) {
  if (!turns || turns.length === 0) {
    return (
      <div className="rounded-2xl border border-white/10 bg-gray-900/40 backdrop-blur-sm p-8 text-center">
        <p className="text-4xl mb-3">🧑‍🏫</p>
        <p className="text-gray-400 text-sm max-w-xs mx-auto">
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
        <div className="flex items-center gap-2.5 text-gray-500 text-sm pl-10">
          <span className="flex gap-1">
            <span className="w-1.5 h-1.5 rounded-full bg-brand-400 animate-bounce [animation-delay:-0.3s]" />
            <span className="w-1.5 h-1.5 rounded-full bg-brand-400 animate-bounce [animation-delay:-0.15s]" />
            <span className="w-1.5 h-1.5 rounded-full bg-brand-400 animate-bounce" />
          </span>
          <span>Mentor is thinking…</span>
        </div>
      )}
    </div>
  );
}
