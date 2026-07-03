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
    <div className="flex flex-col gap-1">
      <div className="flex items-center justify-between">
        <label className="text-sm font-semibold text-gray-300 uppercase tracking-wide">
          Your Code
        </label>

        {/* Language selector — drives Monaco's syntax highlighting */}
        <select
          className="rounded bg-gray-700 border border-gray-600 text-gray-200 text-xs px-2 py-1
                     focus:outline-none focus:ring-1 focus:ring-brand-500"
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

      {/* Monaco editor: dark theme, no minimap to save horizontal space */}
      <div className="rounded-lg overflow-hidden border border-gray-600">
        <Editor
          height="320px"
          language={language}
          value={value}
          onChange={(val) => onChange(val ?? "")}
          theme="vs-dark"
          options={{
            fontSize: 14,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            wordWrap: "on",
            tabSize: 4,
            lineNumbers: "on",
            renderLineHighlight: "line",
            automaticLayout: true, // resizes with its container
          }}
        />
      </div>
    </div>
  );
}
