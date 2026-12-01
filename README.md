# TelcoSure — Distributed Telecom & Insurance Backend Platform

TelcoSure is a dual-domain enterprise backend platform built for **Telecommunications** (5G network slicing, Call Detail Record ingestion, tower telemetry, roaming anomaly detection) and **Insurance** (underwriting verification, AI-assisted fraud triage, durable claim adjudication sagas, double-entry billing ledgers), engineered for **1,000,000+ requests/hour** (~278 req/s sustained, 1,500+ req/s burst).

It ships in two integrated layers inside this repository:

1. **Live Interactive Gateway & Operations Console (`server.ts` + `src/`)**: Runs immediately on Node.js (`v22+`) with **SQLite WAL** persistence, persistent **RS256 OIDC JWT/JWKS** authentication + token revocation, **GraphQL** depth/complexity guards with `IN`-clause batching and field-level RBAC redaction, **gRPC-style** domain evaluators, sliding-window rate limiting, **Prometheus** `/metrics`, live **SSE** distributed traces, and server-side **Gemini RAG + function-calling agents**.
2. **Polyglot Production Microservices Monorepo (`backend-suite/`)**: Complete Python, TypeScript, SQL, Protobuf, Docker, Kubernetes/KEDA, Terraform, and Locust codebase downloadable directly from the UI (`Download Backend ZIP`) or runnable locally/in AWS.

---

## What the App Does & How to Use It

### Core Capabilities
- **Telecom Ingestion & Slicing**: Validates 5G CDR payloads (`eMBB`, `URLLC`, `mMTC`) with Zod/Pydantic, computes deterministic consistent-hash partitions across **32 Kafka partitions**, detects high-volume roaming anomalies (`> 2.5 GB`), and tracks cell-tower `p99` latency & packet loss.
- **Insurance Claims & Durable Sagas**: Evaluates claim fraud risk (`AUTO_APPROVE`, `ADJUSTER_REVIEW`, `SIU_ESCALATION`), assigns Temporal workflow IDs and MongoDB evidence references, and separates financial ledgers from analytical policy tables.
- **Zero-Trust Security & RBAC**: Issues/verifies cryptographic **RS256** JWTs (`/.well-known/jwks.json`), supports token revocation (`POST /api/v1/auth/revoke`), enforces per-role sliding-window rate limits, and redacts sensitive fields (`imsiHash`, `fraudRiskScore`, `internalReserveUsd`) at the API and GraphQL resolver layer.
- **AI RAG & Tool-Calling Adjudication**: Retrieves domain manuals (5G URLLC SLAs, roaming safeguards, SIU fraud rubrics, 1M req/hr scaling rules) using `gemini-embedding-2` (with lexical fallback) and executes live database tool calls (`lookup_subscriber_cdr`, `evaluate_insurance_claim`, `query_druid_tower_telemetry`) via `gemini-4-hydrogen`.

### Using the Web Console
Open the web UI (`http://localhost:3000`) and use the **OIDC RS256 Principal** selector in the left sidebar (`platform_admin`, `underwriter_lead`, `claims_adjuster`, `telecom_noc`, `customer_readonly`). Changing roles immediately mints a signed RS256 JWT and updates field-level authorization across all tabs:

1. **Architecture & Capacity**: System topology, live request/latency/error counters, cell-tower health telemetry, and real-time SSE trace stream.
2. **API, gRPC & GraphQL**: Test authenticated REST CDR ingestion & claim adjudication, invoke `TelecomGatewayService` / `InsuranceClaimsService` gRPC methods, run GraphQL queries with depth/complexity/N+1 DataLoader batch telemetry, and inspect field redaction per role.
3. **AI RAG & Tool Agents**: Run grounded telecom/insurance queries against retrieved policy chunks and inspect the live tool-call execution trace (`GEMINI_API_KEY` required on the server).
4. **Data, Kafka & Temporal**: Inspect SQLite/PostgreSQL/MySQL/MongoDB persistence records, test consistent-hash partition routing across 32 Kafka partitions, and submit Temporal claim workflows.
5. **Cloud, Security & Load**: Inspect Prometheus OpenMetrics output (`/metrics`), sliding-window rate-limit headers (`X-RateLimit-*`), and trigger burst/rate-limit verification.
6. **Python Codebase**: Browse all files inside `backend-suite/` with search/filtering and export the entire polyglot repository as `telcosure-backend-suite.zip`.

---

## Repository Layout

```text
.
├── server.ts                         # Live Express + Vite/SPA gateway, OIDC/JWKS, GraphQL, REST, gRPC-sim, SSE, Prometheus
├── src/
│   ├── App.tsx                       # Console shell, role switcher, SSE trace subscriber, ZIP exporter
│   ├── components/console/           # 6 interactive workbench tabs
│   └── server/
│       ├── sqliteDb.ts               # Node node:sqlite WAL schema, seed data, token revocation store
│       ├── oidcAuth.ts               # Persistent RSA-2048 JWK signing, external JWKS federation, JTI blocklist
│       ├── security.ts               # RBAC permissions, bounded sliding-window limiter, consistent hashing, Zod schemas
│       ├── graphqlEngine.ts          # GraphQL depth/complexity validator, SQL IN-batching, RBAC field masking
│       ├── geminiRagAgent.ts         # Server-side @google/genai embeddings + tool-calling agent
│       └── telemetry.ts              # Prometheus OpenMetrics renderer & SSE trace broadcaster
└── backend-suite/                    # Full polyglot production monorepo
    ├── protos/telcosure.proto        # Protobuf3 TelecomGatewayService & InsuranceClaimsService contracts
    ├── services/
    │   ├── fastapi_gateway/          # FastAPI async gateway (:8000) + grpc.aio server (:50051) + PyJWT JWKS RBAC
    │   ├── django_core/              # Django 5 + Celery + PolyglotReplicaRouter (PostgreSQL + MySQL billing ledger)
    │   ├── graphql_bff/              # Express + Apollo Server 4 + Prisma + DataLoader + jose JWKS (:4000)
    │   ├── ai_rag_orchestrator/      # FastAPI + pgvector HNSW/BM25 RRF + Multi-LLM router + tool agents (:8002)
    │   └── streaming_workflows/      # Kafka ConsistentHashRing + DLQ, Temporal.io sagas, Druid spec, PySpark ETL
    ├── infra/
    │   ├── docker-compose.yml        # Full local stack (Postgres+pgvector, PgBouncer, MySQL, Mongo, Redis, Kafka, Envoy)
    │   ├── envoy-grpc-proxy.yaml     # Envoy HTTP/2 & REST edge routing
    │   ├── sql/                      # 001_postgres_partitions_pgvector.sql, 002_mysql_billing_ledger.sql, 003_mongodb_indexes.js
    │   ├── aws-eks-gpu-terraform.tf  # Terraform EKS 1.31 + NVIDIA A10G GPU node group
    │   ├── aws-ecs-fargate.tf        # Terraform ECS Fargate definitions
    │   ├── aws-lambda-edge-auth.ts   # Lambda@Edge OIDC authorizer
    │   ├── k8s-hpa-keda.yaml         # KEDA autoscaler (Prometheus RPS + Kafka consumer lag triggers)
    │   └── github-actions-ci-cd.yml  # GitHub Actions CI/CD (ruff, pytest, AWS OIDC EKS rollout)
    └── tests/
        ├── test_distributed_invariants.py
        └── locustfile_1m_rph.py      # Locust 1,000,000 req/hr load-test suite
```

---

## Mode A — Running Locally (Node.js Gateway + Console)

Use this mode to run the web UI, SQLite WAL persistence, OIDC RS256 endpoints, GraphQL/REST/gRPC workbench, Prometheus metrics, and Gemini RAG locally with zero external containers.

### 1. Prerequisites
- **Node.js `>= 22.0.0`** (uses built-in `node:sqlite`)
- **npm** (or `bun`)

### 2. Installation & Environment Setup
```bash
npm install
cp .env.example .env
```

Edit `.env` as needed:
```env
PORT=3000
NODE_ENV=development

# Optional: enables live Gemini embeddings & tool-calling agent in the AI RAG tab
GEMINI_API_KEY="your-gemini-api-key"

# Leave blank locally to auto-generate and persist RSA-2048 JWKs in .telcosure-data/oidc-keys.json
OIDC_ISSUER="https://auth.telcosure.internal/realms/prod"
OIDC_AUDIENCE="telcosure-api-gateway"
OIDC_KEY_ID="telcosure-oidc-rs256-2026"
ENABLE_DEMO_TOKEN_MINT=true
```

### 3. Start in Development or Production Mode
```bash
# Development server (Express + Vite middleware on port 3000)
npm run dev

# Type-check & production build
npm run lint
npm run build

# Run built production server (NODE_ENV=production node server.ts)
NODE_ENV=production ENABLE_DEMO_TOKEN_MINT=true npm start
```
> **Production Token Mint Guard**: When `NODE_ENV=production` and `ENABLE_DEMO_TOKEN_MINT` is not `"true"`, `POST /api/v1/auth/token` rejects unauthenticated mint requests unless `client_secret` matches `OIDC_CLIENT_SECRET` (minimum 16 chars), or unless tokens are issued by your external OIDC IdP via `OIDC_JWKS_URI`.

### 4. Local Verification Commands
```bash
# Liveness & readiness probes (verifies SQLite SELECT 1 + JWKS readiness)
curl -s http://localhost:3000/healthz
curl -s http://localhost:3000/readyz

# Mint an RS256 token and call authenticated endpoints
TOKEN=$(curl -s -X POST http://localhost:3000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"role":"platform_admin"}' | node -e "const d=JSON.parse(require('fs').readFileSync(0,'utf8'));process.stdout.write(d.accessToken)")

curl -s http://localhost:3000/api/v1/telecom/cdrs -H "Authorization: Bearer $TOKEN"
curl -s -X POST http://localhost:3000/graphql -H "Content-Type: application/json" -H "Authorization: Bearer $TOKEN" \
  -d '{"query":"query { claims(limit: 4) { claimId status fraudRiskScore policy { policyId } } }"}'

# Revoke the token and verify subsequent access is rejected (401)
curl -s -X POST http://localhost:3000/api/v1/auth/revoke -H "Authorization: Bearer $TOKEN"
curl -i http://localhost:3000/api/v1/telecom/cdrs -H "Authorization: Bearer $TOKEN"

# Prometheus metrics
curl -s http://localhost:3000/metrics
```

---

## Mode B — Running the Full Polyglot Microservices Locally (`backend-suite/`)

Use this mode to run the complete distributed stack with PostgreSQL (`pgvector`), PgBouncer, MySQL, MongoDB, Redis, Apache Kafka, Envoy, FastAPI + gRPC, Django, GraphQL BFF, and the AI RAG Orchestrator.

### 1. Prerequisites
- **Docker Engine / Docker Desktop** with **Docker Compose v2**
- **Python `3.11+`** and **GNU `make`** (optional for running protobuf codegen and unit tests on host)

### 2. Configure Environment & Generate Protobuf Stubs
```bash
cd backend-suite
cp .env.example .env
```

Edit `backend-suite/.env` with strong local credentials and any LLM API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`), then generate Python gRPC stubs from `protos/telcosure.proto`:
```bash
python3 -m pip install grpcio-tools
make proto
```
*(This generates `telcosure_pb2.py` and `telcosure_pb2_grpc.py` inside `services/fastapi_gateway/app/generated/`.)*

### 3. Boot Containers & Run Migrations
```bash
# Build images and start all infrastructure + application services
make up

# Run Django migrations for PostgreSQL (primary) and MySQL (billing ledger)
make migrate
```

### 4. Exposed Local Service Ports
| Service | Port | Purpose |
|---|---|---|
| **Envoy Proxy** | `8080` | Unified edge HTTP/2 & REST ingress |
| **FastAPI Gateway** | `8000` | Async REST gateway (`uvicorn` / `gunicorn`) |
| **FastAPI gRPC Server** | `50051` | `TelecomGatewayService` & `InsuranceClaimsService` |
| **Django Core** | `8001` | ORM domain core + Celery admin |
| **Apollo GraphQL BFF** | `4000` | Federated GraphQL + Prisma + DataLoader (`POST /graphql`, `GET /healthz`) |
| **AI RAG Orchestrator** | `8002` | Hybrid `pgvector`/BM25 RAG (`/rag/query`, `/agent/adjudicate`) |
| **PgBouncer / Postgres 16** | `6432` / `5432` | Transaction-pooled PostgreSQL + `pgvector` partitions |
| **MySQL 8.4** | `3306` | Double-entry billing ledger |
| **MongoDB 8.0** | `27017` | Unstructured insurance evidence documents |
| **Redis 7.4** | `6379` | Sliding-window rate limiting & Pub/Sub |
| **Apache Kafka** | `9092` | KRaft event broker (`telecom.cdr.raw.v1`, `insurance.claims.intake.v1`) |

### 5. Run Unit Tests & 1M Req/Hr Load Test
```bash
# Run Python unit tests verifying consistent hashing, gRPC risk scoring, and Django DB routing
make test

# Run Locust headless benchmark targeting 1M requests/hour (~278+ RPS sustained)
pip install locust
make load-test-1m
```

Stop and clean up containers & volumes:
```bash
make down
```

---

## Cloud Deployment Guide (AWS EKS + GPU Nodes + CI/CD)

The `backend-suite/infra/` directory provides Infrastructure-as-Code and Kubernetes manifests for production AWS deployment.

### 1. Prerequisites
- **AWS CLI v2** authenticated (`aws sts get-caller-identity`)
- **Terraform `>= 1.9.0`**
- **`kubectl`**, **`helm`**, and **Docker** (multi-arch `buildx`)
- A **GitHub** repository with an AWS IAM OIDC deploy role (`AWS_OIDC_DEPLOY_ROLE` secret)
- A production **OIDC Identity Provider** (Amazon Cognito, Keycloak, Auth0, or Okta) exposing an RS256/ES256 JWKS endpoint

### 2. Provision AWS Compute (EKS + NVIDIA A10G GPU Node Group)
1. Review `backend-suite/infra/aws-eks-gpu-terraform.tf` (provisions **EKS 1.31** with `c7i.2xlarge` `api_compute` nodes and `g5.2xlarge` NVIDIA A10G `gpu_rag_inference` nodes) and `backend-suite/infra/aws-ecs-fargate.tf` for Fargate tasks.
2. Supply your `vpc_id` and `private_subnet_ids` variables and apply:
   ```bash
   cd backend-suite/infra
   terraform init
   terraform plan -var="vpc_id=vpc-xxxx" -var='private_subnet_ids=["subnet-aaa","subnet-bbb"]' -out=tfplan
   terraform apply tfplan
   aws eks update-kubeconfig --region ap-south-1 --name telcosure-prod-eks
   ```

### 3. Provision Managed Data Stores & Secrets
Before deploying pods into namespace `telcosure-prod`, provision and initialize:
1. **Amazon RDS PostgreSQL 16** (with `pgvector` extension enabled) behind **PgBouncer** — apply `backend-suite/infra/sql/001_postgres_partitions_pgvector.sql`.
2. **Amazon Aurora MySQL 8** — apply `backend-suite/infra/sql/002_mysql_billing_ledger.sql`.
3. **MongoDB / Amazon DocumentDB** — apply `backend-suite/infra/sql/003_mongodb_indexes.js`.
4. **Amazon ElastiCache Redis**, **Amazon MSK Kafka** (32 partitions for `telecom.cdr.raw.v1`), **Temporal Cloud / Self-hosted Temporal**, and **Apache Druid** (using `backend-suite/services/streaming_workflows/druid_ingestion_spec.json`).
5. Store runtime secrets (`POSTGRES_DSN`, `MYSQL_DSN`, `MONGO_URI`, `REDIS_URL`, `KAFKA_BOOTSTRAP_SERVERS`, `OIDC_ISSUER`, `OIDC_AUDIENCE`, `OIDC_JWKS_URI`, `OIDC_CLIENT_SECRET`, `DJANGO_SECRET_KEY`, `GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) in **AWS Secrets Manager** and sync via External Secrets Operator.

### 4. Configure Edge Auth, Autoscaling & Observability
- **Lambda@Edge OIDC Authorizer**: Deploy `backend-suite/infra/aws-lambda-edge-auth.ts` in front of CloudFront/ALB edge ingress to validate JWTs before traffic reaches compute nodes.
- **KEDA Autoscaling (1M+ Req/Hr)**: Install KEDA + Prometheus Operator on EKS, then apply `backend-suite/infra/k8s-hpa-keda.yaml` to autoscale `fastapi-gateway` between **6 and 48 replicas** based on Prometheus RPS (`http_requests_total`) and Kafka consumer lag (`telecom.cdr.raw.v1`).
- **OpenTelemetry & Prometheus**: Deploy the OTel Collector using `backend-suite/infra/otel-collector-config.yaml` and configure Prometheus scraping from `backend-suite/infra/prometheus.yml`.

### 5. Automated GitHub Actions CI/CD
Configure repository secret `AWS_OIDC_DEPLOY_ROLE` in GitHub **Settings → Secrets and variables → Actions** and install `.github/workflows/` from `backend-suite/infra/github-actions-ci-cd.yml`. On every push/PR, GitHub Actions runs `ruff check` and `pytest -q`, and on merges to `main` authenticates via AWS OIDC to build and roll out multi-arch container images to EKS.

---

## Live Gateway Endpoint Reference (`server.ts`)

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/healthz` | Public | Kubernetes liveness probe |
| `GET` | `/readyz` | Public | Readiness probe (`SELECT 1` SQLite check + JWKS key count) |
| `GET` | `/api/v1/health` | Public | Gateway status, storage engine, and active OIDC mode |
| `GET` | `/.well-known/openid-configuration` | Public | OIDC discovery document |
| `GET` | `/.well-known/jwks.json` | Public | Active RSA-2048 JWK public key set |
| `POST` | `/api/v1/auth/token` | Dev / `client_secret` | Issues RS256 JWT for the requested RBAC role |
| `POST` | `/api/v1/auth/revoke` | Bearer JWT | Revokes active token `jti` into SQLite `revoked_tokens` |
| `GET` | `/api/v1/telecom/cdrs` | Bearer JWT | Lists recent CDRs + RBAC-masked subscribers |
| `POST` | `/api/v1/telecom/cdrs/ingest` | Bearer JWT | Zod-validated CDR ingestion + 32-partition consistent hashing |
| `GET` | `/api/v1/insurance/claims` | Bearer JWT | Lists claims with RBAC field-level masking |
| `POST` | `/api/v1/insurance/claims/adjudicate` | Bearer JWT | Fraud scoring + Temporal saga step evaluation + SQLite persist |
| `POST` | `/api/v1/grpc/invoke` | Bearer JWT | Invokes `TelecomGatewayService` / `InsuranceClaimsService` methods |
| `POST` | `/graphql` | Bearer JWT | GraphQL execution with depth <= 5, complexity <= 100, SQL `IN` batching, RBAC redaction |
| `POST` | `/api/v1/ai/rag-agent` | Bearer JWT | Gemini `gemini-embedding-2` RAG + `gemini-4-hydrogen` tool-calling agent |
| `POST` | `/api/v1/kafka/hash-preview` | Bearer JWT | Computes Kafka partition + PostgreSQL shard for a routing key |
| `GET` | `/metrics` | Public | Prometheus OpenMetrics counters & latency histogram |
| `GET` | `/api/v1/telemetry/stream` | Public | Server-Sent Events (SSE) live distributed trace stream |
| `GET` | `/api/v1/blueprint/files` | Public | Returns downloadable `backend-suite/` files for ZIP export |
