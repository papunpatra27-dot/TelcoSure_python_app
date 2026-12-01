import { GoogleGenAI, Type, type FunctionDeclaration, type Content } from "@google/genai";
import { db } from "./sqliteDb.ts";

let aiClient: GoogleGenAI | null = null;
const embeddingCache = new Map<string, number[]>();

interface RagDocRow {
  chunkId: string;
  domain: string;
  title: string;
  sourceUri: string;
  content: string;
}

function getAiClient(): GoogleGenAI {
  const apiKey = process.env.GEMINI_API_KEY;
  if (!apiKey) {
    throw new Error("GEMINI_API_KEY is not configured in server environment secrets.");
  }
  if (!aiClient) {
    aiClient = new GoogleGenAI({
      apiKey,
      httpOptions: {
        headers: {
          "User-Agent": "aistudio-build",
        },
      },
    });
  }
  return aiClient;
}

function cosineSimilarity(a: number[], b: number[]): number {
  let dot = 0;
  let normA = 0;
  let normB = 0;
  const len = Math.min(a.length, b.length);
  for (let i = 0; i < len; i++) {
    dot += a[i] * b[i];
    normA += a[i] * a[i];
    normB += b[i] * b[i];
  }
  if (normA === 0 || normB === 0) return 0;
  return dot / (Math.sqrt(normA) * Math.sqrt(normB));
}

function lexicalScore(query: string, text: string): number {
  const terms = query
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((t) => t.length > 2);
  if (terms.length === 0) return 0;
  const hay = text.toLowerCase();
  let hits = 0;
  for (const t of terms) {
    if (hay.includes(t)) hits++;
  }
  return hits / terms.length;
}

async function retrieveTopChunks(
  query: string,
  domain: "all" | "telecom" | "insurance" | "architecture"
) {
  const filtered = (
    domain === "all"
      ? db.prepare("SELECT chunk_id AS chunkId, domain, title, source_uri AS sourceUri, content FROM rag_docs").all()
      : db
          .prepare("SELECT chunk_id AS chunkId, domain, title, source_uri AS sourceUri, content FROM rag_docs WHERE domain = ?")
          .all(domain)
  ) as unknown as RagDocRow[];

  const ai = getAiClient();
  try {
    const queryEmbRes = await ai.models.embedContent({
      model: "gemini-embedding-2",
      contents: query,
    });
    const queryVec = queryEmbRes.embeddings?.[0]?.values;

    if (queryVec && queryVec.length > 0) {
      const scored = [];
      for (const doc of filtered) {
        let docVec = embeddingCache.get(doc.chunkId);
        if (!docVec) {
          const docEmbRes = await ai.models.embedContent({
            model: "gemini-embedding-2",
            contents: `${doc.title}\n${doc.content}`,
          });
          docVec = docEmbRes.embeddings?.[0]?.values ?? [];
          if (docVec.length > 0) embeddingCache.set(doc.chunkId, docVec);
        }
        const vecSim = docVec.length > 0 ? cosineSimilarity(queryVec, docVec) : 0;
        const lexSim = lexicalScore(query, `${doc.title} ${doc.content}`);
        scored.push({ ...doc, score: Number((vecSim * 0.78 + lexSim * 0.22).toFixed(4)) });
      }
      scored.sort((a, b) => b.score - a.score);
      return { mode: "gemini-embedding-2" as const, chunks: scored.slice(0, 3) };
    }
  } catch (err) {
    console.warn("Embedding fallback to BM25 lexical scoring:", err instanceof Error ? err.message : err);
  }

  const lexScored = filtered
    .map((doc) => ({
      ...doc,
      score: Number(lexicalScore(query, `${doc.title} ${doc.content}`).toFixed(4)),
    }))
    .sort((a, b) => b.score - a.score)
    .slice(0, 3);

  return { mode: "lexical-fallback" as const, chunks: lexScored };
}

const lookupSubscriberTool: FunctionDeclaration = {
  name: "lookup_subscriber_cdr",
  description: "Query live Telecom subscriber quota usage, 5G slice tier, and roaming status from SQLite WAL DB.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      subscriberId: { type: Type.STRING, description: "Subscriber ID such as SUB-884210 or SUB-419032" },
    },
    required: ["subscriberId"],
  },
};

const evaluateClaimTool: FunctionDeclaration = {
  name: "evaluate_insurance_claim",
  description: "Query Insurance claim status, fraud risk score, Temporal workflow ID, and policy limits from SQLite WAL DB.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      claimId: { type: Type.STRING, description: "Claim ID such as CLM-90412A or CLM-33891B" },
    },
    required: ["claimId"],
  },
};

const queryTowerTelemetryTool: FunctionDeclaration = {
  name: "query_druid_tower_telemetry",
  description: "Query cell tower p99 latency, packet loss, and congestion status by regionCode.",
  parameters: {
    type: Type.OBJECT,
    properties: {
      regionCode: { type: Type.STRING, description: "Optional region such as us-east-1, ap-south-1, eu-west-1, ap-northeast-1" },
    },
  },
};

function executeLocalTool(name: string, args: Record<string, unknown>): Record<string, unknown> {
  if (name === "lookup_subscriber_cdr") {
    const id = String(args.subscriberId ?? "").toUpperCase();
    const sub =
      db
        .prepare(
          `SELECT subscriber_id AS subscriberId, msisdn_masked AS msisdnMasked, plan_tier AS planTier,
                  home_region AS homeRegion, used_gb AS usedGb, monthly_quota_gb AS monthlyQuotaGb, slice_type AS sliceType
           FROM subscribers WHERE subscriber_id = ?`
        )
        .get(id) ?? db.prepare("SELECT subscriber_id AS subscriberId, plan_tier AS planTier, used_gb AS usedGb FROM subscribers LIMIT 1").get();
    return { subscriber: sub };
  }
  if (name === "evaluate_insurance_claim") {
    const id = String(args.claimId ?? "").toUpperCase();
    const claim = (db
      .prepare(
        `SELECT claim_id AS claimId, policy_id AS policyId, claim_type AS claimType,
                claimed_amount_usd AS claimedAmountUsd, fraud_risk_score AS fraudRiskScore,
                status, temporal_workflow_id AS temporalWorkflowId, incident_summary AS incidentSummary
         FROM claims WHERE claim_id = ?`
      )
      .get(id) ??
      db
        .prepare(
          `SELECT claim_id AS claimId, policy_id AS policyId, claim_type AS claimType,
                  claimed_amount_usd AS claimedAmountUsd, fraud_risk_score AS fraudRiskScore,
                  status, temporal_workflow_id AS temporalWorkflowId
           FROM claims LIMIT 1`
        )
        .get()) as { policyId?: string } | undefined;
    const policy = claim?.policyId
      ? db
          .prepare(
            `SELECT policy_id AS policyId, product_line AS productLine, coverage_limit_usd AS coverageLimitUsd, deductible_usd AS deductibleUsd
             FROM policies WHERE policy_id = ?`
          )
          .get(claim.policyId)
      : null;
    return { claim, policy };
  }
  if (name === "query_druid_tower_telemetry") {
    const region = args.regionCode ? String(args.regionCode) : null;
    const towers = region
      ? db
          .prepare(
            `SELECT tower_id AS towerId, region_code AS regionCode, status, p99_latency_ms AS p99LatencyMs,
                    packet_loss_pct AS packetLossPct, active_sessions AS activeSessions
             FROM cell_towers WHERE region_code = ?`
          )
          .all(region)
      : db
          .prepare(
            `SELECT tower_id AS towerId, region_code AS regionCode, status, p99_latency_ms AS p99LatencyMs,
                    packet_loss_pct AS packetLossPct, active_sessions AS activeSessions
             FROM cell_towers`
          )
          .all();
    return { towers };
  }
  return { error: `Unknown tool: ${name}` };
}

export async function runRagAgentQuery(params: {
  query: string;
  domain: "all" | "telecom" | "insurance" | "architecture";
  preferredProvider: "gemini" | "openai" | "claude";
}) {
  const started = performance.now();
  const ai = getAiClient();
  const retrieval = await retrieveTopChunks(params.query, params.domain);

  const contextBlock = retrieval.chunks
    .map((c, idx) => `[${idx + 1}] (${c.sourceUri}) ${c.title}: ${c.content}`)
    .join("\n\n");

  const systemInstruction =
    "You are the TelcoSure Telecom & Insurance Backend AI Adjudicator. Answer concisely in clear technical prose, cite retrieved KB sources like [1], and call tools whenever a subscriber ID, claim ID, policy, or cell tower telemetry is relevant.";

  const tools = [{ functionDeclarations: [lookupSubscriberTool, evaluateClaimTool, queryTowerTelemetryTool] }];
  const initialContents: Content[] = [
    {
      role: "user",
      parts: [{ text: `Retrieved RAG Knowledge Base Context:\n${contextBlock}\n\nOperator Query:\n${params.query}` }],
    },
  ];

  const firstResponse = await ai.models.generateContent({
    model: "gemini-4-hydrogen",
    contents: initialContents,
    config: { systemInstruction, tools },
  });

  const toolTrace: Array<{ name: string; args: Record<string, unknown>; result: Record<string, unknown> }> = [];
  const functionCalls = firstResponse.functionCalls;
  let finalText = firstResponse.text ?? "";

  if (functionCalls && functionCalls.length > 0 && firstResponse.candidates?.[0]?.content) {
    const toolResponseParts = functionCalls.map((fc) => {
      const args = (fc.args ?? {}) as Record<string, unknown>;
      const result = executeLocalTool(fc.name ?? "", args);
      toolTrace.push({ name: fc.name ?? "unknown", args, result });
      return {
        functionResponse: {
          id: fc.id,
          name: fc.name ?? "unknown",
          response: result,
        },
      };
    });

    const secondResponse = await ai.models.generateContent({
      model: "gemini-4-hydrogen",
      contents: [
        ...initialContents,
        firstResponse.candidates[0].content,
        { role: "user", parts: toolResponseParts },
      ],
      config: { systemInstruction, tools },
    });
    finalText = secondResponse.text ?? finalText;
  }

  return {
    answer: finalText,
    providerSelected: params.preferredProvider,
    modelExecuted: "gemini-4-hydrogen",
    embeddingMode: retrieval.mode,
    retrievedChunks: retrieval.chunks,
    toolTrace,
    durationMs: Number((performance.now() - started).toFixed(1)),
  };
}
