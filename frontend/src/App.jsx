// Root component — manages all shared state.
//
// Two submission modes:
//   1. Initial submission  — problem + code + intuition, no history yet
//   2. Reply submission    — same problem/code + student's answer to mentor question
//
// The conversation_history list is maintained on the frontend and sent back
// to the backend each time. The backend keeps the API stateless.

import { useRef, useEffect, useState } from "react";
import CodeEditor from "./components/CodeEditor";
import ProblemInput from "./components/ProblemInput";
import IntuitionInput from "./components/IntuitionInput";
import ConversationThread from "./components/ConversationThread";
import LearningProfilePanel from "./components/LearningProfilePanel";
import VisualizationCard from "./components/VisualizationCard";
import JournalEntryCard from "./components/JournalEntryCard";
import NotebookJournalView from "./components/NotebookJournalView";
import Login from "./components/Login";
import { fetchMentorFeedback, sendStudentReply } from "./services/api";

const STORAGE_KEY = "mentorai_student_id";

export default function App() {
  // ── Student identity ──────────────────────────────────────────────────────
  // No password — just a name, remembered in localStorage so returning
  // students skip the login screen. The backend sanitizes it into a safe
  // filename for the profile/journal it keys off of.
  const [studentId, setStudentId] = useState(() => localStorage.getItem(STORAGE_KEY) || "");

  // ── Nav ────────────────────────────────────────────────────────────────────
  const [view, setView] = useState("mentor"); // "mentor" | "journal"

  // ── Session continuity ─────────────────────────────────────────────────────
  // Opaque blob the backend hands back each turn (concept graph, reveal
  // level, hint level, stuck count) — resent verbatim next request so the
  // backend doesn't have to re-derive it from scratch. Reset alongside the
  // rest of the session state.
  const [sessionState, setSessionState] = useState("");

  // Bumped whenever a session completes so NotebookJournalView refetches.
  const [journalRefreshKey, setJournalRefreshKey] = useState(0);

  // ── Input state ────────────────────────────────────────────────────────────
  const [problem,   setProblem]   = useState("");
  const [code,      setCode]      = useState("# Write your solution here\n");
  const [intuition, setIntuition] = useState("");
  const [language,  setLanguage]  = useState("python");

  // ── Conversation state ────────────────────────────────────────────────────
  // conversationHistory is the authoritative thread — replaced wholesale from
  // each API response so it always reflects the backend's full state.
  const [conversationHistory, setConversationHistory] = useState([]);
  const [studentReply,        setStudentReply]         = useState("");
  const [isGuidingQuestion,   setIsGuidingQuestion]    = useState(false);

  // ── Learning profile state ────────────────────────────────────────────────
  // discoveries and misconceptions come from the learning_profile.json via
  // the API response; shown in the LearningProfilePanel.
  const [sessionDiscoveries,  setSessionDiscoveries]  = useState([]);

  // ── Visualization recommendation state (Phase 5B) ─────────────────────────
  const [vizRecommendation, setVizRecommendation] = useState(null);

  // ── Journal entry state (Phase 6) ─────────────────────────────────────────
  // null = no entry this session; object = show JournalEntryCard
  const [journalEntry, setJournalEntry] = useState(null);

  // ── API state ──────────────────────────────────────────────────────────────
  const [loading, setLoading] = useState(false);
  const [error,   setError]   = useState("");

  // ── Thread scroll ref ──────────────────────────────────────────────────────
  const threadBottomRef = useRef(null);
  useEffect(() => {
    threadBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [conversationHistory, loading]);

  // ── Submit handlers ───────────────────────────────────────────────────────

  function _applyFeedback(feedback) {
    setConversationHistory(feedback.conversation_history ?? []);
    setIsGuidingQuestion(feedback.is_guiding_question ?? false);
    setSessionDiscoveries(feedback.discoveries_this_session ?? []);
    setSessionState(feedback.session_state ?? "");
    // Only store the recommendation object when the backend says to show it
    const viz = feedback.visualization_recommendation;
    setVizRecommendation(viz?.show ? viz : null);
    const je = feedback.journal_entry;
    setJournalEntry(je?.created ? je : null);
    if (feedback.session_complete) {
      setJournalRefreshKey((k) => k + 1);
    }
    setStudentReply("");
  }

  function handleReset() {
    setConversationHistory([]);
    setStudentReply("");
    setIsGuidingQuestion(false);
    setSessionDiscoveries([]);
    setVizRecommendation(null);
    setJournalEntry(null);
    setSessionState("");
    setError("");
  }

  function handleLogin(name) {
    localStorage.setItem(STORAGE_KEY, name);
    setStudentId(name);
    handleReset();
  }

  function handleLogout() {
    localStorage.removeItem(STORAGE_KEY);
    setStudentId("");
    setView("mentor");
    handleReset();
  }

  async function handleInitialSubmit(e) {
    e.preventDefault();
    if (!problem.trim() || !code.trim()) return;

    setLoading(true);
    setError("");

    try {
      // Pass current history so the conversation continues across resubmits
      const feedback = await fetchMentorFeedback({ problem, code, intuition, conversationHistory, studentId, sessionState });
      _applyFeedback(feedback);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleReplySubmit(e) {
    e.preventDefault();
    if (!studentReply.trim()) return;

    setLoading(true);
    setError("");

    try {
      const feedback = await sendStudentReply({
        problem,
        code,
        intuition,
        conversationHistory,
        studentReply,
        studentId,
        sessionState,
      });
      _applyFeedback(feedback);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const canSubmit      = problem.trim() && code.trim() && !loading;
  const canReply       = studentReply.trim() && !loading;
  const hasConversation = conversationHistory.length > 0;

  if (!studentId) {
    return <Login onLogin={handleLogin} />;
  }

  return (
    <div className="min-h-screen text-gray-100">
      <header className="sticky top-0 z-20 border-b border-white/10 bg-gray-950/70 backdrop-blur-md px-6 py-3.5 flex items-center gap-3">
        <div className="flex items-center justify-center w-9 h-9 rounded-xl bg-gradient-to-br from-brand-500 to-violet-500 shadow-glow-sm shrink-0">
          <span className="text-lg leading-none">🧠</span>
        </div>
        <div className="flex items-baseline gap-2.5 min-w-0">
          <h1 className="text-lg font-bold tracking-tight bg-gradient-to-r from-white to-gray-300 bg-clip-text text-transparent">
            MentorAI
          </h1>
          <span className="text-gray-500 text-xs hidden sm:inline">Your Adaptive AI Coding Coach</span>
        </div>

        <nav className="flex items-center gap-1 ml-2">
          {[
            { id: "mentor", label: "Mentor Session" },
            { id: "journal", label: "📓 Learning Journal" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setView(tab.id)}
              className={`
                text-xs px-3 py-1.5 rounded-lg font-medium transition-all duration-150
                ${view === tab.id
                  ? "bg-white/10 text-white"
                  : "text-gray-500 hover:text-gray-300 hover:bg-white/5"}
              `}
            >
              {tab.label}
            </button>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-3">
          <span className="text-xs text-gray-400 flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            👤 {studentId}
          </span>
          <button
            onClick={handleLogout}
            className="
              text-xs px-3 py-1.5 rounded-lg border font-medium transition-all duration-150
              border-white/10 text-gray-400 hover:border-red-800/60 hover:text-red-400 hover:bg-red-950/20
            "
          >
            Log out
          </button>
        </div>
      </header>

      <main className="mx-auto max-w-screen-xl px-6 py-8">
        {view === "journal" ? (
          <NotebookJournalView studentId={studentId} refreshKey={journalRefreshKey} />
        ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">

          {/* LEFT — student inputs */}
          <form onSubmit={handleInitialSubmit} className="flex flex-col gap-6">
            <ProblemInput value={problem} onChange={setProblem} />

            <CodeEditor
              value={code}
              onChange={setCode}
              language={language}
              onLanguageChange={setLanguage}
            />

            <IntuitionInput value={intuition} onChange={setIntuition} />

            <button
              type="submit"
              disabled={!canSubmit}
              className="
                group relative overflow-hidden rounded-xl py-3 px-6 font-semibold text-white text-sm
                transition-all duration-200 active:scale-[0.99]
                bg-gradient-to-r from-brand-600 to-violet-600
                hover:shadow-glow
                disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:shadow-none
              "
            >
              <span className="relative flex items-center justify-center gap-2">
                {loading && <span className="animate-spin select-none">⟳</span>}
                {loading ? "Mentor is reviewing…" : "Submit to Mentor →"}
              </span>
            </button>
          </form>

          {/* RIGHT — conversation thread + reply + learning profile */}
          <div className="flex flex-col gap-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-gray-300 uppercase tracking-wide flex items-center gap-2">
                <span className="w-1.5 h-1.5 rounded-full bg-brand-400 shadow-glow-sm" />
                Mentoring Session
              </h2>
              {hasConversation && (
                <button
                  onClick={handleReset}
                  className="
                    text-xs text-gray-500 hover:text-red-400
                    border border-white/10 hover:border-red-800/60
                    rounded-lg px-2.5 py-1 transition-colors duration-150
                  "
                >
                  Reset session
                </button>
              )}
            </div>

            {/* Error banner */}
            {error && !loading && (
              <div className="rounded-xl border border-red-800/60 bg-red-950/30 p-4 text-red-300 text-sm animate-fade-in-up">
                <p className="font-semibold mb-1">Something went wrong</p>
                <p className="text-red-400">{error}</p>
              </div>
            )}

            {/* Conversation thread */}
            <div className="flex flex-col gap-3 overflow-y-auto max-h-[60vh] scrollbar-thin pr-1">
              <ConversationThread turns={conversationHistory} loading={loading} />
              <div ref={threadBottomRef} />
            </div>

            {/* Reply input — always visible once conversation starts */}
            {hasConversation && !loading && (
              <form onSubmit={handleReplySubmit} className="flex flex-col gap-2 mt-1 animate-fade-in-up">
                <label className={`text-xs font-semibold uppercase tracking-wide ${
                  isGuidingQuestion ? "text-amber-400" : "text-gray-400"
                }`}>
                  {isGuidingQuestion ? "❓ Your response" : "💬 Continue the conversation"}
                </label>
                <textarea
                  value={studentReply}
                  onChange={(e) => setStudentReply(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && !e.shiftKey) {
                      e.preventDefault();
                      if (canReply) handleReplySubmit(e);
                    }
                  }}
                  placeholder={isGuidingQuestion
                    ? "Share your thinking…"
                    : "Respond, ask a follow-up, or share what you tried…"}
                  rows={3}
                  className={`
                    w-full rounded-xl border bg-gray-900/60 backdrop-blur-sm
                    px-3.5 py-2.5 text-sm text-gray-100 placeholder-gray-500
                    focus:outline-none focus:ring-2 resize-none transition-colors duration-150
                    ${isGuidingQuestion
                      ? "border-amber-700/60 focus:ring-amber-600/50 focus:border-amber-600"
                      : "border-white/10 focus:ring-brand-500/50 focus:border-brand-500/60"}
                  `}
                />
                <div className="flex items-center justify-between">
                  <span className="text-xs text-gray-600">Enter to send · Shift+Enter for new line</span>
                  <button
                    type="submit"
                    disabled={!canReply}
                    className={`
                      rounded-xl py-2 px-5 font-semibold text-sm text-white
                      transition-all duration-150 active:scale-[0.98]
                      disabled:opacity-40 disabled:cursor-not-allowed
                      ${isGuidingQuestion
                        ? "bg-gradient-to-r from-amber-600 to-orange-600 hover:shadow-lg hover:shadow-amber-900/40"
                        : "bg-gradient-to-r from-brand-600 to-violet-600 hover:shadow-glow-sm"}
                    `}
                  >
                    Send →
                  </button>
                </div>
              </form>
            )}

            {/* Journal entry — appears after reflect node when a learning event is captured */}
            {journalEntry && (
              <JournalEntryCard entry={journalEntry} />
            )}

            {/* Visualization recommendation — appears after hints when a gap is detected */}
            {vizRecommendation && (
              <VisualizationCard recommendation={vizRecommendation} />
            )}

            {/* Learning profile */}
            {sessionDiscoveries.length > 0 && (
              <LearningProfilePanel
                discoveries={sessionDiscoveries}
                misconceptions={[]}
                problemsAttempted={null}
              />
            )}
          </div>

        </div>
        )}
      </main>
    </div>
  );
}
