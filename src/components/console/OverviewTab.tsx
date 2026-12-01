import React, { useMemo, useState } from "react";
import type { MetricsSnapshot, TraceEventItem } from "../../types/platform";

interface OverviewTabProps {
  metrics: MetricsSnapshot | null;
  liveTraces: TraceEventItem[];
  onNavigateTab: (tab: "api-lab" | "rag-agents" | "data-streaming" | "cloud-security" | "codebase") => void;
}

interface NodeSpec {
  id: string;
  title: string;
  layer: string;
  stack: string;
  responsibility: string;
}

const ARCHITECTURE_NODES: NodeSpec[] = [
  {
    id: "edge",
    title: "AWS ALB + Lambda Edge + Envoy HTTP/2",
    layer: "Ingress & Security",
    stack: "OIDC RS256 JWKS · Envoy Least-Request · TLS 1.3",
    responsibility: "Terminates TLS, validates OIDC RS256 bearer tokens against JWKS, and routes HTTP/2 gRPC + REST.",
  },
  {
    id: "fastapi",
    title: "FastAPI + grpc.aio Gateway Pods",
    layer: "Compute Tier (EKS c7i)",
    stack: "Python 3.11 · Gunicorn Uvicorn · HTTP/2 gRPC",
    responsibility: "Handles async REST/gRPC ingress, Pydantic v2 validation, and Redis Lua sliding-window rate limits.",
  },
  {
    id: "graphql",
    title: "Apollo GraphQL BFF + Prisma",
    layer: "Federated Query Layer",
    stack: "Apollo Server 4 · DataLoader · Zod · jose JWKS",
    responsibility: "Batches N+1 policy/subscriber reads, enforces depth <= 5 & complexity <= 120, masks restricted fields.",
  },
  {
    id: "django",
    title: "Django 5 Core + Read-Replica Router",
    layer: "Transactional Domain Core",
    stack: "Django ORM · DRF · PgBouncer · Aurora MySQL · Celery",
    responsibility: "Manages partitioned Postgres CDRs, Insurance Policies/Claims, MySQL double-entry ledger, and MongoDB evidence.",
  },
  {
    id: "streaming",
    title: "Kafka Consistent Ring + Druid + Temporal",
    layer: "Event & Saga Backbone",
    stack: "32 Partitions · Apache Druid · Temporal.io · PySpark",
    responsibility: "Orders per-subscriber CDRs via consistent hashing, executes durable claim sagas, rolls up minute metrics.",
  },
  {
    id: "rag",
    title: "Hybrid RAG & Multi-LLM GPU Nodes",
    layer: "AI Inference (EKS g5.2xlarge)",
    stack: "Gemini 4 · OpenAI · Claude · pgvector HNSW",
    responsibility: "Executes vector+BM25 RRF retrieval and tool-calling agents for fraud triage and 5G SLA diagnostics.",
  },
];

export const OverviewTab: React.FC<OverviewTabProps> = ({ metrics, liveTraces, onNavigateTab }) => {
  const [requestsPerHourMillions, setRequestsPerHourMillions] = useState<number>(1.0);
  const [burstMultiplier, setBurstMultiplier] = useState<number>(3.0);
  const [selectedNodeId, setSelectedNodeId] = useState<string>("fastapi");

  const capacity = useMemo(() => {
    const sustainedRps = Math.round((requestsPerHourMillions * 1_000_000) / 3600);
    const peakRps = Math.round(sustainedRps * burstMultiplier);
    const fastapiPods = Math.max(4, Math.ceil(peakRps / 140));
    const djangoWorkers = Math.max(4, Math.ceil(sustainedRps / 45));
    const gpuNodes = Math.max(1, Math.ceil(requestsPerHourMillions * 1.6));
    const pgbouncerConns = Math.min(2000, fastapiPods * 24 + djangoWorkers * 12);
    const kafkaPartitions = Math.max(16, Math.ceil(peakRps / 50) * 2);
    const redisMemoryGb = Math.max(4, Math.ceil(requestsPerHourMillions * 6));
    return {
      sustainedRps,
      peakRps,
      fastapiPods,
      djangoWorkers,
      gpuNodes,
      pgbouncerConns,
      kafkaPartitions,
      redisMemoryGb,
    };
  }, [requestsPerHourMillions, burstMultiplier]);

  const selectedNode = ARCHITECTURE_NODES.find((n) => n.id === selectedNodeId) ?? ARCHITECTURE_NODES[0];

  return (
    <div className="space-y-8">
      <section className="space-y-4">
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
          <div className="space-y-2 max-w-3xl">
            <p className="text-xs font-medium text-sky-400">
              SQLite WAL Persistence · OIDC RS256 JWKS · Live SSE Trace Stream
            </p>
            <h1 className="font-display text-2xl sm:text-3xl font-semibold tracking-tight text-white [text-wrap:balance]">
              01. Production Distributed Platform for 1M+ Requests/Hour
            </h1>
            <p className="text-sm text-slate-400 leading-relaxed">
              Live control plane backed by SQLite WAL storage, RSA-2048 OIDC authentication, Prometheus metrics scraping,
              and a complete runnable Docker/EKS Python &amp; GraphQL monorepo.
            </p>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <button
              type="button"
              onClick={() => onNavigateTab("api-lab")}
              className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Test OIDC / REST / GraphQL
            </button>
            <button
              type="button"
              onClick={() => onNavigateTab("codebase")}
              className="px-4 py-2 text-xs font-medium border border-slate-700 hover:border-slate-500 text-slate-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Browse Monorepo
            </button>
          </div>
        </div>

        {/* Real Live Telemetry KPI Strip */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="bg-[#111622] border border-slate-800 rounded-lg p-5 space-y-1.5">
            <div className="text-xs text-slate-400">Observed Gateway Requests</div>
            <div className="text-2xl font-semibold text-white font-mono-tabular">
              {metrics ? metrics.counters.totalRequestsServed.toLocaleString() : "0"}
            </div>
            <div className="text-xs text-slate-500 font-mono-tabular">
              avg {metrics?.counters.avgLatencyMs ?? 0}ms · p99 {metrics?.counters.p99LatencyMs ?? 0}ms
            </div>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-5 space-y-1.5">
            <div className="text-xs text-slate-400">SQLite WAL Records</div>
            <div className="text-2xl font-semibold text-white font-mono-tabular">
              {metrics ? `${metrics.counts.cdrs} CDRs · ${metrics.counts.claims} Claims` : "0 CDRs · 0 Claims"}
            </div>
            <div className="text-xs text-slate-500">
              {metrics?.counts.subscribers ?? 4} subscribers · {metrics?.counts.policies ?? 4} policies
            </div>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-5 space-y-1.5">
            <div className="text-xs text-slate-400">DataLoader &amp; Temporal</div>
            <div className="text-2xl font-semibold text-white font-mono-tabular">
              {metrics?.counters.dataloaderBatchesSaved ?? 0} N+1 saved
            </div>
            <div className="text-xs text-slate-500 font-mono-tabular">
              {metrics?.counters.temporalWorkflowsExecuted ?? 0} Temporal sagas run
            </div>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-5 space-y-1.5">
            <div className="text-xs text-slate-400">Security &amp; Rate Enforcement</div>
            <div className="text-2xl font-semibold text-white font-mono-tabular">
              {metrics?.counters.rateLimitRejections ?? 0} 429 · {metrics?.counters.authFailures ?? 0} 401
            </div>
            <div className="text-xs text-slate-500">Sliding-window &amp; RS256 JWKS blocks</div>
          </div>
        </div>
      </section>

      {/* Live SSE Audit Trace Tail */}
      <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
        <div className="flex items-center justify-between gap-4 border-b border-slate-800 pb-3">
          <div>
            <h2 className="font-display text-base font-semibold text-white">
              02. Live Request &amp; Audit Trace Tail (SSE + SQLite WAL)
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              Every OIDC mint, REST, GraphQL, gRPC, Temporal saga, and RAG request executed in this session appears below in real time.
            </p>
          </div>
          <span className="text-xs font-mono-tabular text-sky-400 whitespace-nowrap shrink-0">
            {liveTraces.length} recent spans
          </span>
        </div>

        <div className="overflow-x-auto max-h-[260px]">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2 pr-3 font-medium">Trace ID</th>
                <th className="py-2 px-3 font-medium">Protocol</th>
                <th className="py-2 px-3 font-medium">Endpoint</th>
                <th className="py-2 px-3 font-medium">Status</th>
                <th className="py-2 px-3 font-medium text-right">Duration</th>
                <th className="py-2 px-3 font-medium">Role</th>
                <th className="py-2 pl-3 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {liveTraces.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-4 text-slate-500 text-center">
                    No trace spans recorded yet. Trigger an API call in API Lab or RAG Agents.
                  </td>
                </tr>
              ) : (
                liveTraces.slice(0, 12).map((t, idx) => (
                  <tr key={`${t.traceId}-${idx}`} className="hover:bg-slate-800/30">
                    <td className="py-2 pr-3 font-mono-tabular text-slate-400">{t.traceId}</td>
                    <td className="py-2 px-3 font-mono-tabular text-sky-400">{t.protocol}</td>
                    <td className="py-2 px-3 font-mono-tabular text-slate-200">
                      {t.method} {t.path}
                    </td>
                    <td
                      className={`py-2 px-3 font-mono-tabular font-medium ${
                        t.statusCode >= 400 ? "text-amber-400" : "text-emerald-400"
                      }`}
                    >
                      {t.statusCode}
                    </td>
                    <td className="py-2 px-3 text-right font-mono-tabular text-slate-300">{t.durationMs} ms</td>
                    <td className="py-2 px-3 font-mono-tabular text-slate-400">{t.role}</td>
                    <td className="py-2 pl-3 text-slate-300 truncate max-w-[260px]">{t.detail}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Interactive Cluster Sizing Model */}
      <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h2 className="font-display text-lg font-semibold text-white">
              03. Target Cluster Sizing Calculator (1M+ Requests/Hour)
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Scale target hourly volume and burst factor to size EKS c7i API pods, g5 GPU nodes, PgBouncer pools, and Kafka partitions.
            </p>
          </div>
          <div className="text-xs text-slate-400 font-mono-tabular">
            {capacity.sustainedRps} req/s avg · {capacity.peakRps} req/s peak
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <label className="block space-y-2">
            <div className="flex justify-between text-xs">
              <span className="text-slate-300 font-medium">Hourly Volume Target</span>
              <span className="font-mono-tabular text-sky-400">
                {requestsPerHourMillions.toFixed(2)}M req/hr ({capacity.sustainedRps} req/s)
              </span>
            </div>
            <input
              type="range"
              min={0.25}
              max={5.0}
              step={0.25}
              value={requestsPerHourMillions}
              onChange={(e) => setRequestsPerHourMillions(parseFloat(e.target.value))}
              className="w-full accent-blue-500 cursor-pointer"
            />
          </label>

          <label className="block space-y-2">
            <div className="flex justify-between text-xs">
              <span className="text-slate-300 font-medium">Peak Burst Multiplier</span>
              <span className="font-mono-tabular text-sky-400">
                {burstMultiplier.toFixed(1)}x ({capacity.peakRps} req/s peak)
              </span>
            </div>
            <input
              type="range"
              min={1.0}
              max={6.0}
              step={0.5}
              value={burstMultiplier}
              onChange={(e) => setBurstMultiplier(parseFloat(e.target.value))}
              className="w-full accent-blue-500 cursor-pointer"
            />
          </label>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
          <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
            <div className="text-slate-400">FastAPI + gRPC Pods</div>
            <div className="text-lg font-semibold text-white font-mono-tabular mt-1">{capacity.fastapiPods} pods</div>
          </div>
          <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
            <div className="text-slate-400">Django + Celery Workers</div>
            <div className="text-lg font-semibold text-white font-mono-tabular mt-1">{capacity.djangoWorkers} workers</div>
          </div>
          <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
            <div className="text-slate-400">NVIDIA A10G GPU Nodes</div>
            <div className="text-lg font-semibold text-white font-mono-tabular mt-1">{capacity.gpuNodes} nodes</div>
          </div>
          <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
            <div className="text-slate-400">PgBouncer / Kafka / Redis</div>
            <div className="text-lg font-semibold text-white font-mono-tabular mt-1">
              {capacity.pgbouncerConns} / {capacity.kafkaPartitions}p / {capacity.redisMemoryGb}G
            </div>
          </div>
        </div>
      </section>

      {/* Interactive HLD Topology */}
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
          <h2 className="font-display text-lg font-semibold text-white">
            04. High-Level System Topology (Click Layer to Inspect)
          </h2>

          <svg
            viewBox="0 0 760 320"
            className="w-full h-auto bg-[#0B101B] border border-slate-800/80 rounded-md p-2"
            role="img"
            aria-label="TelcoSure High Level Architecture Diagram"
          >
            <defs>
              <marker id="arrowHead" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
                <polygon points="0 0, 8 3, 0 6" fill="#475569" />
              </marker>
            </defs>

            <line x1="170" y1="70" x2="215" y2="70" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrowHead)" />
            <line x1="385" y1="70" x2="435" y2="70" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrowHead)" />
            <line x1="170" y1="70" x2="215" y2="175" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrowHead)" />
            <line x1="385" y1="70" x2="435" y2="175" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrowHead)" />
            <line x1="385" y1="175" x2="435" y2="255" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrowHead)" />
            <line x1="595" y1="100" x2="595" y2="145" stroke="#475569" strokeWidth="1.5" markerEnd="url(#arrowHead)" />

            {[
              { id: "edge", x: 20, y: 38, w: 150, h: 64, label: "ALB + Envoy + OIDC", sub: "RS256 JWKS · HTTP/2" },
              { id: "fastapi", x: 218, y: 38, w: 168, h: 64, label: "FastAPI + gRPC", sub: "Redis Rate Limit · Zod" },
              { id: "graphql", x: 438, y: 38, w: 170, h: 64, label: "Apollo GraphQL BFF", sub: "DataLoader · Prisma" },
              { id: "django", x: 218, y: 145, w: 168, h: 64, label: "Django 5 Core", sub: "PgBouncer · MySQL · Mongo" },
              { id: "streaming", x: 438, y: 145, w: 170, h: 64, label: "Kafka + Druid + Temporal", sub: "Consistent Hash · Sagas" },
              { id: "rag", x: 438, y: 235, w: 170, h: 64, label: "AI RAG GPU Nodes", sub: "Gemini · OpenAI · Claude" },
            ].map((node) => {
              const active = selectedNodeId === node.id;
              return (
                <g key={node.id} onClick={() => setSelectedNodeId(node.id)} className="cursor-pointer">
                  <rect
                    x={node.x}
                    y={node.y}
                    width={node.w}
                    height={node.h}
                    rx={6}
                    fill={active ? "#172554" : "#111827"}
                    stroke={active ? "#3B82F6" : "#334155"}
                    strokeWidth={active ? 2 : 1}
                  />
                  <text
                    x={node.x + 12}
                    y={node.y + 27}
                    fill="#F8FAFC"
                    fontSize="12"
                    fontWeight="600"
                    fontFamily="Plus Jakarta Sans, sans-serif"
                  >
                    {node.label}
                  </text>
                  <text
                    x={node.x + 12}
                    y={node.y + 46}
                    fill="#94A3B8"
                    fontSize="10"
                    fontFamily="JetBrains Mono, monospace"
                  >
                    {node.sub}
                  </text>
                </g>
              );
            })}

            <rect x="20" y="145" width="150" height="154" rx="6" fill="#0F172A" stroke="#1E293B" />
            <text x="32" y="170" fill="#CBD5E1" fontSize="11" fontWeight="600" fontFamily="Plus Jakarta Sans, sans-serif">
              Observability Plane
            </text>
            <text x="32" y="194" fill="#64748B" fontSize="10" fontFamily="JetBrains Mono, monospace">
              OpenTelemetry Collector
            </text>
            <text x="32" y="214" fill="#64748B" fontSize="10" fontFamily="JetBrains Mono, monospace">
              Jaeger Distributed Traces
            </text>
            <text x="32" y="234" fill="#64748B" fontSize="10" fontFamily="JetBrains Mono, monospace">
              Prometheus /metrics
            </text>
            <text x="32" y="254" fill="#64748B" fontSize="10" fontFamily="JetBrains Mono, monospace">
              GitHub Actions CI/CD
            </text>
          </svg>
        </div>

        <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 flex flex-col justify-between space-y-5">
          <div className="space-y-4">
            <div className="text-xs font-medium text-sky-400">{selectedNode.layer}</div>
            <h3 className="font-display text-xl font-semibold text-white">{selectedNode.title}</h3>
            <div className="text-xs font-mono-tabular text-slate-300 bg-[#0B101B] border border-slate-800 rounded-md p-3">
              {selectedNode.stack}
            </div>
            <p className="text-sm text-slate-300 leading-relaxed">{selectedNode.responsibility}</p>
          </div>
          <button
            type="button"
            onClick={() => onNavigateTab("codebase")}
            className="w-full py-2 px-4 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-white rounded-md transition-colors cursor-pointer"
          >
            Inspect Service Source Code
          </button>
        </div>
      </section>
    </div>
  );
};
