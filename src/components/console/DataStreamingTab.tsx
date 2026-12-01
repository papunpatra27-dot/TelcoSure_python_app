import React, { useCallback, useEffect, useState } from "react";
import type { RoleName } from "../../types/platform";

interface DataStreamingTabProps {
  role: RoleName;
  bearerToken: string;
  onRefreshMetrics: () => void;
}

export const DataStreamingTab: React.FC<DataStreamingTabProps> = ({ role, bearerToken, onRefreshMetrics }) => {
  const [routingKey, setRoutingKey] = useState("SUB-884210");
  const [hashResult, setHashResult] = useState<{
    routingKey: string;
    partition: number;
    postgresShard: number;
    ringPositionHex: string;
    partitionCount: number;
  } | null>({
    routingKey: "SUB-884210",
    partition: 11,
    postgresShard: 2,
    ringPositionHex: "7a91c04f18b2",
    partitionCount: 32,
  });

  const [claimForm, setClaimForm] = useState({
    policyId: "POL-AUTO33891",
    claimType: "AUTO",
    claimedAmountUsd: 88500,
    incidentSummary: "Vehicle stolen from commuter parking deck overnight with dashcam offline.",
  });
  const [sagaOutput, setSagaOutput] = useState<{
    claim: { claimId: string; status: string; fraudRiskScore: number; temporalWorkflowId: string };
    temporalSteps: Array<{ activity: string; status: string; score?: number }>;
  } | null>(null);
  const [sagaError, setSagaError] = useState<string | null>(null);
  const [sagaLoading, setSagaLoading] = useState(false);

  const [persistedClaims, setPersistedClaims] = useState<Array<Record<string, unknown>>>([]);
  const [persistedCdrs, setPersistedCdrs] = useState<Array<Record<string, unknown>>>([]);
  const [activeStore, setActiveStore] = useState<"postgres" | "mysql" | "mongodb" | "redis" | "druid">("postgres");

  const loadPersistedRows = useCallback(async () => {
    if (!bearerToken) return;
    try {
      const [cRes, cdrRes] = await Promise.all([
        fetch("/api/v1/insurance/claims", { headers: { Authorization: `Bearer ${bearerToken}` } }),
        fetch("/api/v1/telecom/cdrs", { headers: { Authorization: `Bearer ${bearerToken}` } }),
      ]);
      if (cRes.ok) {
        const cData = await cRes.json();
        setPersistedClaims(cData.claims ?? []);
      }
      if (cdrRes.ok) {
        const cdrData = await cdrRes.json();
        setPersistedCdrs(cdrData.cdrs ?? []);
      }
    } catch {
      // ignore transient error
    }
  }, [bearerToken]);

  useEffect(() => {
    loadPersistedRows();
  }, [loadPersistedRows]);

  const runHashPreview = async () => {
    const res = await fetch("/api/v1/kafka/hash-preview", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${bearerToken}`,
      },
      body: JSON.stringify({ routingKey }),
    });
    if (res.ok) {
      setHashResult(await res.json());
      onRefreshMetrics();
    }
  };

  const runTemporalSaga = async () => {
    setSagaLoading(true);
    setSagaError(null);
    try {
      const res = await fetch("/api/v1/insurance/claims/adjudicate", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${bearerToken}`,
        },
        body: JSON.stringify(claimForm),
      });
      const data = await res.json();
      if (!res.ok) {
        setSagaError(data.error || "Claim submission failed");
        return;
      }
      setSagaOutput(data);
      await loadPersistedRows();
      onRefreshMetrics();
    } finally {
      setSagaLoading(false);
    }
  };

  const STORE_SNIPPETS: Record<typeof activeStore, { title: string; roleNote: string; snippet: string }> = {
    postgres: {
      title: "PostgreSQL 16 + pgvector + Partitioned CDRs",
      roleNote: "Monthly RANGE partitions + BRIN + partial anomaly index + HNSW 768-dim embeddings",
      snippet: `CREATE TABLE telecom_cdr_events (
  event_id VARCHAR(64) NOT NULL,
  subscriber_id VARCHAR(64) NOT NULL,
  recorded_at TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (event_id, recorded_at)
) PARTITION BY RANGE (recorded_at);`,
    },
    mysql: {
      title: "Aurora MySQL 8 — Double-Entry Billing Ledger",
      roleNote: "ACID financial payouts & telecom MRC invoicing · Routed via Django PolyglotReplicaRouter",
      snippet: `CREATE TABLE billing_ledger_entries (
  ledger_id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  idempotency_key VARCHAR(96) NOT NULL,
  debit_account VARCHAR(32) NOT NULL,
  credit_account VARCHAR(32) NOT NULL,
  amount_cents BIGINT NOT NULL,
  UNIQUE KEY uq_ledger_idempotency (idempotency_key)
) ENGINE=InnoDB;`,
    },
    mongodb: {
      title: "MongoDB 8 — Claim Evidence Store",
      roleNote: "Schema-validated BSON bundles for adjuster photos, PDF police reports, and telematics pcaps",
      snippet: `db.claim_evidence_bundles.createIndex({ claim_id: 1 }, { unique: true });
db.claim_evidence_bundles.createIndex({ policy_id: 1, created_at: -1 });`,
    },
    redis: {
      title: "Redis Cluster 7.4 — Atomic Lua Sliding Window & Pub/Sub",
      roleNote: "Zero race-condition rate limiting at 1,500+ RPS + 500ms roaming cap policy events",
      snippet: `ZREMRANGEBYSCORE rl:sliding:sub:path 0 (now_ms - 60000)
ZCARD rl:sliding:sub:path
ZADD rl:sliding:sub:path now_ms request_uuid`,
    },
    druid: {
      title: "Apache Druid — Sub-Second OLAP Rollup from Kafka",
      roleNote: "Ingests telecom.cdr.raw.v1 at minute granularity for NOC tower latency & billing heatmaps",
      snippet: `SELECT TIME_FLOOR(__time, 'PT1M') AS minute_bucket, region_code, SUM(cdr_count) AS total_cdrs
FROM "telecom_cdr_realtime" GROUP BY 1, 2 ORDER BY total_cdrs DESC;`,
    },
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-semibold text-white">
          01. Polyglot Data Stores, Kafka Consistent Hashing &amp; Temporal Sagas
        </h1>
        <p className="text-xs text-slate-400 mt-1">
          Persisted in SQLite WAL (.telcosure-data/telcosure.db) · Role-masked live queries ({role}).
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
          <div>
            <h2 className="font-display text-base font-semibold text-white">
              Kafka Consistent-Hash Ring (32 Partitions · 3 Postgres Shards)
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Guarantees strict per-subscriber CDR ordering without partition hot spots.
            </p>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={routingKey}
              onChange={(e) => setRoutingKey(e.target.value)}
              className="flex-1 bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-xs font-mono-tabular text-white"
            />
            <button
              type="button"
              disabled={!bearerToken}
              onClick={runHashPreview}
              className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              Compute Ring Slot
            </button>
          </div>

          {hashResult && (
            <div className="space-y-3">
              <div className="grid grid-cols-3 gap-3 text-xs bg-[#090D16] border border-slate-800 rounded-md p-3">
                <div>
                  <div className="text-slate-500">Kafka Partition</div>
                  <div className="font-mono-tabular text-base font-semibold text-sky-400">
                    P-{String(hashResult.partition).padStart(2, "0")} / 32
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Postgres Shard</div>
                  <div className="font-mono-tabular text-base font-semibold text-emerald-400">
                    Shard #{hashResult.postgresShard}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Ring Digest</div>
                  <div className="font-mono-tabular text-sm font-medium text-slate-200 mt-0.5">
                    0x{hashResult.ringPositionHex}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-8 gap-1.5">
                {Array.from({ length: 32 }, (_, idx) => {
                  const active = idx === hashResult.partition;
                  return (
                    <div
                      key={idx}
                      className={`py-1.5 text-center rounded text-[11px] font-mono-tabular border ${
                        active
                          ? "bg-blue-600 border-blue-400 text-white font-semibold"
                          : "bg-[#090D16] border-slate-800 text-slate-500"
                      }`}
                    >
                      P{idx}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>

        <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
          <div>
            <h2 className="font-display text-base font-semibold text-white">
              Temporal.io Claim Adjudication Saga (Persists to SQLite WAL)
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Executes reserve_claim_funds → run_ai_fraud_triage → settle_mysql_ledger / release_claim_reserve.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <label className="space-y-1">
              <span className="text-slate-300 block">Policy ID</span>
              <select
                value={claimForm.policyId}
                onChange={(e) => setClaimForm({ ...claimForm, policyId: e.target.value })}
                className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100 font-mono-tabular"
              >
                <option value="POL-AUTO33891">POL-AUTO33891 (AUTO)</option>
                <option value="POL-TELE90412">POL-TELE90412 (CYBER_TELECOM)</option>
                <option value="POL-HLTH77120">POL-HLTH77120 (HEALTH)</option>
                <option value="POL-PROP55209">POL-PROP55209 (PROPERTY)</option>
              </select>
            </label>

            <label className="space-y-1">
              <span className="text-slate-300 block">Claimed Amount (USD)</span>
              <input
                type="number"
                value={claimForm.claimedAmountUsd}
                onChange={(e) => setClaimForm({ ...claimForm, claimedAmountUsd: Number(e.target.value) })}
                className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100 font-mono-tabular"
              />
            </label>
          </div>

          <label className="block space-y-1 text-xs">
            <span className="text-slate-300 block">Incident Summary</span>
            <input
              type="text"
              value={claimForm.incidentSummary}
              onChange={(e) => setClaimForm({ ...claimForm, incidentSummary: e.target.value })}
              className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100"
            />
          </label>

          <button
            type="button"
            disabled={sagaLoading || !bearerToken}
            onClick={runTemporalSaga}
            className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            {sagaLoading ? "Executing Saga..." : "Start Claim Adjudication Workflow"}
          </button>

          {sagaError && <div className="text-xs text-red-400">{sagaError}</div>}

          {sagaOutput && (
            <div className="bg-[#090D16] border border-slate-800 rounded-md p-3 space-y-2 text-xs">
              <div className="flex justify-between font-mono-tabular">
                <span className="text-white font-semibold">{sagaOutput.claim.claimId}</span>
                <span className="text-sky-400">
                  {sagaOutput.claim.status} · Risk {sagaOutput.claim.fraudRiskScore}
                </span>
              </div>
              <div className="space-y-1">
                {sagaOutput.temporalSteps.map((st, idx) => (
                  <div key={idx} className="flex justify-between text-slate-300 font-mono-tabular">
                    <span>
                      {idx + 1}. {st.activity}
                    </span>
                    <span className={st.status === "COMPENSATED" ? "text-amber-400" : "text-emerald-400"}>
                      {st.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Live SQLite WAL Tables */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-white">Persisted Claims (SQLite WAL)</h2>
            <button
              type="button"
              onClick={loadPersistedRows}
              className="text-xs text-sky-400 hover:underline cursor-pointer"
            >
              Refresh Rows
            </button>
          </div>
          <div className="overflow-x-auto max-h-[240px]">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-2 font-medium">Claim ID</th>
                  <th className="py-2 px-2 font-medium">Status</th>
                  <th className="py-2 px-2 font-medium text-right">Amount</th>
                  <th className="py-2 pl-2 font-medium text-right">Risk (RBAC)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {persistedClaims.map((c) => (
                  <tr key={String(c.claimId)}>
                    <td className="py-2 pr-2 font-mono-tabular text-white">{String(c.claimId)}</td>
                    <td className="py-2 px-2 font-mono-tabular text-sky-400">{String(c.status)}</td>
                    <td className="py-2 px-2 text-right font-mono-tabular text-slate-300">
                      ${Number(c.claimedAmountUsd).toLocaleString()}
                    </td>
                    <td className="py-2 pl-2 text-right font-mono-tabular text-slate-300">
                      {c.fraudRiskScore === null ? "[MASKED]" : String(c.fraudRiskScore)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold text-white">Persisted Telecom CDRs (SQLite WAL)</h2>
            <span className="text-xs font-mono-tabular text-slate-400">{persistedCdrs.length} events</span>
          </div>
          <div className="overflow-x-auto max-h-[240px]">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-800 text-slate-400">
                  <th className="py-2 pr-2 font-medium">Event ID</th>
                  <th className="py-2 px-2 font-medium">Subscriber</th>
                  <th className="py-2 px-2 font-medium">Slice</th>
                  <th className="py-2 pl-2 font-medium text-right">Kafka Part</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {persistedCdrs.map((cdr) => (
                  <tr key={String(cdr.eventId)}>
                    <td className="py-2 pr-2 font-mono-tabular text-white">{String(cdr.eventId)}</td>
                    <td className="py-2 px-2 font-mono-tabular text-slate-300">{String(cdr.subscriberId)}</td>
                    <td className="py-2 px-2 font-mono-tabular text-sky-400">{String(cdr.sliceType)}</td>
                    <td className="py-2 pl-2 text-right font-mono-tabular text-emerald-400">P-{String(cdr.partition)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Polyglot Storage Matrix */}
      <section className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
          <h2 className="font-display text-lg font-semibold text-white">02. SQL &amp; NoSQL Storage Architecture</h2>
          <div className="flex flex-wrap gap-1 p-1 bg-[#090D16] border border-slate-800 rounded-lg">
            {(
              [
                { id: "postgres", label: "PostgreSQL + pgvector" },
                { id: "mysql", label: "MySQL Ledger" },
                { id: "mongodb", label: "MongoDB Evidence" },
                { id: "redis", label: "Redis Cluster" },
                { id: "druid", label: "Apache Druid" },
              ] as const
            ).map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setActiveStore(s.id)}
                className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                  activeStore === s.id ? "bg-blue-600 text-white" : "text-slate-400 hover:text-white"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-2">
          <div className="text-sm font-semibold text-white">{STORE_SNIPPETS[activeStore].title}</div>
          <div className="text-xs text-slate-400">{STORE_SNIPPETS[activeStore].roleNote}</div>
          <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-xs font-mono-tabular text-slate-300 overflow-x-auto">
            {STORE_SNIPPETS[activeStore].snippet}
          </pre>
        </div>
      </section>
    </div>
  );
};
