// Controlled textarea for the student's intuition / approach.
// Asking students to explain their thinking before seeing feedback
// encourages active recall — a core learning technique.

export default function IntuitionInput({ value, onChange }) {
  return (
    <div className="flex flex-col gap-1">
      <label className="text-sm font-semibold text-gray-300 uppercase tracking-wide">
        Your Intuition / Approach
      </label>
      <textarea
        className="
          w-full rounded-lg border border-gray-600 bg-gray-800 text-gray-100
          p-3 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-brand-500
          placeholder-gray-500 min-h-[80px]
        "
        placeholder="Explain what you were thinking when you wrote this solution…"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
