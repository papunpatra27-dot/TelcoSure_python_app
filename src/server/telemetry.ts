import type { Response } from "express";
import { db } from "./sqliteDb.ts";

export interface TraceEvent {
  id?: number;
  traceId: string;
  protocol: "REST" | "GraphQL" | "gRPC" | "RAG" | "OIDC" | "Temporal";
  method: string;
  path: string;
  statusCode: number;
  durationMs: number;
  role: string;
  detail: string;
  createdAt: string;
}

const BUCKET_BOUNDS_MS = [5, 10, 25, 50, 100, 250, 1000];
const bucketCounts = new Array<number>(BUCKET_BOUNDS_MS.length + 1).fill(0);
let durationSumMs = 0;
let durationCount = 0;
let rateLimitRejections = 0;
let authFailures = 0;
let dataloaderQueriesSaved = 0;
let temporalWorkflowsExecuted = 0;
const recentLatencies: number[] = [];

const sseClients = new Set<Response>();

export function registerSseClient(res: Response): void {
  sseClients.add(res);
  res.on("close", () => {
    sseClients.delete(res);
  });
}

export function closeAllSseClients(): void {
  for (const client of sseClients) {
    try {
      client.end();
    } catch {
      // ignore closed socket
    }
  }
  sseClients.clear();
}

export function incrementRateLimitRejections(): void {
  rateLimitRejections += 1;
}

export function incrementAuthFailures(): void {
  authFailures += 1;
}

export function addDataloaderSavings(saved: number): void {
  dataloaderQueriesSaved += saved;
}

export function incrementTemporalWorkflows(): void {
  temporalWorkflowsExecuted += 1;
}

export function recordTraceEvent(ev: TraceEvent): void {
  durationSumMs += ev.durationMs;
  durationCount += 1;
  recentLatencies.push(ev.durationMs);
  if (recentLatencies.length > 500) recentLatencies.shift();

  let placed = false;
  for (let i = 0; i < BUCKET_BOUNDS_MS.length; i++) {
    if (ev.durationMs <= BUCKET_BOUNDS_MS[i]) {
      for (let j = i; j < bucketCounts.length; j++) bucketCounts[j] += 1;
      placed = true;
      break;
    }
  }
  if (!placed) {
    bucketCounts[bucketCounts.length - 1] += 1;
  }

  db.prepare(`
    INSERT INTO audit_traces (trace_id, protocol, method, path, status_code, duration_ms, role, detail, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
  `).run(ev.traceId, ev.protocol, ev.method, ev.path, ev.statusCode, ev.durationMs, ev.role, ev.detail, ev.createdAt);

  const payload = `data: ${JSON.stringify(ev)}\n\n`;
  for (const client of sseClients) {
    client.write(payload);
  }
}

export function getRecentTraces(limit = 30): TraceEvent[] {
  const rows = db
    .prepare(
      `SELECT id, trace_id AS traceId, protocol, method, path, status_code AS statusCode,
              duration_ms AS durationMs, role, detail, created_at AS createdAt
       FROM audit_traces ORDER BY id DESC LIMIT ?`
    )
    .all(limit) as unknown as TraceEvent[];
  return rows;
}

export function getMetricsSummary() {
  const sorted = [...recentLatencies].sort((a, b) => a - b);
  const p99 = sorted.length > 0 ? sorted[Math.min(sorted.length - 1, Math.floor(sorted.length * 0.99))] : 0;
  const avg = durationCount > 0 ? durationSumMs / durationCount : 0;

  return {
    totalRequestsServed: durationCount,
    rateLimitRejections,
    authFailures,
    dataloaderBatchesSaved: dataloaderQueriesSaved,
    temporalWorkflowsExecuted,
    avgLatencyMs: Number(avg.toFixed(2)),
    p99LatencyMs: Number(p99.toFixed(2)),
    activeKafkaPartitions: 32,
  };
}

export function renderPrometheusMetrics(): string {
  const lines: string[] = [
    "# HELP telcosure_http_requests_total Total authenticated/edge requests processed",
    "# TYPE telcosure_http_requests_total counter",
    `telcosure_http_requests_total ${durationCount}`,
    "# HELP telcosure_rate_limit_blocks_total Total requests rejected by sliding-window limiter",
    "# TYPE telcosure_rate_limit_blocks_total counter",
    `telcosure_rate_limit_blocks_total ${rateLimitRejections}`,
    "# HELP telcosure_auth_failures_total Total OIDC RS256 verification failures",
    "# TYPE telcosure_auth_failures_total counter",
    `telcosure_auth_failures_total ${authFailures}`,
    "# HELP telcosure_graphql_dataloader_saved_total Total N+1 queries avoided via DataLoader batching",
    "# TYPE telcosure_graphql_dataloader_saved_total counter",
    `telcosure_graphql_dataloader_saved_total ${dataloaderQueriesSaved}`,
    "# HELP telcosure_temporal_workflows_total Total Temporal claim sagas executed",
    "# TYPE telcosure_temporal_workflows_total counter",
    `telcosure_temporal_workflows_total ${temporalWorkflowsExecuted}`,
    "# HELP telcosure_http_request_duration_ms Request latency histogram in milliseconds",
    "# TYPE telcosure_http_request_duration_ms histogram",
  ];

  BUCKET_BOUNDS_MS.forEach((bound, idx) => {
    lines.push(`telcosure_http_request_duration_ms_bucket{le="${bound}"} ${bucketCounts[idx]}`);
  });
  lines.push(`telcosure_http_request_duration_ms_bucket{le="+Inf"} ${bucketCounts[bucketCounts.length - 1]}`);
  lines.push(`telcosure_http_request_duration_ms_sum ${durationSumMs.toFixed(2)}`);
  lines.push(`telcosure_http_request_duration_ms_count ${durationCount}`);
  return lines.join("\n") + "\n";
}
