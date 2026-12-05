// Login screen — no password, just a name. The student's learning profile
// and journal are keyed off whatever is typed here (backend sanitizes it to
// a safe filename). Remembered in localStorage by App.jsx so returning
// students don't have to re-type it every visit.

import { useState } from "react";

const QUICK_USERS = [
  { id: "alice", label: "Alice", desc: "Struggles with abstraction & elimination reasoning" },
  { id: "bob",   label: "Bob",   desc: "Strong in hashmaps & two pointers, independent discoverer" },
];

export default function Login({ onLogin }) {
  const [name, setName] = useState("");

  function submit(e) {
    e.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) return;
    onLogin(trimmed);
  }

  return (
    <div className="min-h-screen flex items-center justify-center text-gray-100 px-6">
      <div className="w-full max-w-sm flex flex-col gap-6 animate-fade-in-up">
        <div className="flex flex-col items-center gap-3 text-center">
          <div className="flex items-center justify-center w-14 h-14 rounded-2xl bg-gradient-to-br from-brand-500 to-violet-500 shadow-glow">
            <span className="text-2xl leading-none">🧠</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight bg-gradient-to-r from-white to-gray-300 bg-clip-text text-transparent">
            MentorAI
          </h1>
          <p className="text-sm text-gray-400">Your adaptive AI coding coach. What's your name?</p>
        </div>

        <form onSubmit={submit} className="flex flex-col gap-3">
          <input
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Enter your name…"
            maxLength={40}
            className="
              w-full rounded-xl border border-white/10 bg-gray-900/60 backdrop-blur-sm
              px-4 py-3 text-sm text-gray-100 placeholder-gray-500
              focus:outline-none focus:ring-2 focus:ring-brand-500/50 focus:border-brand-500/60
              transition-colors duration-150
            "
          />
          <button
            type="submit"
            disabled={!name.trim()}
            className="
              rounded-xl py-3 px-6 font-semibold text-white text-sm
              transition-all duration-200 active:scale-[0.99]
              bg-gradient-to-r from-brand-600 to-violet-600
              hover:shadow-glow
              disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:shadow-none
            "
          >
            Continue →
          </button>
        </form>

        <div className="flex items-center gap-3">
          <div className="h-px flex-1 bg-white/10" />
          <span className="text-xs text-gray-500">or try a demo profile</span>
          <div className="h-px flex-1 bg-white/10" />
        </div>

        <div className="flex gap-3">
          {QUICK_USERS.map((u) => (
            <button
              key={u.id}
              type="button"
              title={u.desc}
              onClick={() => onLogin(u.id)}
              className="
                flex-1 text-sm px-3 py-2.5 rounded-xl border font-medium
                border-white/10 text-gray-300 hover:border-brand-500/50
                hover:bg-brand-500/10 hover:text-brand-300
                transition-all duration-150
              "
            >
              {u.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
