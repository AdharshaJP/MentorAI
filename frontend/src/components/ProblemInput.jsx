// Controlled textarea for the problem statement.
// Kept as a separate component so it can later accept props like
// "problem presets" or a character counter without touching the parent.

export default function ProblemInput({ value, onChange }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-sm font-semibold text-gray-300 uppercase tracking-wide">
        Problem Statement
      </label>
      <textarea
        className="
          w-full rounded-lg border border-gray-600 bg-gray-800 text-gray-100
          p-3 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-brand-500
          placeholder-gray-500 min-h-[100px]
        "
        placeholder="Paste or describe the coding problem here…"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
