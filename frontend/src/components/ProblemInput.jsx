// Controlled textarea for the problem statement.
// Kept as a separate component so it can later accept props like
// "problem presets" or a character counter without touching the parent.

export default function ProblemInput({ value, onChange }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-sm font-semibold text-gray-300 uppercase tracking-wide flex items-center gap-1.5">
        <span className="text-brand-400">📋</span> Problem Statement
      </label>
      <textarea
        className="
          w-full rounded-xl border border-white/10 bg-gray-900/60 backdrop-blur-sm text-gray-100
          p-3.5 text-sm resize-none transition-colors duration-150
          focus:outline-none focus:ring-2 focus:ring-brand-500/50 focus:border-brand-500/60
          hover:border-white/20
          placeholder-gray-500 min-h-[100px]
        "
        placeholder="Paste or describe the coding problem here…"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
