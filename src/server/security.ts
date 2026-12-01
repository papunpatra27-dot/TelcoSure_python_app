import { z } from "zod";
import crypto from "node:crypto";

export type RoleName =
  | "platform_admin"
  | "underwriter_lead"
  | "claims_adjuster"
  | "telecom_noc"
  | "customer_readonly";

export const VALID_ROLES: RoleName[] = [
  "platform_admin",
  "underwriter_lead",
  "claims_adjuster",
  "telecom_noc",
  "customer_readonly",
];

export const ROLE_LIMITS: Record<RoleName, number> = {
  platform_admin: 120,
  underwriter_lead: 60,
  claims_adjuster: 45,
  telecom_noc: 60,
  customer_readonly: 15,
};

export const ROLE_PERMISSIONS: Record<
  RoleName,
  {
    canIngestCdr: boolean;
    canSubmitClaim: boolean;
    canReadImsiHash: boolean;
    canReadFraudScore: boolean;
    canReadInternalReserve: boolean;
    canRunLoadBench: boolean;
  }
> = {
  platform_admin: {
    canIngestCdr: true,
    canSubmitClaim: true,
    canReadImsiHash: true,
    canReadFraudScore: true,
    canReadInternalReserve: true,
    canRunLoadBench: true,
  },
  underwriter_lead: {
    canIngestCdr: false,
    canSubmitClaim: true,
    canReadImsiHash: false,
    canReadFraudScore: true,
    canReadInternalReserve: true,
    canRunLoadBench: true,
  },
  claims_adjuster: {
    canIngestCdr: false,
    canSubmitClaim: true,
    canReadImsiHash: false,
    canReadFraudScore: true,
    canReadInternalReserve: false,
    canRunLoadBench: false,
  },
  telecom_noc: {
    canIngestCdr: true,
    canSubmitClaim: false,
    canReadImsiHash: true,
    canReadFraudScore: false,
    canReadInternalReserve: false,
    canRunLoadBench: true,
  },
  customer_readonly: {
    canIngestCdr: false,
    canSubmitClaim: true,
    canReadImsiHash: false,
    canReadFraudScore: false,
    canReadInternalReserve: false,
    canRunLoadBench: false,
  },
};

// In-memory sliding window buckets mimicking Redis ZREMRANGEBYSCORE / ZCARD / ZADD
// Bounded & periodically swept to avoid memory leaks under high cardinality traffic.
const WINDOW_MS = 30_000;
const MAX_BUCKETS = 50_000;
const slidingBuckets = new Map<string, number[]>();

const pruneTimer = setInterval(() => {
  const now = Date.now();
  for (const [key, timestamps] of slidingBuckets.entries()) {
    const active = timestamps.filter((t) => now - t < WINDOW_MS);
    if (active.length === 0) {
      slidingBuckets.delete(key);
    } else if (active.length !== timestamps.length) {
      slidingBuckets.set(key, active);
    }
  }
}, 60_000);
pruneTimer.unref();

export interface RateLimitResult {
  allowed: boolean;
  limit: number;
  remaining: number;
  resetSec: number;
}

export function checkSlidingWindowRateLimit(key: string, role: RoleName): RateLimitResult {
  const now = Date.now();
  const limit = ROLE_LIMITS[role] ?? 15;
  const timestamps = (slidingBuckets.get(key) ?? []).filter((t) => now - t < WINDOW_MS);

  if (timestamps.length >= limit) {
    slidingBuckets.set(key, timestamps);
    const oldest = timestamps[0] ?? now;
    const resetSec = Math.max(1, Math.ceil((WINDOW_MS - (now - oldest)) / 1000));
    return { allowed: false, limit, remaining: 0, resetSec };
  }

  if (!slidingBuckets.has(key) && slidingBuckets.size >= MAX_BUCKETS) {
    const oldestKey = slidingBuckets.keys().next().value;
    if (oldestKey !== undefined) slidingBuckets.delete(oldestKey);
  }

  timestamps.push(now);
  slidingBuckets.set(key, timestamps);
  return {
    allowed: true,
    limit,
    remaining: Math.max(0, limit - timestamps.length),
    resetSec: Math.ceil(WINDOW_MS / 1000),
  };
}

export function resolveRole(rawRole?: string): RoleName {
  if (rawRole && (VALID_ROLES as string[]).includes(rawRole)) {
    return rawRole as RoleName;
  }
  return "customer_readonly";
}

export function consistentHashPartition(routingKey: string, partitionCount = 32, vnodes = 64): {
  partition: number;
  postgresShard: number;
  ringPositionHex: string;
} {
  const hashHex = crypto.createHash("sha256").update(routingKey).digest("hex");
  const keyVal = parseInt(hashHex.slice(0, 8), 16);

  let bestNode = 0;
  let bestDist = Number.MAX_SAFE_INTEGER;
  for (let p = 0; p < partitionCount; p++) {
    for (let v = 0; v < Math.min(vnodes, 8); v++) {
      const nodeHex = crypto.createHash("md5").update(`p-${p}-v-${v}`).digest("hex");
      const nodeVal = parseInt(nodeHex.slice(0, 8), 16);
      const dist = nodeVal >= keyVal ? nodeVal - keyVal : 0xffffffff - keyVal + nodeVal;
      if (dist < bestDist) {
        bestDist = dist;
        bestNode = p;
      }
    }
  }

  return {
    partition: bestNode,
    postgresShard: bestNode % 3,
    ringPositionHex: hashHex.slice(0, 12),
  };
}

// Strict Zod schemas
export const CDRIngestSchema = z.object({
  subscriberId: z.string().regex(/^SUB-[A-Z0-9-]+$/, "Must match SUB-XXXXXX format"),
  towerId: z.string().regex(/^TWR-[A-Z0-9-]+$/, "Must match TWR-XXXX format"),
  regionCode: z.enum(["us-east-1", "eu-west-1", "ap-south-1", "ap-northeast-1"]),
  sliceType: z.enum(["eMBB", "URLLC", "mMTC"]),
  durationMs: z.number().int().min(1).max(86_400_000),
  bytesTransferred: z.number().int().min(1).max(10_995_116_277_760),
  isRoaming: z.boolean().default(false),
});

export const ClaimSubmitSchema = z.object({
  policyId: z.string().regex(/^POL-[A-Z0-9]{6,20}$/, "Must match POL-XXXXXXX format"),
  claimType: z.enum(["AUTO", "HEALTH", "CYBER_TELECOM", "PROPERTY"]),
  claimedAmountUsd: z.number().positive().max(5_000_000),
  incidentSummary: z.string().min(12).max(2000),
});

export const GrpcInvokeSchema = z.object({
  service: z.enum(["TelecomGatewayService", "InsuranceClaimsService"]),
  method: z.enum(["GetSubscriberUsage", "EvaluateClaimRisk", "VerifyPolicyCoverage"]),
  payload: z.record(z.string(), z.unknown()),
});

export const RagAgentSchema = z.object({
  query: z.string().min(3).max(1200),
  domain: z.enum(["all", "telecom", "insurance", "architecture"]).default("all"),
  preferredProvider: z.enum(["gemini", "openai", "claude"]).default("gemini"),
});
