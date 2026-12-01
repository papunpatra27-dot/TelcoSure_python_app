import React, { useCallback, useEffect, useState } from "react";
import { ApiLabTab } from "./components/console/ApiLabTab";
import { CloudSecurityTab } from "./components/console/CloudSecurityTab";
import { CodebaseTab } from "./components/console/CodebaseTab";
import { DataStreamingTab } from "./components/console/DataStreamingTab";
import { OverviewTab } from "./components/console/OverviewTab";
import { RagAgentsTab } from "./components/console/RagAgentsTab";
import type { BlueprintFile, ConsoleTab, MetricsSnapshot, RoleName, TraceEventItem } from "./types/platform";
import { createZipBlob, triggerFileDownload } from "./utils/zipBuilder";

const NAV_ITEMS: Array<{ id: ConsoleTab; label: string; group: string }> = [
  { id: "overview", label: "Architecture & Capacity", group: "System Design" },
  { id: "api-lab", label: "API, gRPC & GraphQL", group: "Ingress & BFF" },
  { id: "rag-agents", label: "AI RAG & Tool Agents", group: "ML & LLM" },
  { id: "data-streaming", label: "Data, Kafka & Temporal", group: "Storage & Events" },
  { id: "cloud-security", label: "Cloud, Security & Load", group: "Infra & RBAC" },
  { id: "codebase", label: "Python Codebase", group: "Repository" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState<ConsoleTab>("overview");
  const [role, setRole] = useState<RoleName>("platform_admin");
  const [bearerToken, setBearerToken] = useState<string>("");
  const [tokenClaims, setTokenClaims] = useState<Record<string, unknown> | null>(null);
  const [metrics, setMetrics] = useState<MetricsSnapshot | null>(null);
  const [liveTraces, setLiveTraces] = useState<TraceEventItem[]>([]);
  const [blueprintFiles, setBlueprintFiles] = useState<BlueprintFile[]>([]);
  const [blueprintLoading, setBlueprintLoading] = useState(true);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const mintTokenForRole = useCallback(async (targetRole: RoleName) => {
    try {
      const res = await fetch("/api/v1/auth/token", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role: targetRole }),
      });
      if (res.ok) {
        const data = await res.json();
        setBearerToken(data.accessToken);
        setTokenClaims(data.claims);
      }
    } catch {
      // ignore transient boot error
    }
  }, []);

  const refreshMetrics = useCallback(async () => {
    try {
      const res = await fetch("/api/v1/telemetry/summary");
      if (res.ok) {
        const data = (await res.json()) as MetricsSnapshot;
        setMetrics(data);
        if (Array.isArray(data.recentTraces)) {
          setLiveTraces(data.recentTraces);
        }
      }
    } catch {
      // Non-fatal
    }
  }, []);

  useEffect(() => {
    mintTokenForRole(role);
  }, [role, mintTokenForRole]);

  useEffect(() => {
    refreshMetrics();
    fetch("/api/v1/blueprint/files")
      .then((r) => r.json())
      .then((data) => {
        if (Array.isArray(data?.files)) {
          setBlueprintFiles(data.files);
        }
      })
      .finally(() => setBlueprintLoading(false));

    const es = new EventSource("/api/v1/telemetry/stream");
    es.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data);
        if (payload.connected && Array.isArray(payload.recent)) {
          setLiveTraces(payload.recent);
        } else if (payload.traceId) {
          setLiveTraces((prev) => [payload as TraceEventItem, ...prev].slice(0, 30));
        }
      } catch {
        // ignore malformed SSE frame
      }
    };
    return () => es.close();
  }, [refreshMetrics]);

  const handleDownloadZip = () => {
    if (blueprintFiles.length === 0) return;
    const blob = createZipBlob(
      blueprintFiles.map((f) => ({
        path: `telcosure-backend-suite/${f.path}`,
        content: f.content,
      }))
    );
    triggerFileDownload(blob, "telcosure-backend-suite.zip");
  };

  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab) ?? NAV_ITEMS[0];

  return (
    <div className="min-h-screen bg-[#090D16] text-slate-100 flex">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col lg:w-[252px] shrink-0 bg-[#0B101B] border-r border-slate-800/90">
        <div className="h-16 px-6 flex items-center border-b border-slate-800/90">
          <span className="font-display text-base font-semibold tracking-tight text-white whitespace-nowrap shrink-0">
            TelcoSure Platform
          </span>
        </div>

        <nav className="flex-1 p-4 space-y-1" aria-label="Platform Navigation">
          {NAV_ITEMS.map((item) => {
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveTab(item.id)}
                className={`w-full text-left px-3 py-2.5 rounded-md text-xs font-medium transition-colors flex flex-col gap-0.5 cursor-pointer ${
                  active
                    ? "bg-blue-600/15 text-white border border-blue-500/40"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/40 border border-transparent"
                }`}
              >
                <span className="whitespace-nowrap truncate">{item.label}</span>
                <span className="text-[11px] text-slate-500 font-normal">{item.group}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/90 text-xs text-slate-400 space-y-2">
          <div className="flex items-center justify-between">
            <span className="font-medium text-slate-300">OIDC RS256 Principal</span>
            <span className="font-mono-tabular text-[11px] text-emerald-400">
              {bearerToken ? "JWT Active" : "Minting"}
            </span>
          </div>
          <label className="block">
            <span className="sr-only">Select RBAC Role</span>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as RoleName)}
              className="w-full bg-[#090D16] border border-slate-700 rounded-md px-2.5 py-2 text-xs font-mono-tabular text-slate-100 focus:outline-none focus:border-blue-500"
            >
              <option value="platform_admin">platform_admin</option>
              <option value="underwriter_lead">underwriter_lead</option>
              <option value="claims_adjuster">claims_adjuster</option>
              <option value="telecom_noc">telecom_noc</option>
              <option value="customer_readonly">customer_readonly</option>
            </select>
          </label>
          <div className="text-[11px] text-slate-500 leading-snug">
            Switching role mints a new RSA-2048 signed JWT verified via /.well-known/jwks.json.
          </div>
        </div>
      </aside>

      {/* Main Content Shell */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 px-4 sm:px-8 border-b border-slate-800/90 bg-[#0B101B]/95 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(!mobileNavOpen)}
              className="lg:hidden px-3 py-1.5 text-xs border border-slate-700 rounded-md text-slate-200 whitespace-nowrap shrink-0 cursor-pointer"
            >
              Menu
            </button>
            <div className="text-xs sm:text-sm text-slate-400 truncate">
              <span>TelcoSure</span>
              <span className="mx-2 text-slate-600">/</span>
              <span className="text-white font-medium">{activeNav.label}</span>
            </div>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <select
              aria-label="OIDC Role Context"
              value={role}
              onChange={(e) => setRole(e.target.value as RoleName)}
              className="lg:hidden bg-[#090D16] border border-slate-700 rounded-md px-2.5 py-1.5 text-xs font-mono-tabular text-slate-100"
            >
              <option value="platform_admin">platform_admin</option>
              <option value="underwriter_lead">underwriter_lead</option>
              <option value="claims_adjuster">claims_adjuster</option>
              <option value="telecom_noc">telecom_noc</option>
              <option value="customer_readonly">customer_readonly</option>
            </select>
            <button
              type="button"
              onClick={handleDownloadZip}
              disabled={blueprintFiles.length === 0}
              className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Download Backend ZIP
            </button>
          </div>
        </header>

        {mobileNavOpen && (
          <div className="lg:hidden bg-[#0B101B] border-b border-slate-800 px-4 py-3 grid grid-cols-2 gap-2">
            {NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setActiveTab(item.id);
                  setMobileNavOpen(false);
                }}
                className={`px-3 py-2 rounded-md text-xs font-medium text-left cursor-pointer ${
                  activeTab === item.id ? "bg-blue-600 text-white" : "bg-[#111622] text-slate-300"
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>
        )}

        <main className="flex-1 p-4 sm:p-8 max-w-[1280px] w-full mx-auto">
          {activeTab === "overview" && (
            <OverviewTab
              metrics={metrics}
              liveTraces={liveTraces}
              onNavigateTab={(tab) => setActiveTab(tab)}
            />
          )}
          {activeTab === "api-lab" && (
            <ApiLabTab
              role={role}
              bearerToken={bearerToken}
              tokenClaims={tokenClaims}
              onRefreshMetrics={refreshMetrics}
            />
          )}
          {activeTab === "rag-agents" && (
            <RagAgentsTab role={role} bearerToken={bearerToken} onRefreshMetrics={refreshMetrics} />
          )}
          {activeTab === "data-streaming" && (
            <DataStreamingTab role={role} bearerToken={bearerToken} onRefreshMetrics={refreshMetrics} />
          )}
          {activeTab === "cloud-security" && (
            <CloudSecurityTab role={role} bearerToken={bearerToken} onRefreshMetrics={refreshMetrics} />
          )}
          {activeTab === "codebase" && (
            <CodebaseTab
              files={blueprintFiles}
              loading={blueprintLoading}
              onDownloadZip={handleDownloadZip}
            />
          )}
        </main>
      </div>
    </div>
  );
}
