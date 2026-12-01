import React, { useMemo, useState } from "react";
import type { BlueprintFile } from "../../types/platform";

interface CodebaseTabProps {
  files: BlueprintFile[];
  loading: boolean;
  onDownloadZip: () => void;
}

export const CodebaseTab: React.FC<CodebaseTabProps> = ({ files, loading, onDownloadZip }) => {
  const [search, setSearch] = useState("");
  const [selectedPath, setSelectedPath] = useState<string>("services/fastapi_gateway/app/main.py");
  const [copied, setCopied] = useState(false);

  const filteredFiles = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return files;
    return files.filter((f) => f.path.toLowerCase().includes(q));
  }, [files, search]);

  const activeFile = useMemo(
    () => files.find((f) => f.path === selectedPath) ?? filteredFiles[0] ?? files[0] ?? null,
    [files, filteredFiles, selectedPath]
  );

  const copyContent = async () => {
    if (!activeFile) return;
    await navigator.clipboard.writeText(activeFile.content);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  if (loading) {
    return (
      <div className="bg-[#111622] border border-slate-800 rounded-lg p-8 text-sm text-slate-400">
        Loading Python &amp; Infrastructure repository files...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-semibold text-white">
            01. Production Python, GraphQL &amp; Infrastructure Repository
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            {files.length} production source files stored in /backend-suite/ · Ready to inspect or export as ZIP.
          </p>
        </div>
        <button
          type="button"
          onClick={onDownloadZip}
          className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
        >
          Download Full Repository (.zip)
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* File Tree */}
        <div className="lg:col-span-4 bg-[#111622] border border-slate-800 rounded-lg p-4 space-y-3">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter files (e.g. proto, django, kafka, terraform)"
            className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-xs text-white focus:outline-none focus:border-blue-500"
          />

          <div className="space-y-1 max-h-[540px] overflow-y-auto pr-1">
            {filteredFiles.map((file) => {
              const active = activeFile?.path === file.path;
              return (
                <button
                  key={file.path}
                  type="button"
                  onClick={() => setSelectedPath(file.path)}
                  className={`w-full text-left px-3 py-2 rounded-md text-xs font-mono-tabular transition-colors flex items-center justify-between gap-2 cursor-pointer ${
                    active ? "bg-blue-600/20 border border-blue-500/60 text-white" : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/40"
                  }`}
                >
                  <span className="truncate">{file.path}</span>
                  <span className="text-[11px] text-slate-500 shrink-0">{file.sizeBytes} B</span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Code Viewer */}
        <div className="lg:col-span-8 bg-[#111622] border border-slate-800 rounded-lg p-5 space-y-3">
          {activeFile ? (
            <>
              <div className="flex items-center justify-between gap-4 border-b border-slate-800 pb-3">
                <div className="font-mono-tabular text-xs text-sky-400 truncate">{activeFile.path}</div>
                <button
                  type="button"
                  onClick={copyContent}
                  className="px-3 py-1.5 text-xs border border-slate-700 hover:border-slate-500 text-slate-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  {copied ? "Copied" : "Copy Source"}
                </button>
              </div>
              <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-xs font-mono-tabular text-slate-200 overflow-x-auto max-h-[560px] leading-relaxed">
                {activeFile.content}
              </pre>
            </>
          ) : (
            <div className="text-sm text-slate-400">Select a file from the left tree to view its source code.</div>
          )}
        </div>
      </div>
    </div>
  );
};
