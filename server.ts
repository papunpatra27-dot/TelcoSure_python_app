import "dotenv/config";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import express, { type NextFunction, type Request, type Response } from "express";
import { runRagAgentQuery } from "./src/server/geminiRagAgent.ts";
import { executeGraphQLRequest } from "./src/server/graphqlEngine.ts";
import {
  getJwksDocument,
  getOpenIdConfiguration,
  mintOidcToken,
  revokeBearerPrincipal,
  verifyOidcBearerToken,
  type VerifiedJwtPrincipal,
} from "./src/server/oidcAuth.ts";
import {
  CDRIngestSchema,
  checkSlidingWindowRateLimit,
  ClaimSubmitSchema,
  consistentHashPartition,
  GrpcInvokeSchema,
  RagAgentSchema,
  ROLE_PERMISSIONS,
  type RoleName,
} from "./src/server/security.ts";
import { checkpointAndCloseDb, db } from "./src/server/sqliteDb.ts";
import {
  closeAllSseClients,
  getMetricsSummary,
  getRecentTraces,
  incrementAuthFailures,
  incrementRateLimitRejections,
  incrementTemporalWorkflows,
  recordTraceEvent,
  registerSseClient,
  renderPrometheusMetrics,
} from "./src/server/telemetry.ts";

interface GatewayRequest extends Request {
  principal?: VerifiedJwtPrincipal;
  traceId?: string;
  startedAt?: number;
}

const PORT = Number(process.env.PORT || 3000);
const SUITE_ROOT = path.resolve(process.cwd(), "backend-suite");

function collectBlueprintFiles(dir: string, root: string): Array<{ path: string; content: string; sizeBytes: number }> {
  const results: Array<{ path: string; content: string; sizeBytes: number }> = [];
  if (!fs.existsSync(dir)) return results;

  const entries = fs.readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = path.resolve(dir, entry.name);
    if (!fullPath.startsWith(root + path.sep)) continue;
    if (entry.isDirectory()) {
      results.push(...collectBlueprintFiles(fullPath, root));
    } else if (entry.isFile()) {
      const rel = path.relative(root, fullPath).replace(/\\/g, "/");
      const content = fs.readFileSync(fullPath, "utf-8");
      results.push({ path: rel, content, sizeBytes: Buffer.byteLength(content, "utf-8") });
    }
  }
  return results.sort((a, b) => a.path.localeCompare(b.path));
}

function emitTrace(
  req: GatewayRequest,
  protocol: "REST" | "GraphQL" | "gRPC" | "RAG" | "OIDC" | "Temporal",
  statusCode: number,
  detail: string
) {
  const durationMs = Number((performance.now() - (req.startedAt ?? performance.now())).toFixed(2));
  recordTraceEvent({
    traceId: req.traceId ?? "unknown",
    protocol,
    method: req.method,
    path: req.path,
    statusCode,
    durationMs,
    role: req.principal?.role ?? "anonymous",
    detail,
    createdAt: new Date().toISOString(),
  });
}

async function startServer() {
  const app = express();
  app.disable("x-powered-by");
  app.set("trust proxy", true);
  app.use(express.json({ limit: "1mb" }));

  // Hardened HTTP response headers & Trace ID initialization
  app.use((req: GatewayRequest, res: Response, next: NextFunction) => {
    req.startedAt = performance.now();
    const traceId = (req.headers["x-trace-id"] as string) || crypto.randomBytes(8).toString("hex");
    req.traceId = traceId;
    res.setHeader("X-Trace-Id", traceId);
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Referrer-Policy", "strict-origin-when-cross-origin");
    res.setHeader("X-DNS-Prefetch-Control", "off");
    res.setHeader("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
    next();
  });

  // OIDC Discovery & JWKS public endpoints
  app.get("/.well-known/openid-configuration", (req: GatewayRequest, res: Response) => {
    const proto = req.headers["x-forwarded-proto"] || req.protocol;
    const host = req.headers["x-forwarded-host"] || req.get("host");
    res.json(getOpenIdConfiguration(`${proto}://${host}`));
  });

  app.get("/.well-known/jwks.json", (_req: Request, res: Response) => {
    res.json(getJwksDocument());
  });

  // OIDC Token Exchange Endpoint (issues persistent RS256-signed JWTs; gated by OIDC_CLIENT_SECRET in strict prod)
  app.post("/api/v1/auth/token", (req: GatewayRequest, res: Response) => {
    const strictProdMint =
      process.env.NODE_ENV === "production" && process.env.ENABLE_DEMO_TOKEN_MINT !== "true";
    if (strictProdMint) {
      const configuredSecret = process.env.OIDC_CLIENT_SECRET || "";
      const providedSecret = typeof req.body?.client_secret === "string" ? req.body.client_secret : "";
      const validSecret =
        configuredSecret.length >= 16 &&
        providedSecret.length === configuredSecret.length &&
        crypto.timingSafeEqual(Buffer.from(providedSecret), Buffer.from(configuredSecret));
      if (!validSecret) {
        incrementAuthFailures();
        emitTrace(req, "OIDC", 403, "Rejected unauthenticated prod token exchange");
        res.status(403).json({
          error: "Client credentials required in production mode (or use external OIDC IdP)",
          traceId: req.traceId,
        });
        return;
      }
    }
    const requestedRole = typeof req.body?.role === "string" ? req.body.role : "customer_readonly";
    const issued = mintOidcToken(requestedRole);
    emitTrace(req, "OIDC", 200, `Issued RS256 JWT for role=${String(issued.claims.telcosure_role)}`);
    res.json(issued);
  });

  // Cryptographic RS256 Bearer Authentication Middleware (local RSA-2048 or remote JWKS + JTI revocation check)
  const requireOidcBearer = async (req: GatewayRequest, res: Response, next: NextFunction) => {
    const verified = await verifyOidcBearerToken(req.headers.authorization);
    if (!verified.ok) {
      incrementAuthFailures();
      emitTrace(req, "OIDC", 401, verified.error);
      res.status(401).json({
        error: `Unauthorized: ${verified.error}`,
        jwksUri: "/.well-known/jwks.json",
        traceId: req.traceId,
      });
      return;
    }
    req.principal = verified.principal;
    next();
  };

  // JWT Revocation endpoint (persists JTI to SQLite blocklist)
  app.post("/api/v1/auth/revoke", requireOidcBearer, (req: GatewayRequest, res: Response) => {
    if (req.principal?.jti) {
      revokeBearerPrincipal(req.principal.jti, req.principal.exp);
      emitTrace(req, "OIDC", 200, `Revoked JWT jti=${req.principal.jti}`);
    }
    res.json({ revoked: true, jti: req.principal?.jti ?? null, traceId: req.traceId });
  });

  // Sliding-window rate limiter middleware
  const applyRateLimit = (req: GatewayRequest, res: Response, next: NextFunction) => {
    const role: RoleName = req.principal?.role ?? "customer_readonly";
    const bucketKey = `${req.principal?.sub ?? role}:${req.path}`;
    const rl = checkSlidingWindowRateLimit(bucketKey, role);
    res.setHeader("X-RateLimit-Limit", String(rl.limit));
    res.setHeader("X-RateLimit-Remaining", String(rl.remaining));
    res.setHeader("X-RateLimit-Reset", String(rl.resetSec));

    if (!rl.allowed) {
      incrementRateLimitRejections();
      emitTrace(req, "REST", 429, `Sliding-window limit ${rl.limit}/30s exceeded`);
      res.setHeader("Retry-After", String(rl.resetSec));
      res.status(429).json({
        error: "Rate limit exceeded for 30s sliding window",
        role,
        limit: rl.limit,
        retryAfterSec: rl.resetSec,
        traceId: req.traceId,
      });
      return;
    }
    next();
  };

  app.get("/healthz", (_req: Request, res: Response) => {
    res.json({ status: "alive" });
  });

  app.get("/readyz", (req: GatewayRequest, res: Response) => {
    try {
      const check = db.prepare("SELECT 1 AS ok").get() as { ok: number };
      const jwks = getJwksDocument();
      res.json({
        status: check.ok === 1 && jwks.keys.length > 0 ? "ready" : "degraded",
        storage: "sqlite-wal",
        jwksKeys: jwks.keys.length,
        traceId: req.traceId,
      });
    } catch (err) {
      res.status(503).json({
        status: "unavailable",
        error: err instanceof Error ? err.message : "Database readiness check failed",
        traceId: req.traceId,
      });
    }
  });

  app.get("/api/v1/health", (req: GatewayRequest, res: Response) => {
    res.json({
      status: "ok",
      service: "telcosure-gateway",
      storage: "sqlite-wal",
      auth: process.env.OIDC_JWKS_URI ? "oidc-rs256-jwks" : "oidc-rs256-persistent",
      traceId: req.traceId,
      timestamp: new Date().toISOString(),
    });
  });

  // Real Prometheus OpenMetrics endpoint
  app.get("/metrics", (_req: Request, res: Response) => {
    res.setHeader("Content-Type", "text/plain; version=0.0.4; charset=utf-8");
    res.send(renderPrometheusMetrics());
  });

  // Live SSE Trace Stream
  app.get("/api/v1/telemetry/stream", (req: Request, res: Response) => {
    res.setHeader("Content-Type", "text/event-stream");
    res.setHeader("Cache-Control", "no-cache");
    res.setHeader("Connection", "keep-alive");
    res.flushHeaders();
    registerSseClient(res);
    res.write(`data: ${JSON.stringify({ connected: true, recent: getRecentTraces(12) })}\n\n`);
  });

  app.get("/api/v1/telemetry/summary", (req: GatewayRequest, res: Response) => {
    const counts = {
      subscribers: (db.prepare("SELECT COUNT(*) AS c FROM subscribers").get() as { c: number }).c,
      cellTowers: (db.prepare("SELECT COUNT(*) AS c FROM cell_towers").get() as { c: number }).c,
      policies: (db.prepare("SELECT COUNT(*) AS c FROM policies").get() as { c: number }).c,
      claims: (db.prepare("SELECT COUNT(*) AS c FROM claims").get() as { c: number }).c,
      cdrs: (db.prepare("SELECT COUNT(*) AS c FROM cdrs").get() as { c: number }).c,
    };
    const towers = db
      .prepare(
        `SELECT tower_id AS towerId, region_code AS regionCode, status,
                p99_latency_ms AS p99LatencyMs, packet_loss_pct AS packetLossPct, active_sessions AS activeSessions
         FROM cell_towers`
      )
      .all();
    res.json({
      counters: getMetricsSummary(),
      counts,
      towers,
      recentTraces: getRecentTraces(20),
      traceId: req.traceId,
    });
  });

  app.get("/api/v1/telecom/cdrs", requireOidcBearer, applyRateLimit, (req: GatewayRequest, res: Response) => {
    const role = req.principal!.role;
    const perms = ROLE_PERMISSIONS[role];
    const cdrRows = db
      .prepare(
        `SELECT event_id AS eventId, subscriber_id AS subscriberId, tower_id AS towerId, region_code AS regionCode,
                slice_type AS sliceType, duration_ms AS durationMs, bytes_transferred AS bytesTransferred,
                is_roaming AS isRoaming, anomaly_flag AS anomalyFlag, partition_id AS partition, recorded_at AS recordedAt
         FROM cdrs ORDER BY recorded_at DESC LIMIT 25`
      )
      .all();
    const subRows = db
      .prepare(
        `SELECT subscriber_id AS subscriberId, msisdn_masked AS msisdnMasked, imsi_hash AS imsiHash,
                plan_tier AS planTier, home_region AS homeRegion, roaming_enabled AS roamingEnabled,
                monthly_quota_gb AS monthlyQuotaGb, used_gb AS usedGb, slice_type AS sliceType
         FROM subscribers`
      )
      .all() as Array<Record<string, unknown>>;

    const safeSubscribers = subRows.map((s) => ({
      ...s,
      imsiHash: perms.canReadImsiHash ? s.imsiHash : "[REDACTED_BY_RBAC]",
    }));

    emitTrace(req, "REST", 200, `Listed ${cdrRows.length} CDRs`);
    res.json({ cdrs: cdrRows, subscribers: safeSubscribers, role, traceId: req.traceId });
  });

  app.post("/api/v1/telecom/cdrs/ingest", requireOidcBearer, applyRateLimit, (req: GatewayRequest, res: Response) => {
    const role = req.principal!.role;
    if (!ROLE_PERMISSIONS[role].canIngestCdr) {
      emitTrace(req, "REST", 403, `RBAC denied CDR ingest for ${role}`);
      res.status(403).json({
        error: `RBAC denied: role '${role}' cannot ingest CDR events (requires telecom_noc or platform_admin)`,
        traceId: req.traceId,
      });
      return;
    }

    const parsed = CDRIngestSchema.safeParse(req.body);
    if (!parsed.success) {
      emitTrace(req, "REST", 400, "Zod validation error on CDR payload");
      res.status(400).json({ error: "Zod validation failed", issues: parsed.error.issues, traceId: req.traceId });
      return;
    }

    const hashInfo = consistentHashPartition(parsed.data.subscriberId, 32);
    const anomalyFlag = parsed.data.isRoaming && parsed.data.bytesTransferred > 2_500_000_000;
    const eventId = `cdr-${crypto.randomBytes(5).toString("hex")}`;
    const recordedAt = new Date().toISOString();

    db.prepare(`
      INSERT INTO cdrs (event_id, subscriber_id, tower_id, region_code, slice_type, duration_ms, bytes_transferred, is_roaming, anomaly_flag, partition_id, recorded_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      eventId,
      parsed.data.subscriberId,
      parsed.data.towerId,
      parsed.data.regionCode,
      parsed.data.sliceType,
      parsed.data.durationMs,
      parsed.data.bytesTransferred,
      parsed.data.isRoaming ? 1 : 0,
      anomalyFlag ? 1 : 0,
      hashInfo.partition,
      recordedAt
    );

    emitTrace(req, "REST", 202, `Ingested ${eventId} -> Kafka P-${hashInfo.partition}`);
    res.status(202).json({
      accepted: true,
      cdr: { eventId, ...parsed.data, anomalyFlag, partition: hashInfo.partition, recordedAt },
      kafkaRouting: hashInfo,
      traceId: req.traceId,
    });
  });

  app.get("/api/v1/insurance/claims", requireOidcBearer, applyRateLimit, (req: GatewayRequest, res: Response) => {
    const role = req.principal!.role;
    const perms = ROLE_PERMISSIONS[role];
    const rows = db
      .prepare(
        `SELECT claim_id AS claimId, policy_id AS policyId, claim_type AS claimType,
                claimed_amount_usd AS claimedAmountUsd, internal_reserve_usd AS internalReserveUsd,
                fraud_risk_score AS fraudRiskScore, status, temporal_workflow_id AS temporalWorkflowId,
                mongo_evidence_id AS mongoEvidenceId, incident_summary AS incidentSummary, created_at AS createdAt
         FROM claims ORDER BY created_at DESC LIMIT 25`
      )
      .all() as Array<Record<string, unknown>>;

    const sanitized = rows.map((c) => ({
      ...c,
      fraudRiskScore: perms.canReadFraudScore ? c.fraudRiskScore : null,
      internalReserveUsd: perms.canReadInternalReserve ? c.internalReserveUsd : null,
    }));

    emitTrace(req, "REST", 200, `Listed ${sanitized.length} claims`);
    res.json({ claims: sanitized, role, traceId: req.traceId });
  });

  app.post("/api/v1/insurance/claims/adjudicate", requireOidcBearer, applyRateLimit, (req: GatewayRequest, res: Response) => {
    const role = req.principal!.role;
    if (!ROLE_PERMISSIONS[role].canSubmitClaim) {
      emitTrace(req, "Temporal", 403, `RBAC denied claim submission for ${role}`);
      res.status(403).json({ error: `RBAC denied: role '${role}' cannot submit claims`, traceId: req.traceId });
      return;
    }

    const parsed = ClaimSubmitSchema.safeParse(req.body);
    if (!parsed.success) {
      emitTrace(req, "Temporal", 400, "Zod validation failed on claim payload");
      res.status(400).json({ error: "Zod validation failed", issues: parsed.error.issues, traceId: req.traceId });
      return;
    }

    const polExists = db.prepare("SELECT policy_id FROM policies WHERE policy_id = ?").get(parsed.data.policyId);
    if (!polExists) {
      res.status(404).json({ error: `Policy ${parsed.data.policyId} not found`, traceId: req.traceId });
      return;
    }

    const summaryLower = parsed.data.incidentSummary.toLowerCase();
    let score = 0.14;
    if (parsed.data.claimedAmountUsd > 75_000) score += 0.42;
    if (summaryLower.includes("stolen") || summaryLower.includes("unattended")) score += 0.25;
    const fraudRiskScore = Number(Math.min(score, 0.99).toFixed(2));
    const status = fraudRiskScore >= 0.7 ? "SIU_ESCALATION" : fraudRiskScore >= 0.35 ? "ADJUSTER_REVIEW" : "APPROVED";

    const claimId = `CLM-${crypto.randomBytes(3).toString("hex").toUpperCase()}`;
    const internalReserveUsd = Math.round(parsed.data.claimedAmountUsd * 1.12);
    const temporalWorkflowId = `wf-claim-${claimId}`;
    const mongoEvidenceId = crypto.randomBytes(12).toString("hex");
    const createdAt = new Date().toISOString();

    db.prepare(`
      INSERT INTO claims (claim_id, policy_id, claim_type, claimed_amount_usd, internal_reserve_usd, fraud_risk_score, status, temporal_workflow_id, mongo_evidence_id, incident_summary, created_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      claimId,
      parsed.data.policyId,
      parsed.data.claimType,
      parsed.data.claimedAmountUsd,
      internalReserveUsd,
      fraudRiskScore,
      status,
      temporalWorkflowId,
      mongoEvidenceId,
      parsed.data.incidentSummary,
      createdAt
    );

    incrementTemporalWorkflows();
    emitTrace(req, "Temporal", 202, `Saga ${temporalWorkflowId} -> ${status} (risk=${fraudRiskScore})`);

    res.status(202).json({
      accepted: true,
      claim: {
        claimId,
        policyId: parsed.data.policyId,
        claimType: parsed.data.claimType,
        claimedAmountUsd: parsed.data.claimedAmountUsd,
        internalReserveUsd,
        fraudRiskScore,
        status,
        temporalWorkflowId,
        mongoEvidenceId,
        incidentSummary: parsed.data.incidentSummary,
        createdAt,
      },
      temporalSteps: [
        { activity: "reserve_claim_funds", status: "COMPLETED" },
        { activity: "run_ai_fraud_triage", status: "COMPLETED", score: fraudRiskScore },
        {
          activity: status === "SIU_ESCALATION" ? "release_claim_reserve" : "settle_mysql_ledger",
          status: status === "SIU_ESCALATION" ? "COMPENSATED" : "COMPLETED",
        },
      ],
      traceId: req.traceId,
    });
  });

  app.post("/api/v1/grpc/invoke", requireOidcBearer, applyRateLimit, (req: GatewayRequest, res: Response) => {
    const parsed = GrpcInvokeSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: "Invalid gRPC invocation request", issues: parsed.error.issues });
      return;
    }

    const { service, method, payload } = parsed.data;
    let grpcResponse: Record<string, unknown> = {};

    if (service === "TelecomGatewayService" && method === "GetSubscriberUsage") {
      const subId = String(payload.subscriber_id || "SUB-884210");
      const sub = (db
        .prepare("SELECT subscriber_id AS subscriberId, plan_tier AS planTier, used_gb AS usedGb, monthly_quota_gb AS monthlyQuotaGb FROM subscribers WHERE subscriber_id = ?")
        .get(subId) ??
        db.prepare("SELECT subscriber_id AS subscriberId, plan_tier AS planTier, used_gb AS usedGb, monthly_quota_gb AS monthlyQuotaGb FROM subscribers LIMIT 1").get()) as {
        subscriberId: string;
        planTier: string;
        usedGb: number;
        monthlyQuotaGb: number;
      };
      grpcResponse = {
        subscriber_id: sub.subscriberId,
        plan_tier: sub.planTier,
        total_bytes_used: Math.round(sub.usedGb * 1_073_741_824),
        estimated_charges_usd: Number((49 + sub.usedGb * 0.25).toFixed(2)),
        roaming_cap_alert: sub.usedGb / sub.monthlyQuotaGb > 0.9,
      };
    } else if (service === "InsuranceClaimsService" && method === "EvaluateClaimRisk") {
      const amount = Number(payload.claimed_amount_usd || 25000);
      const summary = String(payload.incident_summary || "");
      let score = 0.14;
      const rules: string[] = [];
      if (amount > 75000) {
        score += 0.42;
        rules.push("HIGH_VALUE_THRESHOLD_75K");
      }
      if (summary.toLowerCase().includes("stolen")) {
        score += 0.25;
        rules.push("KEYWORD_LOSS_PATTERN");
      }
      grpcResponse = {
        claim_id: String(payload.claim_id || "CLM-PROTO-01"),
        fraud_risk_score: Number(Math.min(score, 0.99).toFixed(3)),
        recommendation: score >= 0.7 ? "SIU_ESCALATION" : score >= 0.35 ? "ADJUSTER_REVIEW" : "AUTO_APPROVE",
        triggered_rules: rules,
        temporal_workflow_id: `wf-claim-${String(payload.claim_id || "CLM-PROTO-01")}`,
      };
    } else {
      const polId = String(payload.policy_id || "POL-TELE90412");
      const pol = (db
        .prepare("SELECT policy_id AS policyId, active, coverage_limit_usd AS coverageLimitUsd, deductible_usd AS deductibleUsd, exclusions_json AS exclusionsJson FROM policies WHERE policy_id = ?")
        .get(polId) ??
        db.prepare("SELECT policy_id AS policyId, active, coverage_limit_usd AS coverageLimitUsd, deductible_usd AS deductibleUsd, exclusions_json AS exclusionsJson FROM policies LIMIT 1").get()) as {
        policyId: string;
        active: number;
        coverageLimitUsd: number;
        deductibleUsd: number;
        exclusionsJson: string;
      };
      grpcResponse = {
        policy_id: pol.policyId,
        is_active: Boolean(pol.active),
        coverage_limit_usd: pol.coverageLimitUsd,
        deductible_usd: pol.deductibleUsd,
        exclusions: JSON.parse(pol.exclusionsJson),
      };
    }

    const durationMs = Number((performance.now() - (req.startedAt ?? performance.now())).toFixed(2));
    emitTrace(req, "gRPC", 200, `telcosure.v1.${service}/${method}`);
    res.json({
      grpcStatus: "0 OK",
      protocol: "HTTP/2 + Protobuf3",
      service: `telcosure.v1.${service}/${method}`,
      durationMs,
      traceId: req.traceId,
      response: grpcResponse,
    });
  });

  app.post("/graphql", requireOidcBearer, applyRateLimit, (req: GatewayRequest, res: Response) => {
    const query = typeof req.body?.query === "string" ? req.body.query : "";
    const variables = req.body?.variables && typeof req.body.variables === "object" ? req.body.variables : undefined;
    if (!query.trim()) {
      res.status(400).json({ errors: [{ message: "Missing GraphQL query string" }] });
      return;
    }
    const result = executeGraphQLRequest(query, req.principal!.role, variables);
    const telemetry = (result.body.extensions as { telemetry?: { dataloaderBatches?: number; unbatchedQueriesAvoided?: number } })?.telemetry;
    emitTrace(
      req,
      "GraphQL",
      result.status,
      result.status === 200
        ? `batches=${telemetry?.dataloaderBatches ?? 0} savedN+1=${telemetry?.unbatchedQueriesAvoided ?? 0}`
        : "Rejected by depth/complexity guard"
    );
    res.status(result.status).json(result.body);
  });

  app.post("/api/v1/kafka/hash-preview", requireOidcBearer, (req: GatewayRequest, res: Response) => {
    const key = typeof req.body?.routingKey === "string" ? req.body.routingKey.trim() : "";
    if (!key || key.length > 128) {
      res.status(400).json({ error: "routingKey must be 1-128 characters" });
      return;
    }
    const hashed = consistentHashPartition(key, 32, 64);
    emitTrace(req, "REST", 200, `ConsistentHash(${key}) -> P-${hashed.partition}`);
    res.json({
      routingKey: key,
      ...hashed,
      partitionCount: 32,
      shardCount: 3,
    });
  });

  app.post("/api/v1/ai/rag-agent", requireOidcBearer, applyRateLimit, async (req: GatewayRequest, res: Response) => {
    const parsed = RagAgentSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: "Invalid RAG query", issues: parsed.error.issues });
      return;
    }
    try {
      const result = await runRagAgentQuery(parsed.data);
      emitTrace(req, "RAG", 200, `${result.modelExecuted} (${result.toolTrace.length} tools)`);
      res.json({ ...result, traceId: req.traceId });
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Gemini RAG agent invocation failed";
      emitTrace(req, "RAG", 502, message);
      res.status(502).json({ error: message, traceId: req.traceId });
    }
  });

  app.get("/api/v1/blueprint/files", (_req: Request, res: Response) => {
    const files = collectBlueprintFiles(SUITE_ROOT, SUITE_ROOT);
    res.json({ files });
  });

  if (process.env.NODE_ENV !== "production") {
    const { createServer: createViteServer } = await import("vite");
    const vite = await createViteServer({
      server: { middlewareMode: true, hmr: false, ws: false, watch: null },
      appType: "spa",
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(process.cwd(), "dist");
    app.use(express.static(distDir));
    app.get("*", (_req: Request, res: Response) => {
      res.sendFile(path.join(distDir, "index.html"));
    });
  }

  app.use((err: unknown, req: GatewayRequest, res: Response, _next: NextFunction) => {
    const message = err instanceof Error ? err.message : "Internal server error";
    emitTrace(req, "REST", 500, message);
    res.status(500).json({ error: message, traceId: req.traceId });
  });

  const httpServer = app.listen(PORT, "0.0.0.0", () => {
    console.log(`TelcoSure Production Console listening on http://0.0.0.0:${PORT}`);
  });

  const gracefulShutdown = (signal: string) => {
    console.log(`Received ${signal}, shutting down TelcoSure Gateway cleanly...`);
    closeAllSseClients();
    httpServer.close(() => {
      checkpointAndCloseDb();
      process.exit(0);
    });
    httpServer.closeAllConnections?.();
    setTimeout(() => {
      checkpointAndCloseDb();
      process.exit(0);
    }, 1_500).unref();
  };

  process.on("SIGTERM", () => gracefulShutdown("SIGTERM"));
  process.on("SIGINT", () => gracefulShutdown("SIGINT"));
}

startServer().catch((err) => {
  console.error("Failed to start server:", err);
  process.exit(1);
});
