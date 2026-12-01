import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { resolveRole, type RoleName } from "./security.ts";
import { isTokenRevoked, revokeTokenInDb } from "./sqliteDb.ts";

const KEY_ID = process.env.OIDC_KEY_ID || "telcosure-oidc-rs256-2026";
const ISSUER = process.env.OIDC_ISSUER || "https://auth.telcosure.internal/realms/prod";
const AUDIENCE = process.env.OIDC_AUDIENCE || "telcosure-api-gateway";
const EXTERNAL_JWKS_URI = process.env.OIDC_JWKS_URI || "";
const KEYS_FILE = path.resolve(process.cwd(), ".telcosure-data", "oidc-keys.json");

interface PersistedKeyPair {
  kid: string;
  privateJwk?: crypto.JsonWebKey;
  publicJwk?: crypto.JsonWebKey;
  privateKeyPem?: string;
  publicKeyPem?: string;
}

function loadOrCreateRsaKeyPair(): {
  privateKey: crypto.KeyObject;
  publicKey: crypto.KeyObject;
} {
  const rawPrivatePem = process.env.OIDC_PRIVATE_KEY_PEM?.replace(/\\n/g, "\n").trim();
  const rawPublicPem = process.env.OIDC_PUBLIC_KEY_PEM?.replace(/\\n/g, "\n").trim();
  if (rawPrivatePem?.includes("-----BEGIN ") && rawPublicPem?.includes("-----BEGIN ")) {
    try {
      return {
        privateKey: crypto.createPrivateKey(rawPrivatePem),
        publicKey: crypto.createPublicKey(rawPublicPem),
      };
    } catch {
      // Fall back cleanly to persistent local RSA keypair without polluting stderr with OpenSSL decoder traces
    }
  }

  try {
    if (fs.existsSync(KEYS_FILE)) {
      const parsed = JSON.parse(fs.readFileSync(KEYS_FILE, "utf-8")) as PersistedKeyPair;
      if (parsed.privateJwk && parsed.publicJwk) {
        return {
          privateKey: crypto.createPrivateKey({ key: parsed.privateJwk, format: "jwk" }),
          publicKey: crypto.createPublicKey({ key: parsed.publicJwk, format: "jwk" }),
        };
      }
      if (parsed.privateKeyPem && parsed.publicKeyPem) {
        return {
          privateKey: crypto.createPrivateKey(parsed.privateKeyPem),
          publicKey: crypto.createPublicKey(parsed.publicKeyPem),
        };
      }
    }
  } catch {
    // Regenerate cleanly if key file is corrupted or unreadable
  }

  const generated = crypto.generateKeyPairSync("rsa", { modulusLength: 2048 });
  const privateJwk = generated.privateKey.export({ format: "jwk" }) as crypto.JsonWebKey;
  const publicJwkExport = generated.publicKey.export({ format: "jwk" }) as crypto.JsonWebKey;

  try {
    fs.mkdirSync(path.dirname(KEYS_FILE), { recursive: true });
    const tmpFile = `${KEYS_FILE}.${process.pid}.tmp`;
    fs.writeFileSync(
      tmpFile,
      JSON.stringify({ kid: KEY_ID, privateJwk, publicJwk: publicJwkExport }, null, 2),
      { encoding: "utf-8", mode: 0o600 }
    );
    fs.renameSync(tmpFile, KEYS_FILE);
  } catch {
    // Non-fatal if filesystem is read-only; ephemeral keys still work in memory
  }

  return generated;
}

const { privateKey, publicKey } = loadOrCreateRsaKeyPair();
const publicJwk = publicKey.export({ format: "jwk" }) as Record<string, unknown>;

// Optional external OIDC JWKS cache for federated Keycloak / Auth0 / Okta / Cognito validation
let cachedRemoteKeys: Map<string, crypto.KeyObject> = new Map();
let remoteKeysFetchedAt = 0;

async function getRemotePublicKey(kid?: string): Promise<crypto.KeyObject | null> {
  if (!EXTERNAL_JWKS_URI) return null;
  const now = Date.now();
  if (now - remoteKeysFetchedAt > 300_000 || (kid && !cachedRemoteKeys.has(kid))) {
    try {
      const resp = await fetch(EXTERNAL_JWKS_URI, { signal: AbortSignal.timeout(4000) });
      if (resp.ok) {
        const body = (await resp.json()) as { keys?: Array<Record<string, unknown>> };
        const next = new Map<string, crypto.KeyObject>();
        for (const jwk of body.keys ?? []) {
          if (typeof jwk.kid === "string") {
            try {
              next.set(jwk.kid, crypto.createPublicKey({ key: jwk as crypto.JsonWebKey, format: "jwk" }));
            } catch {
              // Skip malformed JWK entry
            }
          }
        }
        cachedRemoteKeys = next;
        remoteKeysFetchedAt = now;
      }
    } catch {
      return null;
    }
  }
  return kid ? cachedRemoteKeys.get(kid) ?? null : null;
}

export function getJwksDocument() {
  return {
    keys: [
      {
        ...publicJwk,
        kid: KEY_ID,
        alg: "RS256",
        use: "sig",
      },
    ],
  };
}

export function getOpenIdConfiguration(baseUrl: string) {
  return {
    issuer: ISSUER,
    jwks_uri: EXTERNAL_JWKS_URI || `${baseUrl}/.well-known/jwks.json`,
    token_endpoint: `${baseUrl}/api/v1/auth/token`,
    revocation_endpoint: `${baseUrl}/api/v1/auth/revoke`,
    id_token_signing_alg_values_supported: ["RS256"],
    claims_supported: ["sub", "email", "telcosure_role", "tenant_id", "iss", "aud", "exp", "jti"],
  };
}

function base64UrlEncode(input: Buffer | string): string {
  const buf = typeof input === "string" ? Buffer.from(input, "utf-8") : input;
  return buf.toString("base64url");
}

function base64UrlDecode(input: string): string {
  return Buffer.from(input, "base64url").toString("utf-8");
}

export interface VerifiedJwtPrincipal {
  sub: string;
  email: string;
  role: RoleName;
  tenantId: string;
  jti: string;
  exp: number;
}

export function mintOidcToken(requestedRole: string): {
  accessToken: string;
  expiresInSec: number;
  claims: Record<string, unknown>;
} {
  const role = resolveRole(requestedRole);
  const nowSec = Math.floor(Date.now() / 1000);
  const expiresInSec = 3600;
  const jti = crypto.randomBytes(12).toString("hex");

  const header = { alg: "RS256", typ: "JWT", kid: KEY_ID };
  const payload = {
    iss: ISSUER,
    aud: AUDIENCE,
    sub: `usr-${role}-01`,
    email: `${role}@telcosure.internal`,
    telcosure_role: role,
    tenant_id: "telcosure-prod-01",
    scope: "openid profile email telco:read insurance:write",
    iat: nowSec,
    exp: nowSec + expiresInSec,
    jti,
  };

  const signingInput = `${base64UrlEncode(JSON.stringify(header))}.${base64UrlEncode(JSON.stringify(payload))}`;
  const signature = crypto.sign("RSA-SHA256", Buffer.from(signingInput, "utf-8"), privateKey);
  const accessToken = `${signingInput}.${base64UrlEncode(signature)}`;

  return { accessToken, expiresInSec, claims: payload };
}

export function revokeBearerPrincipal(jti: string, exp: number): void {
  revokeTokenInDb(jti, exp);
}

export async function verifyOidcBearerToken(authHeader?: string): Promise<
  | {
      ok: true;
      principal: VerifiedJwtPrincipal;
    }
  | {
      ok: false;
      error: string;
    }
> {
  if (!authHeader || !authHeader.startsWith("Bearer ")) {
    return { ok: false, error: "Missing Authorization: Bearer <JWT> header" };
  }

  const token = authHeader.slice(7).trim();
  const parts = token.split(".");
  if (parts.length !== 3) {
    return { ok: false, error: "Malformed JWT structure" };
  }

  const [headerB64, payloadB64, sigB64] = parts;
  let header: { alg?: string; kid?: string };
  let payload: Record<string, unknown>;
  try {
    header = JSON.parse(base64UrlDecode(headerB64));
    payload = JSON.parse(base64UrlDecode(payloadB64));
  } catch {
    return { ok: false, error: "Invalid base64url JSON in JWT" };
  }

  if (header.alg !== "RS256") {
    return { ok: false, error: "Unsupported JWT alg (RS256 required)" };
  }

  let verificationKey: crypto.KeyObject | null = null;
  if (header.kid === KEY_ID) {
    verificationKey = publicKey;
  } else if (EXTERNAL_JWKS_URI) {
    verificationKey = await getRemotePublicKey(header.kid);
  }

  if (!verificationKey) {
    return { ok: false, error: "Unknown JWT kid" };
  }

  let verified = false;
  try {
    verified = crypto.verify(
      "RSA-SHA256",
      Buffer.from(`${headerB64}.${payloadB64}`, "utf-8"),
      verificationKey,
      Buffer.from(sigB64, "base64url")
    );
  } catch {
    verified = false;
  }
  if (!verified) {
    return { ok: false, error: "Invalid RS256 cryptographic signature" };
  }

  const nowSec = Math.floor(Date.now() / 1000);
  if (typeof payload.exp !== "number" || payload.exp < nowSec) {
    return { ok: false, error: "JWT token expired" };
  }
  const audValid = Array.isArray(payload.aud)
    ? payload.aud.includes(AUDIENCE)
    : payload.aud === AUDIENCE;
  if (payload.iss !== ISSUER || !audValid) {
    return { ok: false, error: "JWT issuer or audience mismatch" };
  }

  const jti = String(payload.jti ?? "");
  if (jti && isTokenRevoked(jti)) {
    return { ok: false, error: "JWT token has been revoked" };
  }

  return {
    ok: true,
    principal: {
      sub: String(payload.sub),
      email: String(payload.email ?? ""),
      role: resolveRole(String(payload.telcosure_role ?? "customer_readonly")),
      tenantId: String(payload.tenant_id ?? "default"),
      jti,
      exp: payload.exp,
    },
  };
}
