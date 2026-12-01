import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

const DATA_DIR = path.resolve(process.cwd(), ".telcosure-data");
if (!fs.existsSync(DATA_DIR)) {
  fs.mkdirSync(DATA_DIR, { recursive: true });
}

const DB_PATH = path.join(DATA_DIR, "telcosure.db");
export const db = new DatabaseSync(DB_PATH);

db.exec(`
  PRAGMA journal_mode = WAL;
  PRAGMA synchronous = NORMAL;
  PRAGMA foreign_keys = ON;

  CREATE TABLE IF NOT EXISTS subscribers (
    subscriber_id TEXT PRIMARY KEY,
    msisdn_masked TEXT NOT NULL,
    imsi_hash TEXT NOT NULL UNIQUE,
    plan_tier TEXT NOT NULL,
    home_region TEXT NOT NULL,
    roaming_enabled INTEGER NOT NULL DEFAULT 1,
    monthly_quota_gb INTEGER NOT NULL DEFAULT 100,
    used_gb REAL NOT NULL DEFAULT 0,
    slice_type TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS cell_towers (
    tower_id TEXT PRIMARY KEY,
    region_code TEXT NOT NULL,
    status TEXT NOT NULL,
    p99_latency_ms REAL NOT NULL,
    packet_loss_pct REAL NOT NULL,
    active_sessions INTEGER NOT NULL
  );

  CREATE TABLE IF NOT EXISTS policies (
    policy_id TEXT PRIMARY KEY,
    subscriber_id TEXT NOT NULL REFERENCES subscribers(subscriber_id),
    product_line TEXT NOT NULL,
    coverage_limit_usd REAL NOT NULL,
    deductible_usd REAL NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    exclusions_json TEXT NOT NULL DEFAULT '[]'
  );

  CREATE TABLE IF NOT EXISTS claims (
    claim_id TEXT PRIMARY KEY,
    policy_id TEXT NOT NULL REFERENCES policies(policy_id),
    claim_type TEXT NOT NULL,
    claimed_amount_usd REAL NOT NULL,
    internal_reserve_usd REAL NOT NULL,
    fraud_risk_score REAL NOT NULL,
    status TEXT NOT NULL,
    temporal_workflow_id TEXT NOT NULL,
    mongo_evidence_id TEXT NOT NULL,
    incident_summary TEXT NOT NULL,
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS cdrs (
    event_id TEXT PRIMARY KEY,
    subscriber_id TEXT NOT NULL,
    tower_id TEXT NOT NULL,
    region_code TEXT NOT NULL,
    slice_type TEXT NOT NULL,
    duration_ms INTEGER NOT NULL,
    bytes_transferred INTEGER NOT NULL,
    is_roaming INTEGER NOT NULL DEFAULT 0,
    anomaly_flag INTEGER NOT NULL DEFAULT 0,
    partition_id INTEGER NOT NULL,
    recorded_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS rag_docs (
    chunk_id TEXT PRIMARY KEY,
    domain TEXT NOT NULL,
    title TEXT NOT NULL,
    source_uri TEXT NOT NULL,
    content TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS audit_traces (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL,
    protocol TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    status_code INTEGER NOT NULL,
    duration_ms REAL NOT NULL,
    role TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS revoked_tokens (
    jti TEXT PRIMARY KEY,
    expires_at INTEGER NOT NULL,
    revoked_at TEXT NOT NULL
  );

  CREATE INDEX IF NOT EXISTS idx_claims_created ON claims(created_at DESC);
  CREATE INDEX IF NOT EXISTS idx_cdrs_recorded ON cdrs(recorded_at DESC);
  CREATE INDEX IF NOT EXISTS idx_audit_id ON audit_traces(id DESC);
  CREATE INDEX IF NOT EXISTS idx_revoked_exp ON revoked_tokens(expires_at);
`);

export function isTokenRevoked(jti: string): boolean {
  if (!jti) return false;
  const row = db.prepare("SELECT jti FROM revoked_tokens WHERE jti = ?").get(jti);
  return Boolean(row);
}

export function revokeTokenInDb(jti: string, expiresAtSec: number): void {
  if (!jti) return;
  const nowSec = Math.floor(Date.now() / 1000);
  db.prepare("DELETE FROM revoked_tokens WHERE expires_at < ?").run(nowSec);
  db.prepare(
    "INSERT OR REPLACE INTO revoked_tokens (jti, expires_at, revoked_at) VALUES (?, ?, ?)"
  ).run(jti, expiresAtSec, new Date().toISOString());
}

export function checkpointAndCloseDb(): void {
  try {
    db.exec("PRAGMA wal_checkpoint(TRUNCATE);");
    db.close();
  } catch {
    // ignore if already closed
  }
}

function seedInitialData(): void {
  const subCount = (db.prepare("SELECT COUNT(*) AS c FROM subscribers").get() as { c: number }).c;
  if (subCount > 0) return;

  const insertSub = db.prepare(`
    INSERT INTO subscribers (subscriber_id, msisdn_masked, imsi_hash, plan_tier, home_region, roaming_enabled, monthly_quota_gb, used_gb, slice_type)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
  `);
  insertSub.run("SUB-884210", "+1-***-***-4821", "sha256:9f82c1a40b7e3d229c4a", "5G_ENTERPRISE_URLLC", "us-east-1", 1, 500, 312.4, "URLLC");
  insertSub.run("SUB-419032", "+91-*****-*9032", "sha256:44b19e08d11f7c6a82e1", "5G_PRO_100GB", "ap-south-1", 1, 100, 94.8, "eMBB");
  insertSub.run("SUB-773190", "+44-****-**3190", "sha256:c0318a92b7e5f00419ad", "5G_IOT_FLEET", "eu-west-1", 0, 250, 41.2, "mMTC");
  insertSub.run("SUB-209415", "+81-**-****-9415", "sha256:7d12e8431a9c0b5532ef", "5G_ENTERPRISE_UNLIMITED", "ap-northeast-1", 1, 1000, 688.1, "URLLC");

  const insertTower = db.prepare(`
    INSERT INTO cell_towers (tower_id, region_code, status, p99_latency_ms, packet_loss_pct, active_sessions)
    VALUES (?, ?, ?, ?, ?, ?)
  `);
  insertTower.run("TWR-APSOUTH-042", "ap-south-1", "CONGESTED", 38.4, 0.42, 14820);
  insertTower.run("TWR-USEAST-108", "us-east-1", "NOMINAL", 11.2, 0.04, 9410);
  insertTower.run("TWR-EUWEST-019", "eu-west-1", "NOMINAL", 13.7, 0.07, 7290);
  insertTower.run("TWR-APNE-007", "ap-northeast-1", "DEGRADED", 64.9, 1.18, 18340);

  const insertPol = db.prepare(`
    INSERT INTO policies (policy_id, subscriber_id, product_line, coverage_limit_usd, deductible_usd, active, exclusions_json)
    VALUES (?, ?, ?, ?, ?, ?, ?)
  `);
  insertPol.run("POL-TELE90412", "SUB-884210", "CYBER_TELECOM", 250000, 2500, 1, JSON.stringify(["Unpatched firmware > 90 days", "Intentional SIM-swap insider act"]));
  insertPol.run("POL-AUTO33891", "SUB-419032", "AUTO", 85000, 1000, 1, JSON.stringify(["Commercial rideshare without endorsement", "Unlicensed operator"]));
  insertPol.run("POL-HLTH77120", "SUB-773190", "HEALTH", 500000, 1500, 1, JSON.stringify(["Elective cosmetic procedures"]));
  insertPol.run("POL-PROP55209", "SUB-209415", "PROPERTY", 1200000, 5000, 1, JSON.stringify(["Gradual water seepage", "War or nuclear peril"]));

  const insertClaim = db.prepare(`
    INSERT INTO claims (claim_id, policy_id, claim_type, claimed_amount_usd, internal_reserve_usd, fraud_risk_score, status, temporal_workflow_id, mongo_evidence_id, incident_summary, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `);
  insertClaim.run("CLM-90412A", "POL-TELE90412", "CYBER_TELECOM", 42500, 48000, 0.19, "APPROVED", "wf-claim-CLM-90412A", "674c9012f1a83c0012a901", "5G private edge gateway outage and SIM-roaming traffic spike during firmware rollback.", "2026-11-30T05:18:00Z");
  insertClaim.run("CLM-33891B", "POL-AUTO33891", "AUTO", 82400, 90000, 0.78, "SIU_ESCALATION", "wf-claim-CLM-33891B", "674c9012f1a83c0012a902", "Vehicle reported stolen while unattended in unmonitored lot 48 hours after coverage limit increase.", "2026-11-30T05:44:00Z");
  insertClaim.run("CLM-77120C", "POL-HLTH77120", "HEALTH", 14200, 15000, 0.11, "SETTLED", "wf-claim-CLM-77120C", "674c9012f1a83c0012a903", "Emergency orthopedic hospitalization with verified hospital EDI 837 invoice.", "2026-11-30T06:02:00Z");
  insertClaim.run("CLM-55209D", "POL-PROP55209", "PROPERTY", 118000, 135000, 0.44, "ADJUSTER_REVIEW", "wf-claim-CLM-55209D", "674c9012f1a83c0012a904", "Roof and HVAC chiller storm damage at Tokyo regional switching facility.", "2026-11-30T06:21:00Z");

  const insertCdr = db.prepare(`
    INSERT INTO cdrs (event_id, subscriber_id, tower_id, region_code, slice_type, duration_ms, bytes_transferred, is_roaming, anomaly_flag, partition_id, recorded_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
  `);
  insertCdr.run("cdr-9a81f02c11", "SUB-884210", "TWR-USEAST-108", "us-east-1", "URLLC", 18400, 842019200, 0, 0, 11, "2026-11-30T06:30:12Z");
  insertCdr.run("cdr-7b22d84e90", "SUB-419032", "TWR-APSOUTH-042", "ap-south-1", "eMBB", 42100, 4294967296, 1, 1, 23, "2026-11-30T06:31:45Z");
  insertCdr.run("cdr-3c91a44b19", "SUB-773190", "TWR-EUWEST-019", "eu-west-1", "mMTC", 2150, 1248000, 0, 0, 5, "2026-11-30T06:32:08Z");
  insertCdr.run("cdr-1e05f98c77", "SUB-209415", "TWR-APNE-007", "ap-northeast-1", "URLLC", 9320, 1940220100, 1, 1, 19, "2026-11-30T06:34:01Z");

  const insertDoc = db.prepare(`
    INSERT INTO rag_docs (chunk_id, domain, title, source_uri, content)
    VALUES (?, ?, ?, ?, ?)
  `);
  insertDoc.run("doc-telco-urllc-sla", "telecom", "5G URLLC Enterprise SLA & Latency Remediation Policy", "kb://telecom/5g-urllc-sla-v4", "5G URLLC slices guarantee p99 latency below 15ms and packet loss below 0.1%. When a cell tower exceeds 30ms p99 latency or 0.35% packet loss for 3 consecutive 10s telemetry frames, NOC automation triggers a Temporal remediation workflow, shifts traffic to adjacent gNodeB cells, and issues automatic SLA service credits (10% monthly MRC).");
  insertDoc.run("doc-telco-roaming-cap", "telecom", "International Roaming CDR Anomaly & Bill-Shock Safeguards", "kb://telecom/roaming-cdr-rules", "Roaming Call Detail Records exceeding 2.5 GB within a 60-minute window or triggering an anomaly_flag=true must be throttled via Redis Pub/Sub policy-control events within 500ms. Subscribers on 5G_PRO_100GB receive an SMS warning at 80% quota and automatic roaming cap enforcement at 95% unless enterprise override is active.");
  insertDoc.run("doc-ins-fraud-siu", "insurance", "Special Investigations Unit (SIU) Fraud Triage Rubric", "kb://insurance/siu-fraud-rubric-2026", "Claims with fraud_risk_score >= 0.70 must be routed to SIU_ESCALATION via Temporal ClaimAdjudicationWorkflow, halting MySQL ledger settlement and releasing provisional reserves. Red flags include claims > $75,000, policy limit increases within 72 hours prior to loss, and unattended theft patterns.");
  insertDoc.run("doc-ins-cyber-telecom", "insurance", "Cyber-Telecom Equipment & Network Outage Underwriting Guide", "kb://insurance/cyber-telecom-underwriting", "POL-TELE90412 series policies cover 5G edge gateway hardware failures, accidental firmware rollback outages, and unauthorized roaming abuse up to $250,000 with a $2,500 deductible. Exclusions apply if device firmware is more than 90 days behind security patch baseline or involves intentional insider SIM-swap.");
  insertDoc.run("doc-ins-auto-fasttrack", "insurance", "Auto Telematics & Fast-Track Claim Settlement Criteria", "kb://insurance/auto-fasttrack-v2", "Auto claims under $15,000 with fraud_risk_score < 0.25 and corroborated telematics CDR tower handoff logs qualify for AUTO_APPROVE settlement within 4 minutes. Claims above $50,000 require senior adjuster verification and MongoDB photo evidence integrity hashing.");
  insertDoc.run("doc-arch-1m-rph", "architecture", "1M Requests/Hour Scaling & DataStore Partitioning Blueprint", "kb://architecture/1m-rph-scaling", "1,000,000 requests/hour equals 278 req/s sustained with 1,500+ req/s burst headroom. FastAPI async workers behind AWS ALB + KEDA autoscaling handle REST/gRPC ingress, Redis Lua scripts enforce atomic sliding-window rate limits, PgBouncer transaction pooling protects PostgreSQL primaries, and Kafka consistent-hash rings distribute CDR events across 32 partitions without hot spots.");
}

seedInitialData();
