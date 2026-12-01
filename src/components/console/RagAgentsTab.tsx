import React, { useState } from "react";
import type { RoleName } from "../../types/platform";

interface RagAgentsTabProps {
  role: RoleName;
  bearerToken: string;
  onRefreshMetrics: () => void;
}

interface RagResponse {
  answer: string;
  providerSelected: string;
  modelExecuted: string;
  embeddingMode: string;
  durationMs: number;
  traceId: string;
  retrievedChunks: Array<{
    chunkId: string;
    domain: string;
    title: string;
    sourceUri: string;
    content: string;
    score: number;
  }>;
  toolTrace: Array<{
    name: string;
    args: Record<string, unknown>;
    result: Record<string, unknown>;
  }>;
}

const SAMPLE_PROMPTS = [
  "Check subscriber SUB-419032 roaming usage and explain whether any 5G bill-shock rules apply.",
  "Evaluate claim CLM-33891B against our SIU fraud triage rubric and explain the Temporal workflow outcome.",
  "Check tower telemetry in ap-northeast-1 and summarize our 5G URLLC SLA remediation obligations.",
  "How does the platform sustain 1 million requests per hour without PostgreSQL connection exhaustion?",
];

export const RagAgentsTab: React.FC<RagAgentsTabProps> = ({ role, bearerToken, onRefreshMetrics }) => {
  const [query, setQuery] = useState<string>(SAMPLE_PROMPTS[1]);
  const [domain, setDomain] = useState<"all" | "telecom" | "insurance" | "architecture">("all");
  const [preferredProvider, setPreferredProvider] = useState<"gemini" | "openai" | "claude">("gemini");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RagResponse | null>(null);

  const runRagQuery = async (overrideQuery?: string) => {
    const activeQuery = (overrideQuery ?? query).trim();
    if (!activeQuery) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/v1/ai/rag-agent", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${bearerToken}`,
        },
        body: JSON.stringify({
          query: activeQuery,
          domain,
          preferredProvider,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.error || `Request failed with HTTP ${res.status}`);
        return;
      }
      setResult(data as RagResponse);
      onRefreshMetrics();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Network error calling RAG agent");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-white">
          01. Multi-LLM Hybrid RAG &amp; Tool-Calling Agent
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Authenticated via RS256 Bearer JWT ({role}) · Queries SQLite WAL corpus &amp; executes live Gemini 4 Hydrogen tool calls.
        </p>
      </div>

      <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <label className="space-y-1.5">
            <span className="text-slate-300 block font-medium">Knowledge Base Domain Filter</span>
            <select
              value={domain}
              onChange={(e) => setDomain(e.target.value as "all" | "telecom" | "insurance" | "architecture")}
              className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100"
            >
              <option value="all">All Domains (Telecom + Insurance + Architecture)</option>
              <option value="telecom">Telecom 5G SLA &amp; Roaming CDR</option>
              <option value="insurance">Insurance Underwriting &amp; SIU Fraud</option>
              <option value="architecture">1M RPH Distributed Architecture</option>
            </select>
          </label>

          <label className="space-y-1.5">
            <span className="text-slate-300 block font-medium">Multi-Provider Router Preference</span>
            <select
              value={preferredProvider}
              onChange={(e) => setPreferredProvider(e.target.value as "gemini" | "openai" | "claude")}
              className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100"
            >
              <option value="gemini">Gemini 4 Hydrogen (Primary Live Execution)</option>
              <option value="openai">OpenAI GPT-4o (Circuit-Breaker Failover to Gemini)</option>
              <option value="claude">Anthropic Claude 3.7 (Circuit-Breaker Failover to Gemini)</option>
            </select>
          </label>
        </div>

        <div className="flex flex-wrap gap-2">
          {SAMPLE_PROMPTS.map((sample, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => {
                setQuery(sample);
                runRagQuery(sample);
              }}
              className="px-3 py-1.5 text-xs border border-slate-700 hover:border-blue-500 text-slate-300 hover:text-white rounded-md transition-colors text-left cursor-pointer"
            >
              Preset {idx + 1}: {sample.slice(0, 52)}...
            </button>
          ))}
        </div>

        <div className="flex flex-col sm:flex-row gap-3">
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask about subscriber CDRs, insurance claims, fraud rules, or tower telemetry..."
            className="flex-1 bg-[#090D16] border border-slate-700 rounded-md px-4 py-2.5 text-sm text-white focus:outline-none focus:border-blue-500"
          />
          <button
            type="button"
            disabled={loading || !bearerToken}
            onClick={() => runRagQuery()}
            className="px-5 py-2.5 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            {loading ? "Retrieving & Reasoning..." : "Run RAG Agent"}
          </button>
        </div>

        {error && (
          <div className="bg-red-950/50 border border-red-800 rounded-md p-3 text-xs text-red-200">
            Agent Execution Error: {error}
          </div>
        )}
      </div>

      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3 text-xs">
              <span className="font-display font-semibold text-white text-sm">Synthesized Adjudication Response</span>
              <span className="font-mono-tabular text-sky-400">
                {result.modelExecuted} · {result.embeddingMode} · {result.durationMs}ms
              </span>
            </div>
            <div className="text-sm text-slate-200 leading-relaxed whitespace-pre-wrap">{result.answer}</div>

            {result.toolTrace.length > 0 && (
              <div className="pt-4 border-t border-slate-800 space-y-3">
                <div className="text-xs font-medium text-slate-300">
                  Executed Tool-Calling Trace ({result.toolTrace.length})
                </div>
                <div className="space-y-2">
                  {result.toolTrace.map((t, idx) => (
                    <div key={idx} className="bg-[#090D16] border border-slate-800 rounded-md p-3 text-xs space-y-1.5">
                      <div className="font-mono-tabular text-emerald-400">
                        fn: {t.name}({JSON.stringify(t.args)})
                      </div>
                      <pre className="font-mono-tabular text-slate-400 overflow-x-auto">
                        {JSON.stringify(t.result, null, 2)}
                      </pre>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
            <div className="text-sm font-display font-semibold text-white border-b border-slate-800 pb-3">
              Retrieved Vector Chunks
            </div>
            <div className="space-y-4">
              {result.retrievedChunks.map((chunk, idx) => (
                <div key={chunk.chunkId} className="space-y-1.5 pb-3 border-b border-slate-800/70 last:border-b-0">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-mono-tabular text-sky-400">
                      [{idx + 1}] {chunk.domain}
                    </span>
                    <span className="font-mono-tabular text-slate-400">score {chunk.score}</span>
                  </div>
                  <div className="text-xs font-medium text-white">{chunk.title}</div>
                  <p className="text-xs text-slate-400 leading-relaxed">{chunk.content}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
