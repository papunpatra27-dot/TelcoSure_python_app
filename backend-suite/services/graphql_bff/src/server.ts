import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { ApolloServer } from "@apollo/server";
import { expressMiddleware } from "@apollo/server/express4";
import { PrismaClient } from "@prisma/client";
import DataLoader from "dataloader";
import express from "express";
import depthLimit from "graphql-depth-limit";
import { createComplexityLimitRule } from "graphql-validation-complexity";
import Redis from "ioredis";
import { createRemoteJWKSet, jwtVerify } from "jose";
import { z } from "zod";

const prisma = new PrismaClient();
const redis = new Redis(process.env.REDIS_URL || "redis://redis:6379/0", {
  lazyConnect: true,
  maxRetriesPerRequest: 2,
});

const OIDC_ISSUER = process.env.OIDC_ISSUER || "https://auth.telcosure.internal/realms/prod";
const OIDC_AUDIENCE = process.env.OIDC_AUDIENCE || "telcosure-api-gateway";
const OIDC_JWKS_URI = process.env.OIDC_JWKS_URI || `${OIDC_ISSUER}/protocol/openid-connect/certs`;
const remoteJwks = createRemoteJWKSet(new URL(OIDC_JWKS_URI));

const SubmitClaimSchema = z.object({
  policyId: z.string().regex(/^POL-[A-Z0-9]{6,20}$/),
  claimType: z.enum(["AUTO", "HEALTH", "CYBER_TELECOM", "PROPERTY"]),
  claimedAmountUsd: z.number().positive().max(5_000_000),
  incidentSummary: z.string().min(12).max(4000),
});

export interface GraphQLContext {
  role: string;
  userId: string;
  loaders: {
    policyById: DataLoader<string, unknown>;
    policiesBySubscriberId: DataLoader<string, unknown[]>;
    claimsByPolicyId: DataLoader<string, unknown[]>;
  };
}

export function createLoaders() {
  return {
    policyById: new DataLoader<string, unknown>(async (policyIds) => {
      const rows = await prisma.policy.findMany({
        where: { policyId: { in: [...policyIds] } },
      });
      const map = new Map(rows.map((r) => [r.policyId, r]));
      return policyIds.map((id) => map.get(id) ?? null);
    }),
    policiesBySubscriberId: new DataLoader<string, unknown[]>(async (subscriberIds) => {
      const rows = await prisma.policy.findMany({
        where: { subscriberId: { in: [...subscriberIds] } },
      });
      const grouped = new Map<string, unknown[]>();
      for (const r of rows) {
        const list = grouped.get(r.subscriberId) ?? [];
        list.push(r);
        grouped.set(r.subscriberId, list);
      }
      return subscriberIds.map((id) => grouped.get(id) ?? []);
    }),
    claimsByPolicyId: new DataLoader<string, unknown[]>(async (policyIds) => {
      const rows = await prisma.claim.findMany({
        where: { policyId: { in: [...policyIds] } },
      });
      const grouped = new Map<string, unknown[]>();
      for (const r of rows) {
        const list = grouped.get(r.policyId) ?? [];
        list.push(r);
        grouped.set(r.policyId, list);
      }
      return policyIds.map((id) => grouped.get(id) ?? []);
    }),
  };
}

export const resolvers = {
  Query: {
    subscriber: async (_: unknown, args: { subscriberId: string }) => {
      return prisma.subscriber.findUnique({ where: { subscriberId: args.subscriberId } });
    },
    claims: async (_: unknown, args: { status?: string; limit?: number }) => {
      const limit = Math.min(Math.max(args.limit ?? 25, 1), 100);
      return prisma.claim.findMany({
        where: args.status ? { status: args.status } : undefined,
        take: limit,
        orderBy: { createdAt: "desc" },
      });
    },
  },
  Subscriber: {
    imsiHash: (parent: { imsiHash: string }, _: unknown, ctx: GraphQLContext) => {
      if (!["PLATFORM_ADMIN", "TELECOM_NOC"].includes(ctx.role)) {
        return null;
      }
      return parent.imsiHash;
    },
    policies: (parent: { subscriberId: string }, _: unknown, ctx: GraphQLContext) =>
      ctx.loaders.policiesBySubscriberId.load(parent.subscriberId),
  },
  Policy: {
    claims: (parent: { policyId: string }, _: unknown, ctx: GraphQLContext) =>
      ctx.loaders.claimsByPolicyId.load(parent.policyId),
  },
  Claim: {
    policy: (parent: { policyId: string }, _: unknown, ctx: GraphQLContext) =>
      ctx.loaders.policyById.load(parent.policyId),
    fraudRiskScore: (parent: { fraudRiskScore: number }, _: unknown, ctx: GraphQLContext) => {
      if (!["PLATFORM_ADMIN", "UNDERWRITER_LEAD", "CLAIMS_ADJUSTER"].includes(ctx.role)) {
        return null;
      }
      return parent.fraudRiskScore;
    },
    internalReserveUsd: (parent: { internalReserveUsd: number }, _: unknown, ctx: GraphQLContext) => {
      if (!["PLATFORM_ADMIN", "UNDERWRITER_LEAD"].includes(ctx.role)) {
        return null;
      }
      return parent.internalReserveUsd;
    },
  },
  Mutation: {
    submitClaim: async (_: unknown, args: { input: unknown }) => {
      const parsed = SubmitClaimSchema.parse(args.input);
      return prisma.claim.create({
        data: {
          claimId: `CLM-${Date.now().toString(36).toUpperCase()}`,
          policyId: parsed.policyId,
          claimType: parsed.claimType,
          claimedAmountUsd: parsed.claimedAmountUsd,
          status: "INTAKE_QUEUED",
        },
      });
    },
  },
};

export function buildApolloServer(typeDefs: string) {
  return new ApolloServer<GraphQLContext>({
    typeDefs,
    resolvers,
    validationRules: [
      depthLimit(5),
      createComplexityLimitRule(120, { scalarCost: 1, objectCost: 3, listFactor: 10 }),
    ],
  });
}

async function resolvePrincipal(authHeader?: string): Promise<{ userId: string; role: string }> {
  if (!authHeader?.startsWith("Bearer ")) {
    throw new Error("Missing Bearer JWT");
  }
  const token = authHeader.slice(7).trim();
  const { payload } = await jwtVerify(token, remoteJwks, {
    issuer: OIDC_ISSUER,
    audience: OIDC_AUDIENCE,
  });
  const rawRole = String(payload.telcosure_role ?? "customer_readonly").toUpperCase();
  return {
    userId: String(payload.sub ?? "unknown"),
    role: rawRole,
  };
}

async function start(): Promise<void> {
  const __dirname = path.dirname(fileURLToPath(import.meta.url));
  const schemaPath = path.resolve(__dirname, "schema.graphql");
  const typeDefs = fs.readFileSync(schemaPath, "utf-8");

  const apollo = buildApolloServer(typeDefs);
  await apollo.start();

  const app = express();
  app.use(express.json({ limit: "1mb" }));

  app.get("/healthz", async (_req, res) => {
    try {
      await prisma.$queryRaw`SELECT 1`;
      res.json({ status: "ok", service: "graphql-bff" });
    } catch (err) {
      res.status(503).json({ status: "unavailable", error: String(err) });
    }
  });

  app.use(
    "/graphql",
    expressMiddleware(apollo, {
      context: async ({ req }) => {
        const principal = await resolvePrincipal(req.headers.authorization);
        return {
          ...principal,
          loaders: createLoaders(),
        };
      },
    })
  );

  const port = Number(process.env.PORT || 4000);
  const server = app.listen(port, "0.0.0.0", () => {
    console.log(`TelcoSure Apollo GraphQL BFF listening on :${port}`);
  });

  const shutdown = async () => {
    await apollo.stop();
    await prisma.$disconnect();
    redis.disconnect();
    server.close(() => process.exit(0));
  };

  process.on("SIGTERM", shutdown);
  process.on("SIGINT", shutdown);
}

if (import.meta.url === `file://${process.argv[1]}`) {
  start().catch((err) => {
    console.error("Failed to start GraphQL BFF:", err);
    process.exit(1);
  });
}
