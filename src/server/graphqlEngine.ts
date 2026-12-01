import { db } from "./sqliteDb.ts";
import { ROLE_PERMISSIONS, type RoleName } from "./security.ts";
import { addDataloaderSavings } from "./telemetry.ts";

interface ParsedSelection {
  name: string;
  children: ParsedSelection[];
}

interface ClaimRow {
  claimId: string;
  policyId: string;
  claimType: string;
  claimedAmountUsd: number;
  internalReserveUsd: number;
  fraudRiskScore: number;
  status: string;
  temporalWorkflowId: string;
  incidentSummary: string;
}

interface PolicyRow {
  policyId: string;
  subscriberId: string;
  productLine: string;
  coverageLimitUsd: number;
  deductibleUsd: number;
  active: number;
}

interface SubscriberRow {
  subscriberId: string;
  msisdnMasked: string;
  imsiHash: string;
  planTier: string;
  homeRegion: string;
  usedGb: number;
  sliceType: string;
}

const MAX_DEPTH = 5;
const MAX_COMPLEXITY = 100;

function parseSelections(block: string): ParsedSelection[] {
  const nodes: ParsedSelection[] = [];
  let i = 0;
  const len = block.length;

  while (i < len) {
    while (i < len && /[\s,]/.test(block[i])) i++;
    if (i >= len) break;
    if (block[i] === "#") {
      while (i < len && block[i] !== "\n") i++;
      continue;
    }

    const start = i;
    while (i < len && /[a-zA-Z0-9_]/.test(block[i])) i++;
    const name = block.slice(start, i);
    if (!name) {
      i++;
      continue;
    }

    while (i < len && /\s/.test(block[i])) i++;
    if (block[i] === "(") {
      let parenDepth = 1;
      i++;
      while (i < len && parenDepth > 0) {
        if (block[i] === "(") parenDepth++;
        else if (block[i] === ")") parenDepth--;
        i++;
      }
      while (i < len && /\s/.test(block[i])) i++;
    }

    let children: ParsedSelection[] = [];
    if (block[i] === "{") {
      let braceDepth = 1;
      i++;
      const innerStart = i;
      while (i < len && braceDepth > 0) {
        if (block[i] === "{") braceDepth++;
        else if (block[i] === "}") braceDepth--;
        i++;
      }
      children = parseSelections(block.slice(innerStart, i - 1));
    }

    nodes.push({ name, children });
  }
  return nodes;
}

function measureDepthAndComplexity(nodes: ParsedSelection[], depth = 1): { depth: number; complexity: number } {
  let maxDepth = nodes.length > 0 ? depth : 0;
  let complexity = 0;

  for (const node of nodes) {
    const isListRoot = node.name === "claims" || node.name === "subscribers" || node.name === "policies";
    complexity += node.children.length > 0 ? (isListRoot ? 15 : 4) : 1;
    if (node.children.length > 0) {
      const childMetrics = measureDepthAndComplexity(node.children, depth + 1);
      if (childMetrics.depth > maxDepth) maxDepth = childMetrics.depth;
      complexity += childMetrics.complexity;
    }
  }
  return { depth: maxDepth, complexity };
}

export function executeGraphQLRequest(
  query: string,
  role: RoleName,
  variables?: Record<string, unknown>
): { status: number; body: Record<string, unknown> } {
  const started = performance.now();
  const trimmed = query.trim();
  const firstBrace = trimmed.indexOf("{");
  const lastBrace = trimmed.lastIndexOf("}");

  if (firstBrace === -1 || lastBrace <= firstBrace) {
    return { status: 400, body: { errors: [{ message: "Invalid GraphQL syntax: missing selection set { ... }" }] } };
  }

  const selections = parseSelections(trimmed.slice(firstBrace + 1, lastBrace));
  if (selections.length === 0) {
    return { status: 400, body: { errors: [{ message: "GraphQL query contains no selectable fields" }] } };
  }

  const metrics = measureDepthAndComplexity(selections);
  if (metrics.depth > MAX_DEPTH) {
    return {
      status: 400,
      body: {
        errors: [
          {
            message: `Query depth ${metrics.depth} exceeds maximum allowed depth of ${MAX_DEPTH}`,
            extensions: { code: "GRAPHQL_DEPTH_LIMIT_EXCEEDED", maxDepth: MAX_DEPTH, actualDepth: metrics.depth },
          },
        ],
      },
    };
  }
  if (metrics.complexity > MAX_COMPLEXITY) {
    return {
      status: 400,
      body: {
        errors: [
          {
            message: `Query complexity ${metrics.complexity} exceeds budget of ${MAX_COMPLEXITY}`,
            extensions: {
              code: "GRAPHQL_COMPLEXITY_EXCEEDED",
              maxComplexity: MAX_COMPLEXITY,
              actualComplexity: metrics.complexity,
            },
          },
        ],
      },
    };
  }

  let dataloaderBatches = 0;
  let unbatchedQueriesAvoided = 0;
  const redactedFields = new Set<string>();
  const perms = ROLE_PERMISSIONS[role];

  const batchLoadPolicies = (ids: string[]): Map<string, PolicyRow> => {
    if (ids.length === 0) return new Map();
    dataloaderBatches++;
    unbatchedQueriesAvoided += Math.max(0, ids.length - 1);
    const placeholders = ids.map(() => "?").join(",");
    const rows = db
      .prepare(
        `SELECT policy_id AS policyId, subscriber_id AS subscriberId, product_line AS productLine,
                coverage_limit_usd AS coverageLimitUsd, deductible_usd AS deductibleUsd, active
         FROM policies WHERE policy_id IN (${placeholders})`
      )
      .all(...ids) as unknown as PolicyRow[];
    return new Map(rows.map((r) => [r.policyId, r]));
  };

  const batchLoadSubscribers = (ids: string[]): Map<string, SubscriberRow> => {
    if (ids.length === 0) return new Map();
    dataloaderBatches++;
    unbatchedQueriesAvoided += Math.max(0, ids.length - 1);
    const placeholders = ids.map(() => "?").join(",");
    const rows = db
      .prepare(
        `SELECT subscriber_id AS subscriberId, msisdn_masked AS msisdnMasked, imsi_hash AS imsiHash,
                plan_tier AS planTier, home_region AS homeRegion, used_gb AS usedGb, slice_type AS sliceType
         FROM subscribers WHERE subscriber_id IN (${placeholders})`
      )
      .all(...ids) as unknown as SubscriberRow[];
    return new Map(rows.map((r) => [r.subscriberId, r]));
  };

  const resolveSubscriberFields = (s: SubscriberRow, fields: ParsedSelection[]): Record<string, unknown> => {
    const out: Record<string, unknown> = {};
    for (const f of fields) {
      if (f.name === "subscriberId") out.subscriberId = s.subscriberId;
      else if (f.name === "msisdnMasked") out.msisdnMasked = s.msisdnMasked;
      else if (f.name === "planTier") out.planTier = s.planTier;
      else if (f.name === "homeRegion") out.homeRegion = s.homeRegion;
      else if (f.name === "usedGb") out.usedGb = s.usedGb;
      else if (f.name === "sliceType") out.sliceType = s.sliceType;
      else if (f.name === "imsiHash") {
        if (!perms.canReadImsiHash) {
          out.imsiHash = null;
          redactedFields.add("Subscriber.imsiHash");
        } else {
          out.imsiHash = s.imsiHash;
        }
      }
    }
    return out;
  };

  const data: Record<string, unknown> = {};
  const limitVar = typeof variables?.limit === "number" ? Math.min(Math.max(variables.limit, 1), 25) : 10;

  for (const root of selections) {
    if (root.name === "claims") {
      const targetClaims = db
        .prepare(
          `SELECT claim_id AS claimId, policy_id AS policyId, claim_type AS claimType,
                  claimed_amount_usd AS claimedAmountUsd, internal_reserve_usd AS internalReserveUsd,
                  fraud_risk_score AS fraudRiskScore, status, temporal_workflow_id AS temporalWorkflowId,
                  incident_summary AS incidentSummary
           FROM claims ORDER BY created_at DESC LIMIT ?`
        )
        .all(limitVar) as unknown as ClaimRow[];

      const needsPolicy = root.children.some((c) => c.name === "policy");
      const policyNode = root.children.find((c) => c.name === "policy");
      const needsSub = Boolean(policyNode?.children.some((pc) => pc.name === "subscriber"));

      const policyMap = needsPolicy
        ? batchLoadPolicies([...new Set(targetClaims.map((c) => c.policyId))])
        : new Map<string, PolicyRow>();

      const subMap = needsSub
        ? batchLoadSubscribers([...new Set([...policyMap.values()].map((p) => p.subscriberId))])
        : new Map<string, SubscriberRow>();

      data.claims = targetClaims.map((c) => {
        const out: Record<string, unknown> = {};
        for (const f of root.children) {
          if (f.name === "claimId") out.claimId = c.claimId;
          else if (f.name === "policyId") out.policyId = c.policyId;
          else if (f.name === "claimType") out.claimType = c.claimType;
          else if (f.name === "claimedAmountUsd") out.claimedAmountUsd = c.claimedAmountUsd;
          else if (f.name === "status") out.status = c.status;
          else if (f.name === "temporalWorkflowId") out.temporalWorkflowId = c.temporalWorkflowId;
          else if (f.name === "incidentSummary") out.incidentSummary = c.incidentSummary;
          else if (f.name === "fraudRiskScore") {
            if (!perms.canReadFraudScore) {
              out.fraudRiskScore = null;
              redactedFields.add("Claim.fraudRiskScore");
            } else {
              out.fraudRiskScore = c.fraudRiskScore;
            }
          } else if (f.name === "internalReserveUsd") {
            if (!perms.canReadInternalReserve) {
              out.internalReserveUsd = null;
              redactedFields.add("Claim.internalReserveUsd");
            } else {
              out.internalReserveUsd = c.internalReserveUsd;
            }
          } else if (f.name === "policy") {
            const pol = policyMap.get(c.policyId);
            if (pol) {
              const pOut: Record<string, unknown> = {};
              for (const pf of f.children) {
                if (pf.name === "policyId") pOut.policyId = pol.policyId;
                else if (pf.name === "productLine") pOut.productLine = pol.productLine;
                else if (pf.name === "coverageLimitUsd") pOut.coverageLimitUsd = pol.coverageLimitUsd;
                else if (pf.name === "deductibleUsd") pOut.deductibleUsd = pol.deductibleUsd;
                else if (pf.name === "active") pOut.active = Boolean(pol.active);
                else if (pf.name === "subscriber") {
                  const sub = subMap.get(pol.subscriberId);
                  if (sub) pOut.subscriber = resolveSubscriberFields(sub, pf.children);
                }
              }
              out.policy = pOut;
            }
          }
        }
        return out;
      });
    } else if (root.name === "subscribers") {
      const subs = db
        .prepare(
          `SELECT subscriber_id AS subscriberId, msisdn_masked AS msisdnMasked, imsi_hash AS imsiHash,
                  plan_tier AS planTier, home_region AS homeRegion, used_gb AS usedGb, slice_type AS sliceType
           FROM subscribers LIMIT ?`
        )
        .all(limitVar) as unknown as SubscriberRow[];
      data.subscribers = subs.map((s) => resolveSubscriberFields(s, root.children));
    } else if (root.name === "policies") {
      const pols = db
        .prepare(
          `SELECT policy_id AS policyId, product_line AS productLine, coverage_limit_usd AS coverageLimitUsd,
                  deductible_usd AS deductibleUsd, active
           FROM policies LIMIT ?`
        )
        .all(limitVar) as unknown as PolicyRow[];
      data.policies = pols.map((p) => {
        const out: Record<string, unknown> = {};
        for (const f of root.children) {
          if (f.name === "policyId") out.policyId = p.policyId;
          else if (f.name === "productLine") out.productLine = p.productLine;
          else if (f.name === "coverageLimitUsd") out.coverageLimitUsd = p.coverageLimitUsd;
          else if (f.name === "deductibleUsd") out.deductibleUsd = p.deductibleUsd;
          else if (f.name === "active") out.active = Boolean(p.active);
        }
        return out;
      });
    }
  }

  addDataloaderSavings(unbatchedQueriesAvoided);
  const durationMs = Number((performance.now() - started).toFixed(2));

  return {
    status: 200,
    body: {
      data,
      extensions: {
        telemetry: {
          roleEvaluated: role,
          queryDepth: metrics.depth,
          maxDepth: MAX_DEPTH,
          queryComplexity: metrics.complexity,
          maxComplexity: MAX_COMPLEXITY,
          dataloaderBatches,
          unbatchedQueriesAvoided,
          redactedFields: [...redactedFields],
          durationMs,
        },
      },
    },
  };
}
