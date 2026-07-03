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
import ProgressPanel from "./components/ProgressPanel";
import { fetchMentorFeedback, sendStudentReply } from "./services/api";

const TEST_USERS = [
  { id: "alice", label: "Alice", desc: "Struggles with abstraction & elimination reasoning" },
  { id: "bob",   label: "Bob",   desc: "Strong in hashmaps & two pointers, independent discoverer" },
];

export default function App() {
  // ── Student identity ──────────────────────────────────────────────────────
  const [studentId, setStudentId] = useState("alice");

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
    // Only store the recommendation object when the backend says to show it
    const viz = feedback.visualization_recommendation;
    setVizRecommendation(viz?.show ? viz : null);
    const je = feedback.journal_entry;
    setJournalEntry(je?.created ? je : null);
    setStudentReply("");
  }

  function handleReset() {
    setConversationHistory([]);
    setStudentReply("");
    setIsGuidingQuestion(false);
    setSessionDiscoveries([]);
    setVizRecommendation(null);
    setJournalEntry(null);
    setError("");
  }

  async function handleInitialSubmit(e) {
    e.preventDefault();
    if (!problem.trim() || !code.trim()) return;

    setLoading(true);
    setError("");

    try {
      // Pass current history so the conversation continues across resubmits
      const feedback = await fetchMentorFeedback({ problem, code, intuition, conversationHistory, studentId });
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

  return (
    <div className="min-h-screen bg-gray-900 text-gray-100">
      <header className="border-b border-gray-700 px-6 py-4 flex items-center gap-3">
        <span className="text-2xl">🧠</span>
        <h1 className="text-xl font-bold tracking-tight">MentorAI</h1>
        <span className="text-gray-500 text-sm ml-2">Your Adaptive AI Coding Coach</span>
        <div className="ml-auto flex items-center gap-2">
          <span className="text-xs text-gray-500">Test user:</span>
          {TEST_USERS.map(u => (
            <button
              key={u.id}
              onClick={() => { setStudentId(u.id); handleReset(); }}
              title={u.desc}
              className={`
                text-xs px-3 py-1 rounded border transition-colors duration-150
                ${studentId === u.id
                  ? "border-brand-500 bg-brand-600/20 text-brand-300"
                  : "border-gray-600 text-gray-400 hover:border-gray-400 hover:text-gray-200"}
              `}
            >
              {u.label}
            </button>
          ))}
        </div>
      </header>

      <main className="mx-auto max-w-screen-xl px-6 py-8">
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
                rounded-lg py-3 px-6 font-semibold text-white text-sm
                transition-colors duration-150
                bg-brand-600 hover:bg-brand-700
                disabled:opacity-40 disabled:cursor-not-allowed
              "
            >
              {loading ? "Mentor is reviewing…" : "Submit to Mentor →"}
            </button>
          </form>

          {/* RIGHT — conversation thread + reply + learning profile */}
          <div className="flex flex-col gap-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-gray-300 uppercase tracking-wide">
                Mentoring Session
              </h2>
              {hasConversation && (
                <button
                  onClick={handleReset}
                  className="
                    text-xs text-gray-500 hover:text-red-400
                    border border-gray-700 hover:border-red-800
                    rounded px-2.5 py-1 transition-colors duration-150
                  "
                >
                  Reset session
                </button>
              )}
            </div>

            {/* Error banner */}
            {error && !loading && (
              <div className="rounded-lg border border-red-700 bg-red-900/30 p-4 text-red-300 text-sm">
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
              <form onSubmit={handleReplySubmit} className="flex flex-col gap-2 mt-1">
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
                    w-full rounded-lg border bg-gray-800
                    px-3 py-2 text-sm text-gray-100 placeholder-gray-500
                    focus:outline-none focus:ring-2 resize-none
                    ${isGuidingQuestion
                      ? "border-amber-700 focus:ring-amber-600"
                      : "border-gray-600 focus:ring-gray-500"}
                  `}
                />
                <div className="flex items-center justify-between">
                  <span className="text-xs text-gray-600">Enter to send · Shift+Enter for new line</span>
                  <button
                    type="submit"
                    disabled={!canReply}
                    className={`
                      rounded-lg py-2 px-5 font-semibold text-sm text-white
                      transition-colors duration-150
                      disabled:opacity-40 disabled:cursor-not-allowed
                      ${isGuidingQuestion
                        ? "bg-amber-700 hover:bg-amber-600"
                        : "bg-gray-600 hover:bg-gray-500"}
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

            {/* Confidence trend + pattern breakdown (cross-session) */}
            <ProgressPanel studentId={studentId} />
          </div>

        </div>
      </main>
    </div>
  );
}
