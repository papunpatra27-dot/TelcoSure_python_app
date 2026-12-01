export type RoleName =
  | "platform_admin"
  | "underwriter_lead"
  | "claims_adjuster"
  | "telecom_noc"
  | "customer_readonly";

export type ConsoleTab =
  | "overview"
  | "api-lab"
  | "rag-agents"
  | "data-streaming"
  | "cloud-security"
  | "codebase";

export interface BlueprintFile {
  path: string;
  content: string;
  sizeBytes: number;
}

export interface TraceEventItem {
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

export interface MetricsSnapshot {
  counters: {
    totalRequestsServed: number;
    rateLimitRejections: number;
    authFailures: number;
    dataloaderBatchesSaved: number;
    temporalWorkflowsExecuted: number;
    avgLatencyMs: number;
    p99LatencyMs: number;
    activeKafkaPartitions: number;
  };
  counts: {
    subscribers: number;
    cellTowers: number;
    policies: number;
    claims: number;
    cdrs: number;
  };
  towers: Array<{
    towerId: string;
    regionCode: string;
    status: "NOMINAL" | "CONGESTED" | "DEGRADED";
    p99LatencyMs: number;
    packetLossPct: number;
    activeSessions: number;
  }>;
  recentTraces?: TraceEventItem[];
}
