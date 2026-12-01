import React, { useState } from "react";
import type { RoleName } from "../../types/platform";

interface ApiLabTabProps {
  role: RoleName;
  bearerToken: string;
  tokenClaims: Record<string, unknown> | null;
  onRefreshMetrics: () => void;
}

const GRAPHQL_PRESETS: Record<string, { label: string; query: string }> = {
  batched_claims: {
    label: "Batched Claims + Policy + Subscriber",
    query: `query AdjudicationFeed {
  claims {
    claimId
    claimType
    claimedAmountUsd
    status
    fraudRiskScore
    internalReserveUsd
    policy {
      policyId
      productLine
      coverageLimitUsd
      subscriber {
        subscriberId
        planTier
        imsiHash
      }
    }
  }
}`,
  },
  depth_attack: {
    label: "Depth Limit Guard (Depth 7)",
    query: `query ExcessiveDepth {
  claims {
    policy {
      subscriber {
        nestedL4 {
          nestedL5 {
            nestedL6 {
              nestedL7
            }
          }
        }
      }
    }
  }
}`,
  },
  complexity_attack: {
    label: "Complexity Guard (> 100)",
    query: `query HeavyMultiList {
  claims { claimId status policy { policyId productLine subscriber { subscriberId planTier homeRegion } } }
  subscribers { subscriberId msisdnMasked imsiHash planTier homeRegion usedGb sliceType }
  policies { policyId productLine coverageLimitUsd deductibleUsd active }
}`,
  },
};

export const ApiLabTab: React.FC<ApiLabTabProps> = ({ role, bearerToken, tokenClaims, onRefreshMetrics }) => {
  const [subTab, setSubTab] = useState<"rest" | "graphql" | "grpc" | "oidc">("rest");

  const [cdrForm, setCdrForm] = useState({
    subscriberId: "SUB-884210",
    towerId: "TWR-APSOUTH-042",
    regionCode: "ap-south-1",
    sliceType: "URLLC",
    durationMs: 12400,
    bytesTransferred: 3221225472,
    isRoaming: true,
  });
  const [restOutput, setRestOutput] = useState<string>("");
  const [restStatus, setRestStatus] = useState<{ code: number; rlRemaining: string; traceId: string } | null>(null);
  const [restLoading, setRestLoading] = useState(false);

  const [gqlQuery, setGqlQuery] = useState<string>(GRAPHQL_PRESETS.batched_claims.query);
  const [gqlResult, setGqlResult] = useState<string>("");
  const [gqlTelemetry, setGqlTelemetry] = useState<Record<string, unknown> | null>(null);
  const [gqlLoading, setGqlLoading] = useState(false);

  const [grpcMethod, setGrpcMethod] = useState<"GetSubscriberUsage" | "EvaluateClaimRisk" | "VerifyPolicyCoverage">(
    "EvaluateClaimRisk"
  );
  const [grpcPayloadText, setGrpcPayloadText] = useState<string>(
    JSON.stringify(
      {
        claim_id: "CLM-88219Z",
        policy_id: "POL-AUTO33891",
        claimed_amount_usd: 92000,
        incident_summary: "Vehicle stolen from airport parking garage.",
      },
      null,
      2
    )
  );
  const [grpcResult, setGrpcResult] = useState<string>("");
  const [grpcLoading, setGrpcLoading] = useState(false);

  const [oidcOutput, setOidcOutput] = useState<string>("");

  const runRestIngest = async () => {
    setRestLoading(true);
    try {
      const res = await fetch("/api/v1/telecom/cdrs/ingest", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${bearerToken}`,
        },
        body: JSON.stringify(cdrForm),
      });
      const data = await res.json();
      setRestStatus({
        code: res.status,
        rlRemaining: res.headers.get("X-RateLimit-Remaining") ?? "-",
        traceId: res.headers.get("X-Trace-Id") ?? "-",
      });
      setRestOutput(JSON.stringify(data, null, 2));
      onRefreshMetrics();
    } finally {
      setRestLoading(false);
    }
  };

  const runBurstRateLimitTest = async () => {
    setRestLoading(true);
    try {
      let lastRes: Response | null = null;
      let lastData: unknown = null;
      let hit429At = 0;
      for (let i = 1; i <= 18; i++) {
        const res = await fetch("/api/v1/telecom/cdrs", {
          headers: { Authorization: `Bearer ${bearerToken}` },
        });
        lastRes = res;
        lastData = await res.json();
        if (res.status === 429) {
          hit429At = i;
          break;
        }
      }
      if (lastRes) {
        setRestStatus({
          code: lastRes.status,
          rlRemaining: lastRes.headers.get("X-RateLimit-Remaining") ?? "0",
          traceId: lastRes.headers.get("X-Trace-Id") ?? "-",
        });
        setRestOutput(
          JSON.stringify(
            {
              burstSummary: hit429At
                ? `Triggered sliding-window 429 on request #${hit429At} for role '${role}'`
                : `Completed 18 requests without hitting '${role}' window cap`,
              lastResponse: lastData,
            },
            null,
            2
          )
        );
      }
      onRefreshMetrics();
    } finally {
      setRestLoading(false);
    }
  };

  const runGraphql = async () => {
    setGqlLoading(true);
    try {
      const res = await fetch("/graphql", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${bearerToken}`,
        },
        body: JSON.stringify({ query: gqlQuery, variables: { limit: 6 } }),
      });
      const data = await res.json();
      setGqlTelemetry((data.extensions?.telemetry as Record<string, unknown>) ?? null);
      setGqlResult(JSON.stringify(data, null, 2));
      onRefreshMetrics();
    } finally {
      setGqlLoading(false);
    }
  };

  const handleGrpcMethodChange = (method: "GetSubscriberUsage" | "EvaluateClaimRisk" | "VerifyPolicyCoverage") => {
    setGrpcMethod(method);
    if (method === "GetSubscriberUsage") {
      setGrpcPayloadText(JSON.stringify({ subscriber_id: "SUB-419032", billing_cycle: "2026-11" }, null, 2));
    } else if (method === "VerifyPolicyCoverage") {
      setGrpcPayloadText(
        JSON.stringify({ policy_id: "POL-TELE90412", incident_date_iso: "2026-11-30", coverage_code: "5G_OUTAGE" }, null, 2)
      );
    } else {
      setGrpcPayloadText(
        JSON.stringify(
          {
            claim_id: "CLM-88219Z",
            policy_id: "POL-AUTO33891",
            claimed_amount_usd: 92000,
            incident_summary: "Vehicle stolen from airport parking garage.",
          },
          null,
          2
        )
      );
    }
  };

  const runGrpcCall = async () => {
    setGrpcLoading(true);
    try {
      let parsedPayload: Record<string, unknown> = {};
      try {
        parsedPayload = JSON.parse(grpcPayloadText);
      } catch {
        setGrpcResult(JSON.stringify({ error: "Invalid JSON in gRPC request payload" }, null, 2));
        return;
      }

      const service = grpcMethod === "GetSubscriberUsage" ? "TelecomGatewayService" : "InsuranceClaimsService";
      const res = await fetch("/api/v1/grpc/invoke", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${bearerToken}`,
        },
        body: JSON.stringify({ service, method: grpcMethod, payload: parsedPayload }),
      });
      const data = await res.json();
      setGrpcResult(JSON.stringify(data, null, 2));
      onRefreshMetrics();
    } finally {
      setGrpcLoading(false);
    }
  };

  const inspectJwks = async () => {
    const res = await fetch("/.well-known/jwks.json");
    const data = await res.json();
    setOidcOutput(JSON.stringify(data, null, 2));
  };

  const sendTamperedJwt = async () => {
    const tampered = `${bearerToken.slice(0, -6)}XXXXXX`;
    const res = await fetch("/api/v1/insurance/claims", {
      headers: { Authorization: `Bearer ${tampered}` },
    });
    const data = await res.json();
    setOidcOutput(JSON.stringify({ httpStatus: res.status, response: data }, null, 2));
    onRefreshMetrics();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-semibold text-white">
            01. Authenticated REST, GraphQL DataLoader, gRPC &amp; OIDC Lab
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Verified RS256 Bearer Principal: <span className="font-mono-tabular text-sky-400">{role}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1 p-1 bg-[#111622] border border-slate-800 rounded-lg self-start">
          {(
            [
              { id: "rest", label: "REST & Zod" },
              { id: "graphql", label: "GraphQL + DataLoader" },
              { id: "grpc", label: "gRPC Proto3" },
              { id: "oidc", label: "OIDC RS256 / JWKS" },
            ] as const
          ).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setSubTab(t.id)}
              className={`px-3 py-1.5 text-xs font-medium rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                subTab === t.id ? "bg-blue-600 text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              {t.label}
            </button>
          ))}
        </div>
      </div>

      {subTab === "rest" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
            <div>
              <h2 className="font-display text-base font-semibold text-white">POST /api/v1/telecom/cdrs/ingest</h2>
              <p className="text-xs text-slate-400 mt-1">
                Persists to SQLite WAL · Validated with Zod · Enforces RS256 JWT + RBAC + 30s sliding-window rate limits.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <label className="space-y-1.5">
                <span className="text-slate-300 block">Subscriber ID</span>
                <input
                  type="text"
                  value={cdrForm.subscriberId}
                  onChange={(e) => setCdrForm({ ...cdrForm, subscriberId: e.target.value })}
                  className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100 font-mono-tabular"
                />
              </label>

              <label className="space-y-1.5">
                <span className="text-slate-300 block">Cell Tower ID</span>
                <input
                  type="text"
                  value={cdrForm.towerId}
                  onChange={(e) => setCdrForm({ ...cdrForm, towerId: e.target.value })}
                  className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100 font-mono-tabular"
                />
              </label>

              <label className="space-y-1.5">
                <span className="text-slate-300 block">AWS Region</span>
                <select
                  value={cdrForm.regionCode}
                  onChange={(e) => setCdrForm({ ...cdrForm, regionCode: e.target.value })}
                  className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100"
                >
                  <option value="ap-south-1">ap-south-1</option>
                  <option value="us-east-1">us-east-1</option>
                  <option value="eu-west-1">eu-west-1</option>
                  <option value="ap-northeast-1">ap-northeast-1</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="text-slate-300 block">5G Slice</span>
                <select
                  value={cdrForm.sliceType}
                  onChange={(e) => setCdrForm({ ...cdrForm, sliceType: e.target.value })}
                  className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100"
                >
                  <option value="URLLC">URLLC</option>
                  <option value="eMBB">eMBB</option>
                  <option value="mMTC">mMTC</option>
                </select>
              </label>

              <label className="space-y-1.5">
                <span className="text-slate-300 block">Bytes Transferred</span>
                <input
                  type="number"
                  value={cdrForm.bytesTransferred}
                  onChange={(e) => setCdrForm({ ...cdrForm, bytesTransferred: Number(e.target.value) })}
                  className="w-full bg-[#090D16] border border-slate-700 rounded-md px-3 py-2 text-slate-100 font-mono-tabular"
                />
              </label>

              <label className="flex items-center gap-2 pt-6 text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={cdrForm.isRoaming}
                  onChange={(e) => setCdrForm({ ...cdrForm, isRoaming: e.target.checked })}
                  className="accent-blue-500"
                />
                <span>International Roaming</span>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="button"
                disabled={restLoading || !bearerToken}
                onClick={runRestIngest}
                className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                {restLoading ? "Sending..." : "Ingest CDR Event"}
              </button>
              <button
                type="button"
                disabled={restLoading || !bearerToken}
                onClick={runBurstRateLimitTest}
                className="px-4 py-2 text-xs font-medium border border-slate-700 hover:border-amber-500/70 text-slate-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
              >
                Trigger 18-Req Burst Rate Limit
              </button>
            </div>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-200">HTTP Response &amp; Headers</span>
              {restStatus && (
                <span className="font-mono-tabular text-slate-400">
                  HTTP {restStatus.code} · Remaining {restStatus.rlRemaining} · Trace {restStatus.traceId}
                </span>
              )}
            </div>
            <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-xs font-mono-tabular text-slate-300 overflow-x-auto min-h-[260px] max-h-[360px]">
              {restOutput || "Execute a REST request or burst test to inspect Zod validation, Kafka consistent-hash routing, and rate-limit headers."}
            </pre>
          </div>
        </div>
      )}

      {subTab === "graphql" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
            <div className="flex flex-wrap gap-2">
              {Object.entries(GRAPHQL_PRESETS).map(([key, preset]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setGqlQuery(preset.query)}
                  className="px-3 py-1.5 text-xs border border-slate-700 hover:border-blue-500 text-slate-200 rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                >
                  {preset.label}
                </button>
              ))}
            </div>

            <textarea
              value={gqlQuery}
              onChange={(e) => setGqlQuery(e.target.value)}
              rows={13}
              className="w-full bg-[#090D16] border border-slate-700 rounded-md p-3 text-xs font-mono-tabular text-slate-100 focus:outline-none focus:border-blue-500"
            />

            <button
              type="button"
              disabled={gqlLoading || !bearerToken}
              onClick={runGraphql}
              className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              {gqlLoading ? "Executing..." : "Execute GraphQL Query"}
            </button>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-medium text-slate-200">Resolver Output &amp; DataLoader Telemetry</span>
              {gqlTelemetry && (
                <span className="font-mono-tabular text-sky-400">
                  Depth {String(gqlTelemetry.queryDepth)}/{String(gqlTelemetry.maxDepth)} · Complexity{" "}
                  {String(gqlTelemetry.queryComplexity)}/{String(gqlTelemetry.maxComplexity)} · Batches{" "}
                  {String(gqlTelemetry.dataloaderBatches)} · Saved {String(gqlTelemetry.unbatchedQueriesAvoided)} N+1
                </span>
              )}
            </div>
            <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-xs font-mono-tabular text-slate-300 overflow-x-auto min-h-[300px] max-h-[380px]">
              {gqlResult || "Run a query to execute SQLite IN-clause DataLoader batching and RBAC field-level masking."}
            </pre>
          </div>
        </div>
      )}

      {subTab === "grpc" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
            <div>
              <h2 className="font-display text-base font-semibold text-white">telcosure.v1 Proto3 RPC Tester</h2>
              <p className="text-xs text-slate-400 mt-1">
                Executes authenticated service methods defined in protos/telcosure.proto against SQLite WAL state.
              </p>
            </div>

            <div className="flex flex-wrap gap-2">
              {(["EvaluateClaimRisk", "GetSubscriberUsage", "VerifyPolicyCoverage"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => handleGrpcMethodChange(m)}
                  className={`px-3 py-1.5 text-xs rounded-md border transition-colors whitespace-nowrap shrink-0 cursor-pointer ${
                    grpcMethod === m
                      ? "bg-blue-600 border-blue-500 text-white"
                      : "border-slate-700 text-slate-300 hover:border-slate-500"
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            <textarea
              value={grpcPayloadText}
              onChange={(e) => setGrpcPayloadText(e.target.value)}
              rows={9}
              className="w-full bg-[#090D16] border border-slate-700 rounded-md p-3 text-xs font-mono-tabular text-slate-100 focus:outline-none focus:border-blue-500"
            />

            <button
              type="button"
              disabled={grpcLoading || !bearerToken}
              onClick={runGrpcCall}
              className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-white rounded-md transition-colors whitespace-nowrap shrink-0 cursor-pointer"
            >
              {grpcLoading ? "Invoking RPC..." : `Invoke ${grpcMethod}`}
            </button>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
            <div className="text-xs font-medium text-slate-200">gRPC Frame Response</div>
            <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-xs font-mono-tabular text-slate-300 overflow-x-auto min-h-[280px] max-h-[360px]">
              {grpcResult || "Invoke an RPC method to inspect structured Protobuf response and latency."}
            </pre>
          </div>
        </div>
      )}

      {subTab === "oidc" && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-4">
            <div>
              <h2 className="font-display text-base font-semibold text-white">Active RS256 OIDC JWT &amp; Claims</h2>
              <p className="text-xs text-slate-400 mt-1">
                Signed on server startup with RSA-2048 private key and verified on every request via public JWKS.
              </p>
            </div>
            <div className="bg-[#090D16] border border-slate-800 rounded-md p-3 text-[11px] font-mono-tabular text-sky-400 break-all max-h-[110px] overflow-y-auto">
              {bearerToken || "Minting JWT..."}
            </div>
            <pre className="bg-[#090D16] border border-slate-800 rounded-md p-3 text-xs font-mono-tabular text-slate-300 overflow-x-auto">
              {JSON.stringify(tokenClaims, null, 2)}
            </pre>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                onClick={inspectJwks}
                className="px-4 py-2 text-xs font-medium bg-blue-600 hover:bg-blue-500 text-white rounded-md transition-colors cursor-pointer"
              >
                Fetch /.well-known/jwks.json
              </button>
              <button
                type="button"
                onClick={sendTamperedJwt}
                className="px-4 py-2 text-xs font-medium border border-red-700/70 hover:border-red-500 text-red-200 rounded-md transition-colors cursor-pointer"
              >
                Send Tampered JWT (Verify 401)
              </button>
            </div>
          </div>

          <div className="bg-[#111622] border border-slate-800 rounded-lg p-6 space-y-3">
            <div className="text-xs font-medium text-slate-200">JWKS / Verification Output</div>
            <pre className="bg-[#090D16] border border-slate-800 rounded-md p-4 text-xs font-mono-tabular text-slate-300 overflow-x-auto min-h-[280px] max-h-[380px]">
              {oidcOutput || "Fetch the RSA-2048 public JWKS or test sending a tampered JWT signature."}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
};
