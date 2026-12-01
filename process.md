# TelcoSure Architecture & Engineering Process (`process.md`)

This document explains in depth **what TelcoSure is**, **the exact engineering problems it solves**, and **how every layer works internally** across both the live Express/Node.js runtime (`server.ts` + `src/`) and the polyglot microservices monorepo (`backend-suite/`).

---

## 1. What TelcoSure Is

TelcoSure is a unified, high-throughput backend platform and interactive engineering workbench serving two tightly coupled enterprise domains:

1. **Telecommunications Core (5G Slicing, CDR Rating & NOC Automation)**
   - Ingests high-frequency **Call Detail Records (CDRs)** across 5G network slices (`eMBB`, `URLLC`, `mMTC`), monitors cell-tower `p99` latency and packet loss, enforces international roaming bill-shock thresholds (`> 2.5 GB` anomalies), and routes events deterministically without hot partitions.
2. **Insurance Core (Underwriting, Fraud Triage & Claims Settlement)**
   - Verifies policy coverage, evaluates incoming claims using deterministic + AI-assisted fraud scoring, orchestrates multi-step financial reservations and payouts with durable saga compensation, and audits unstructured evidence alongside double-entry financial ledgers.

### Dual-Execution Design in This Repository
- **Live Operations Gateway & Console (`server.ts` + `src/`)**: A self-contained Node.js 22 + Express + React 19 application backed by **SQLite WAL** (`.telcosure-data/telcosure.db`) and persistent **RSA-2048 JWK** OIDC keys (`.telcosure-data/oidc-keys.json`). It lets engineers exercise authentication, RBAC field masking, GraphQL batching, gRPC evaluation, consistent-hash routing, Prometheus scraping, SSE tracing, and Gemini RAG/tool-calling live without needing a local Docker cluster.
- **Deployable Polyglot Microservices Suite (`backend-suite/`)**: The multi-service production blueprint designed for **1,000,000+ requests/hour** (~278 RPS sustained, 1,500+ RPS burst), separating edge gateways (FastAPI + `grpc.aio`, Envoy), federated GraphQL BFF (Apollo Server 4 + Prisma), transactional core (Django 5 + Celery), streaming & workflows (Kafka, Temporal.io, Apache Druid, PySpark), AI RAG inference (`pgvector` + Gemini/OpenAI/Claude), and AWS EKS/ECS/Lambda/KEDA infrastructure.

---

## 2. What Problems It Solves

| Production Failure Mode | Why Naive Systems Break | How TelcoSure Solves It |
|---|---|---|
| **Burst Traffic Exhausting DB Connections (1M+ req/hr)** | Direct app-to-Postgres connections saturate `max_connections` under 1,500 RPS spikes; synchronous handlers block workers. | Async FastAPI workers (`uvicorn`/`gunicorn`) + **PgBouncer** transaction pooling (`max_client_conn=2000`, `default_pool_size=60`), bounded Redis Lua sliding-window rate limiting, and **KEDA** autoscaling (`6 → 48` pods). |
| **Kafka Hot Partitions & Out-of-Order CDR Billing** | Random Kafka partitioning breaks per-subscriber CDR ordering; naive hash `% N` causes massive rebalancing stalls when partitions change. | `ConsistentHashRing` with **64–128 virtual nodes per partition** across 32 partitions keyed by `subscriber_id`, preserving strict per-subscriber order with uniform distribution (`>= 28/32` partitions active). |
| **Table Bloat & Vacuum Stalls on Billions of CDR Rows** | Unpartitioned Postgres tables degrade B-tree indexes and trigger long autovacuum locks during multi-million-row ingestion. | Declarative **`PARTITION BY RANGE (recorded_at)`** monthly tables paired with compact **BRIN indexes** (`idx_cdr_recorded_brin`) and partial indexes (`WHERE anomaly_flag = TRUE`). |
| **Partial / Double Financial Payouts on Claim Failure** | Calling fraud check -> evidence upload -> MySQL payout inside plain HTTP requests leaves money reserved or double-paid when a downstream service crashes mid-flight. | **Temporal.io `ClaimAdjudicationWorkflow` Saga** with automatic retries + compensating `release_claim_reserve` activity on high fraud (`>= 0.70`) or exception, plus MySQL `UNIQUE KEY uq_ledger_idempotency`. |
| **GraphQL N+1 Query Storms & Nested Query DoS** | Resolving `claims { policy { subscriber { ... } } }` fires `1 + N` SQL queries per request, and deeply nested recursive queries freeze Node event loops. | Static AST guards (**`depthLimit(5)`**, complexity budget `100`/`120` with list multipliers) + **DataLoader** per-request `IN (...)` batching collapsing `N` policy lookups into 1 SQL query. |
| **Accidental PII / Reserve Leaks Across User Roles** | Returning raw ORM models exposes `imsi_hash`, `fraud_risk_score`, or `internal_reserve_usd` to unauthorized adjusters or customers. | **Zero-trust RS256 OIDC JWT** verification + **field-level RBAC allowlists** at both REST handlers and GraphQL field resolvers (`[REDACTED_BY_RBAC]` / `null`). |
| **Hallucinated AI Decisions & LLM Vendor Outages** | Prompting an LLM without live DB grounding produces fabricated policy limits; relying on a single LLM API causes complete adjudication outage during provider downtime. | **Hybrid RAG (`pgvector` HNSW + Postgres FTS via Reciprocal Rank Fusion)** + **Tool-Calling Agents** querying live SQL records + `MultiLLMRouter` circuit-breaker failover (`Gemini → OpenAI → Claude`). |
| **Polyglot Workload Contention (OLTP vs. Ledger vs. Analytics)** | Running heavy cell-tower latency aggregations, unstructured PDF OCR blobs, and financial ledger writes on one database starves OLTP checkout/intake. | Workload isolation: **PostgreSQL** (transactional state + vectors), **Aurora MySQL** (InnoDB double-entry ledger), **MongoDB** (`$jsonSchema` evidence bundles), **Apache Druid** (sub-second OLAP rollups), and **PySpark** (hourly Parquet lake ETL). |

---

## 3. How It Works Under the Hood (Step-by-Step Processes)

### Process A: Zero-Trust Authentication, Key Lifecycle & Rate Limiting
1. **OIDC Key Management (`src/server/oidcAuth.ts` & `fastapi_gateway/app/security.py`)**:
   - In production microservices (`fastapi_gateway`, `graphql_bff`), bearer tokens are verified against your external IdP's JWKS endpoint (`OIDC_JWKS_URI` via PyJWT `PyJWKClient` / `jose` `createRemoteJWKSet` with key caching).
   - In the standalone Node gateway (`server.ts`), if `OIDC_PRIVATE_KEY_PEM` / `OIDC_PUBLIC_KEY_PEM` are unset or invalid, `loadOrCreateRsaKeyPair()` generates an **RSA-2048** keypair and persists it atomically (`0o600`) as **JWK** inside `.telcosure-data/oidc-keys.json` (avoiding OpenSSL PEM decoder failures and keeping tokens valid across restarts).
   - Public keys are exposed at `/.well-known/jwks.json` alongside `/.well-known/openid-configuration`.
2. **Token Minting Guard & Revocation (`server.ts`, `sqliteDb.ts`)**:
   - In `NODE_ENV=production` (when `ENABLE_DEMO_TOKEN_MINT !== "true"`), `POST /api/v1/auth/token` requires `client_secret` matching `OIDC_CLIENT_SECRET` via constant-time `crypto.timingSafeEqual`.
   - `POST /api/v1/auth/revoke` records the JWT's `jti` and `exp` into SQLite `revoked_tokens` (pruning expired entries automatically), and `verifyOidcBearerToken` rejects revoked tokens with HTTP `401`.
3. **Atomic Sliding-Window Rate Limiting**:
   - **FastAPI + Redis (`backend-suite/services/fastapi_gateway/app/main.py`)**: Executes an atomic **Redis Lua script** (`ZREMRANGEBYSCORE` -> `ZCARD` -> `ZADD` -> `PEXPIRE`) keyed by `rl:sliding:{sub}:{path}` so distributed workers share exact per-window counts with zero race conditions (`2000 req/min` for `platform_admin`, `300 req/min` standard).
   - **Live Express Gateway (`src/server/security.ts`)**: Mirrors the same sliding-window algorithm in memory per `{sub}:{path}` bucket with role quotas (`120` down to `15` per 30s), returning `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, and `429 Retry-After`, while a `60s` `.unref()` sweep + `MAX_BUCKETS = 50,000` cap prevents memory leaks.

---

### Process B: High-Throughput Telecom CDR Ingestion & Partitioning
1. **Ingress Validation & Idempotency**:
   - Requests to `POST /api/v1/telecom/cdrs/ingest` (Express) or `POST /api/v1/telecom/cdrs` (FastAPI) require `telecom_noc` or `platform_admin` role and strict schema validation (`SUB-*` subscriber ID, `TWR-*` tower ID, allowed AWS region, `5G` slice enum `eMBB | URLLC | mMTC`, positive duration/bytes, and `X-Idempotency-Key` in FastAPI).
2. **Consistent-Hash Kafka Routing (`kafka_pipeline.py` & `security.ts`)**:
   - `subscriber_id` is hashed onto a 32-partition ring (`ConsistentHashRing`) where each physical partition owns 64–128 virtual nodes (`md5("p-{p}-v-{v}")`).
   - Binary search (`bisect_right`) maps the subscriber hash to a deterministic partition `0..31` (and PostgreSQL shard `partition % 3`), guaranteeing ordered CDR processing per subscriber without partition hot-spotting.
3. **Anomaly Detection, DLQ & OLAP Rollup**:
   - Roaming CDRs exceeding **2.5 GB** (`2,500,000,000` bytes) trigger `anomaly_flag = true`.
   - Kafka consumers (`consume_with_dlq`) commit offsets manually (`enable_auto_commit=False`) and route malformed/poison messages to `{topic}.dlq`.
   - **Apache Druid** ingests streams for sub-second tower latency/packet-loss rollups, while **PySpark** (`etl_spark_job.py`) computes hourly `percentile_approx(duration_ms, 0.99)` aggregations into partitioned Parquet lakes.

---

### Process C: Insurance Claim Adjudication & Temporal Saga Compensation
1. **Intake & Persistent Storage**:
   - `POST /api/v1/insurance/claims/adjudicate` validates policy existence, policy format (`POL-*`), positive claim amount (`<= $5,000,000`), and incident narrative length.
   - Evidence metadata and attachments (`POLICE_REPORT_PDF`, `ADJUSTER_PHOTO`, `TELEMATICS_PCAP`, `HOSPITAL_EDI_837`) are structured for **MongoDB** (`claim_evidence_bundles` with `$jsonSchema` validation and SHA-256 integrity digests).
2. **Temporal.io Durable Workflow (`temporal_workflows.py`)**:
   - **Step 1 — `reserve_claim_funds`**: Reserves claim funds provisionally with retry policy (`initial_interval=2s`, `maximum_attempts=4`).
   - **Step 2 — `run_ai_fraud_triage`**: Evaluates claim amount (`> $75,000` adds `+0.42`), loss patterns (`"stolen"` / `"unattended"` adds `+0.25`), and AI policy rubrics to compute `fraud_risk_score` (`0.00–0.99`).
   - **Step 3 — Branch & Compensate**:
     - If `fraud_risk_score >= 0.70`, the workflow executes compensating activity **`release_claim_reserve`**, halts payout, and marks status `SIU_ESCALATION`.
     - If `0.35 <= score < 0.70`, routes to `ADJUSTER_REVIEW`.
     - If approved (`< 0.35`), executes **`settle_mysql_ledger`**, writing an immutable double-entry row (`debit_account`, `credit_account`, `amount_cents`, `uq_ledger_idempotency`) into **Aurora MySQL**.
     - On any unexpected exception after fund reservation, the `except` block guarantees `release_claim_reserve` runs so funds are never stranded.

---

### Process D: GraphQL BFF, Query Guards, DataLoader Batching & Field Masking
1. **Static Query Guards (`graphqlEngine.ts` & `graphql_bff/src/server.ts`)**:
   - Before any database read executes, the AST / selection tree is checked against **`MAX_DEPTH = 5`** and **`MAX_COMPLEXITY = 100`** (`120` in Apollo with `listFactor=10`). Queries exceeding either bound are rejected immediately with HTTP `400`.
2. **DataLoader / SQL `IN` Batching**:
   - Resolving `claims { policy { subscriber { ... } } }` collects all distinct `policyId` values into a single `SELECT ... WHERE policy_id IN (...)` query and all `subscriberId` values into a single `SELECT ... WHERE subscriber_id IN (...)` query, recording `dataloaderBatches` and `unbatchedQueriesAvoided` in `extensions.telemetry`.
3. **Field-Level RBAC Enforcement**:
   - `Claim.fraudRiskScore` is nulled/redacted unless the caller's JWT role is `platform_admin`, `underwriter_lead`, or `claims_adjuster`.
   - `Claim.internalReserveUsd` is nulled/redacted unless role is `platform_admin` or `underwriter_lead`.
   - `Subscriber.imsiHash` is redacted unless role is `platform_admin` or `telecom_noc`.

---

### Process E: High-Speed gRPC Services (`protos/telcosure.proto`)
- **`TelecomGatewayService`** exposes `IngestCDRBatch` (batch deduplication by `event_id`), `StreamTelemetry` (bidirectional HTTP/2 stream emitting `WARNING`/`CRITICAL` `TelemetryAlert`s when `p99_latency_ms > 30` or `packet_loss_pct > 0.35`), and `GetSubscriberUsage`.
- **`InsuranceClaimsService`** exposes `EvaluateClaimRisk` and `VerifyPolicyCoverage`.
- **Envoy Proxy (`envoy-grpc-proxy.yaml`)** terminates external HTTP/2 + REST traffic and routes gRPC frames across services with `TracingServerInterceptor` propagating `x-trace-id` and `grpc_health.v1` readiness checks.

---

### Process F: Hybrid AI RAG, Reciprocal Rank Fusion & Tool-Calling Agents
1. **Hybrid Retrieval (`rag_pipeline.py` & `geminiRagAgent.ts`)**:
   - Embeds the operator query using **`gemini-embedding-2`** (768 dimensions).
   - **Production Postgres (`rag_knowledge_chunks`)**: Runs two CTEs in parallel — `pgvector` HNSW cosine similarity (`embedding <=> $1::vector`, `m=16`, `ef_construction=64`) and PostgreSQL full-text `ts_rank_cd` over a GIN index — and fuses rankings via **Reciprocal Rank Fusion**:
     `rrf_score = 1 / (60 + vec_rank) + COALESCE(1 / (60 + lex_rank), 0)`.
   - **Live Node Gateway (`sqliteDb.ts` + `geminiRagAgent.ts`)**: Scores cached `gemini-embedding-2` vectors (`0.78 * cosine + 0.22 * lexical`, falling back cleanly to lexical scoring if embeddings are unavailable).
2. **Multi-Provider Circuit-Breaker Router (`router.py`)**:
   - Attempts the caller's preferred LLM (`gemini-4-hydrogen`, OpenAI `gpt-4o`, or Anthropic `claude-3-7-sonnet-latest`) and automatically fails over across the remaining providers on API errors or timeouts.
3. **Grounded Tool Execution Loop (`agents.py` & `geminiRagAgent.ts`)**:
   - Passes tool declarations (`lookup_subscriber_cdr`, `evaluate_policy_coverage` / `evaluate_insurance_claim`, `query_druid_tower_telemetry`) to `gemini-4-hydrogen`.
   - When the model emits `function_calls`, the backend executes parameterized SQL queries against SQLite/PostgreSQL and feeds `functionResponse` parts back into a second model turn so answers cite both KB documents (`[1]`, `[2]`) and exact live database values.

---

### Process G: Polyglot ORM Routing, Observability & Cloud Scaling
- **Django Polyglot DB Router (`apps/core/routers.py`)**: Automatically directs `billing_ledger` models to `billing_mysql`, write queries and `force_primary=True` reads to PostgreSQL `default` (PgBouncer), and analytical reads to PostgreSQL `replica`, while `event_outbox` guarantees reliable transactional publishing to Kafka.
- **Observability (`telemetry.ts`, `otel-collector-config.yaml`, `prometheus.yml`)**: Every request receives an `X-Trace-Id`, records latency into Prometheus histogram buckets (`telcosure_http_request_duration_ms_bucket{le="5|10|25|50|100|250|1000|+Inf"}`), increments auth/rate-limit/DataLoader/Temporal counters at `/metrics`, and broadcasts real-time events over `/api/v1/telemetry/stream` (SSE).
- **Cloud Autoscaling & Deployment (`aws-eks-gpu-terraform.tf`, `k8s-hpa-keda.yaml`, `github-actions-ci-cd.yml`)**:
  - Terraform separates general compute (`c7i.2xlarge`, 4–24 nodes) from AI inference (`g5.2xlarge` NVIDIA A10G GPU nodes tainted `nvidia.com/gpu=true:NoSchedule`).
  - KEDA scales `fastapi-gateway` from `6` to `48` replicas when per-pod RPS exceeds `60` or Kafka `telcosure-enrichment-cg` consumer lag exceeds `5,000` messages.
  - Graceful shutdown (`SIGTERM`/`SIGINT`) closes SSE streams, stops HTTP listeners (`closeAllConnections`), and runs `PRAGMA wal_checkpoint(TRUNCATE)` on SQLite so zero transactions are lost during rolling restarts.
