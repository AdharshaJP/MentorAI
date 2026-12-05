// All backend communication is centralised here.
// Components import these functions — never construct fetch calls directly.

const API_BASE = "/api"; // proxied to localhost:8000 by Vite in dev

async function _post(path, body) {
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const errorBody = await response.json().catch(() => null);
    throw new Error(errorBody?.detail ?? `Request failed: ${response.statusText}`);
  }
  const data = await response.json();
  return data.feedback; // unwrap the MentorResponse envelope
}

export async function fetchMentorFeedback({ problem, code, intuition, conversationHistory = [], studentId = "default", sessionState = "" }) {
  return _post("/mentor", {
    problem,
    code,
    intuition,
    conversation_history: conversationHistory,
    student_reply: "",
    student_id: studentId,
    session_state: sessionState,
  });
}

export async function sendStudentReply({ problem, code, intuition, conversationHistory, studentReply, studentId = "default", sessionState = "" }) {
  return _post("/mentor", {
    problem,
    code,
    intuition,
    conversation_history: conversationHistory,
    student_reply: studentReply,
    student_id: studentId,
    session_state: sessionState,
  });
}
