// Monaco editor wrapper.
// @monaco-editor/react handles lazy-loading the heavy Monaco bundle,
// so the initial page load stays fast.

import Editor from "@monaco-editor/react";

const SUPPORTED_LANGUAGES = [
  "python",
  "javascript",
  "typescript",
  "java",
  "cpp",
  "go",
  "rust",
];

export default function CodeEditor({ value, onChange, language, onLanguageChange }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-sm font-semibold text-gray-300 uppercase tracking-wide flex items-center gap-1.5">
        <span className="text-brand-400">💻</span> Your Code
      </label>

      {/* Editor chrome — faux window controls + language selector */}
      <div className="rounded-xl overflow-hidden border border-white/10 shadow-lg shadow-black/20">
        <div className="flex items-center justify-between bg-gray-900/90 border-b border-white/10 px-3.5 py-2">
          <div className="flex items-center gap-1.5">
            <span className="w-2.5 h-2.5 rounded-full bg-red-500/70" />
            <span className="w-2.5 h-2.5 rounded-full bg-yellow-500/70" />
            <span className="w-2.5 h-2.5 rounded-full bg-green-500/70" />
          </div>

          {/* Language selector — drives Monaco's syntax highlighting */}
          <select
            className="rounded-lg bg-gray-800 border border-white/10 text-gray-200 text-xs px-2.5 py-1
                       focus:outline-none focus:ring-1 focus:ring-brand-500 hover:border-white/20 transition-colors"
            value={language}
            onChange={(e) => onLanguageChange(e.target.value)}
          >
            {SUPPORTED_LANGUAGES.map((lang) => (
              <option key={lang} value={lang}>
                {lang}
              </option>
            ))}
          </select>
        </div>

        <Editor
          height="320px"
          language={language}
          value={value}
          onChange={(val) => onChange(val ?? "")}
          theme="vs-dark"
          options={{
            fontSize: 14,
            fontFamily: "'JetBrains Mono', ui-monospace, monospace",
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            wordWrap: "on",
            tabSize: 4,
            lineNumbers: "on",
            renderLineHighlight: "line",
            automaticLayout: true, // resizes with its container
            padding: { top: 12 },
          }}
        />
      </div>
    </div>
  );
}
