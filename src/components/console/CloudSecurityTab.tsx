import React, { useCallback, useEffect, useState } from "react";
import type { RoleName } from "../../types/platform";

interface CloudSecurityTabProps {
  role: RoleName;
  bearerToken: string;
  onRefreshMetrics: () => void;
}

interface BenchmarkSummary {
  totalRequests: number;
  succeeded: number;
  rateLimited429: number;
  elapsedMs: number;
  achievedRps: number;
  extrapolatedRph: number;
  p50Ms: number;
  p95Ms: number;
  p99Ms: number;
}

const RBAC_MATRIX = [
  { role: "platform_admin", rateLimit: "120 / 30s", ingestCdr: "Allowed", submitClaim: "Allowed", imsiHash: "Visible", fraudScore: "Visible", internalReserve: "Visible" },
  { role: "underwriter_lead", rateLimit: "60 / 30s", ingestCdr: "Denied (403)", submitClaim: "Allowed", imsiHash: "Masked", fraudScore: "Visible", internalReserve: "Visible" },
  { role: "claims_adjuster", rateLimit: "45 / 30s", ingestCdr: "Denied (403)", submitClaim: "Allowed", imsiHash: "Masked", fraudScore: "Visible", internalReserve: "Masked" },
  { role: "telecom_noc", rateLimit: "60 / 30s", ingestCdr: "Allowed", submitClaim: "Denied (403)", imsiHash: "Visible", fraudScore: "Masked", internalReserve: "Masked" },
  { role: "customer_readonly", rateLimit: "15 / 30s", ingestCdr: "Denied (403)", submitClaim: "Allowed", imsiHash: "Masked", fraudScore: "Masked", internalReserve: "Masked" },
];

export const CloudSecurityTab: React.FC<CloudSecurityTabProps> = ({ role, bearerToken, onRefreshMetrics }) => {
  const [burstSize, setBurstSize] = useState<number>(60);
  const [concurrency, setConcurrency] = useState<number>(12);
  const [running, setRunning] = useState(false);
  const [bench, setBench] = useState<BenchmarkSummary | null>(null);
  const [promText, setPromText] = useState<string>("");

  const fetchPrometheusMetrics = useCallback(async () => {
    try {
      const res = await fetch("/metrics");
      if (res.ok) {
        setPromText(await res.text());
      }
    } catch {
      // ignore
    }
  }, []);

  useEffect(() => {
    fetchPrometheusMetrics();
  }, [fetchPrometheusMetrics]);

  const runLiveLoadBenchmark = async () => {
    setRunning(true);
    try {
      const latencies: number[] = [];
      let succeeded = 0;
      let rateLimited429 = 0;
      let nextIdx = 0;
      const t0 = performance.now();

      const worker = async () => {
        while (nextIdx < burstSize) {
          const current = nextIdx++;
          const reqStart = performance.now();
          const url = current % 3 === 0 ? "/api/v1/health" : "/api/v1/insurance/claims";
          const res = await fetch(url, {
            headers: { Authorization: `Bearer ${bearerToken}` },
          });
          latencies.push(performance.now() - reqStart);
          if (res.status === 429) rateLimited429++;
          else if (res.ok) succeeded++;
        }
      };

      await Promise.all(Array.from({ length: concurrency }, () => worker()));
      const elapsedMs = performance.now() - t0;
      latencies.sort((a, b) => a - b);

      const pct = (p: number) => latencies[Math.min(latencies.length - 1, Math.floor(latencies.length * p))] ?? 0;
      const achievedRps = (burstSize / elapsedMs) * 1000;

      setBench({
        totalRequests: burstSize,
        succeeded,
        rateLimited429,
        elapsedMs: Number(elapsedMs.toFixed(1)),
        achievedRps: Number(achievedRps.toFixed(1)),
        extrapolatedRph: Math.round(achievedRps * 3600),
        p50Ms: Number(pct(0.5).toFixed(2)),
        p95Ms: Number(pct(0.95).toFixed(2)),
        p99Ms: Number(pct(0.99).toFixed(2)),
      });
      onRefreshMetrics();
      await fetchPrometheusMetrics();
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-white">
          01. AWS EKS / GPU Infrastructure, Prometheus Metrics &amp; Live Load Benchmark
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Measure authenticated RS256 throughput, scrape live Prometheus OpenMetrics from /metrics, and inspect RBAC permissions.
        </p>
      </div>

      {/* Live Load Test Runner */}
      <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <div>
            <h2 className="font-display text-base font-semibold text-white">
              Live Authenticated Concurrency Load Benchmark
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Executes RS256-authenticated requests against /api/v1/health and /api/v1/insurance/claims under role {role}.
            </p>
          </div>
          <button
            type="button"
            disabled={running || !bearerToken}
            onClick={runLiveLoadBenchmark}
            className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            {running ? "Running Load Burst..." : `Execute ${burstSize}-Request Burst`}
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 text-xs">
          <label className="space-y-2">
            <div className="flex justify-between">
              <span className="text-slate-300">Total Requests in Burst</span>
              <span className="font-mono-tabular text-sky-400">{burstSize} requests</span>
            </div>
            <input
              type="range"
              min={20}
              max={240}
              step={20}
              value={burstSize}
              onChange={(e) => setBurstSize(Number(e.target.value))}
              className="w-full accent-blue-500 cursor-pointer"
            />
          </label>

          <label className="space-y-2">
            <div className="flex justify-between">
              <span className="text-slate-300">Concurrent Workers</span>
              <span className="font-mono-tabular text-sky-400">{concurrency} workers</span>
            </div>
            <input
              type="range"
              min={4}
              max={32}
              step={4}
              value={concurrency}
              onChange={(e) => setConcurrency(Number(e.target.value))}
              className="w-full accent-blue-500 cursor-pointer"
            />
          </label>
        </div>

        {bench && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-2">
            <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
              <div className="text-xs text-slate-400">Measured Throughput</div>
              <div className="text-lg font-semibold text-white font-mono-tabular mt-1">{bench.achievedRps} req/s</div>
              <div className="text-[11px] text-slate-500 font-mono-tabular">
                ~{bench.extrapolatedRph.toLocaleString()} req/hr single node
              </div>
            </div>
            <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
              <div className="text-xs text-slate-400">Latency p50 / p95 / p99</div>
              <div className="text-lg font-semibold text-white font-mono-tabular mt-1">
                {bench.p50Ms} / {bench.p95Ms} / {bench.p99Ms} ms
              </div>
              <div className="text-[11px] text-slate-500 font-mono-tabular">Total wall {bench.elapsedMs}ms</div>
            </div>
            <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
              <div className="text-xs text-slate-400">200 OK Responses</div>
              <div className="text-lg font-semibold text-emerald-400 font-mono-tabular mt-1">
                {bench.succeeded} / {bench.totalRequests}
              </div>
            </div>
            <div className="bg-[#090D16] border border-slate-800 rounded-md p-4">
              <div className="text-xs text-slate-400">Rate Limit 429s</div>
              <div className="text-lg font-semibold text-amber-400 font-mono-tabular mt-1">{bench.rateLimited429}</div>
              <div className="text-[11px] text-slate-500">Enforced by sliding window</div>
            </div>
          </div>
        )}
      </section>

      {/* Prometheus OpenMetrics Scrape + AWS Compute Matrix */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-white">02. Live Prometheus /metrics Scrape</h2>
            <button
              type="button"
              onClick={fetchPrometheusMetrics}
              className="text-xs text-sky-400 hover:underline cursor-pointer"
            >
              Scrape Now
            </button>
          </div>
          <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-[11px] font-mono-tabular text-slate-300 overflow-x-auto max-h-[260px]">
            {promText || "Scraping /metrics..."}
          </pre>
        </section>

        <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
          <h2 className="font-display text-base font-semibold text-white">03. AWS Cloud &amp; Container Runtime Footprint</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-3 font-medium">AWS Service</th>
                  <th className="py-2 px-3 font-medium">Instance / Config</th>
                  <th className="py-2 pl-3 font-medium">Workload</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 text-slate-200">
                <tr>
                  <td className="py-2.5 pr-3 font-medium">EKS (Compute)</td>
                  <td className="py-2.5 px-3 font-mono-tabular text-slate-300">c7i.2xlarge (6-24 nodes)</td>
                  <td className="py-2.5 pl-3 text-slate-400">FastAPI + gRPC + Apollo BFF</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-3 font-medium">EKS (GPU Nodes)</td>
                  <td className="py-2.5 px-3 font-mono-tabular text-slate-300">g5.2xlarge NVIDIA A10G</td>
                  <td className="py-2.5 pl-3 text-slate-400">Local Embeddings &amp; Reranking</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-3 font-medium">ECS Fargate</td>
                  <td className="py-2.5 px-3 font-mono-tabular text-slate-300">4 vCPU / 8 GB tasks</td>
                  <td className="py-2.5 pl-3 text-slate-400">Django Core &amp; Celery Beat</td>
                </tr>
                <tr>
                  <td className="py-2.5 pr-3 font-medium">AWS Lambda</td>
                  <td className="py-2.5 px-3 font-mono-tabular text-slate-300">Edge Authorizer (Node 22)</td>
                  <td className="py-2.5 pl-3 text-slate-400">OIDC JWT &amp; WAF Header Stamp</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* RBAC Matrix */}
      <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
        <h2 className="font-display text-base font-semibold text-white">
          04. OIDC Role-Based Endpoint &amp; Field Authorization Matrix
        </h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400">
                <th className="py-2.5 pr-4 font-medium">Role</th>
                <th className="py-2.5 px-3 font-medium">Rate Window</th>
                <th className="py-2.5 px-3 font-medium">POST CDR</th>
                <th className="py-2.5 px-3 font-medium">POST Claim</th>
                <th className="py-2.5 px-3 font-medium">Subscriber.imsiHash</th>
                <th className="py-2.5 px-3 font-medium">Claim.fraudRiskScore</th>
                <th className="py-2.5 pl-3 font-medium">Claim.internalReserveUsd</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {RBAC_MATRIX.map((row) => (
                <tr key={row.role} className={row.role === role ? "bg-blue-950/30" : ""}>
                  <td className="py-2.5 pr-4 font-mono-tabular text-white font-medium">{row.role}</td>
                  <td className="py-2.5 px-3 font-mono-tabular text-slate-300">{row.rateLimit}</td>
                  <td className="py-2.5 px-3 text-slate-300">{row.ingestCdr}</td>
                  <td className="py-2.5 px-3 text-slate-300">{row.submitClaim}</td>
                  <td className="py-2.5 px-3 text-slate-300">{row.imsiHash}</td>
                  <td className="py-2.5 px-3 text-slate-300">{row.fraudScore}</td>
                  <td className="py-2.5 pl-3 text-slate-300">{row.internalReserve}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
