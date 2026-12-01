# TelcoSure Distributed Backend Platform

Production-grade polyglot backend engineered for **1,000,000+ requests/hour** (~278 req/s sustained, 1,500+ req/s burst) across **Telecommunication** (5G network slicing, CDR ingestion, roaming anomaly control) and **Insurance** (underwriting, AI fraud triage, durable claim adjudication).

## Architecture Overview

1. **Edge & Auth**: AWS ALB + Lambda Edge OIDC Authorizer + Envoy HTTP/2 Proxy (`infra/envoy-grpc-proxy.yaml`)
2. **High-Throughput Ingress**: Async FastAPI + `grpc.aio` (`services/fastapi_gateway`) with Redis Lua sliding-window rate limiting and OpenTelemetry OTLP spans
3. **Federated GraphQL BFF**: Apollo Server 4 + Prisma + DataLoader N+1 batching + `graphql-depth-limit` + complexity budget + `@hasRole` field masking (`services/graphql_bff`)
4. **Domain Core**: Django 5 + DRF + Celery (`services/django_core`) with PgBouncer transaction pooling, PostgreSQL read-replica routing, and Aurora MySQL double-entry ledger routing
5. **Streaming & Durable Sagas**: Apache Kafka (`ConsistentHashRing` across 32 partitions + DLQ), Apache Druid minute-rollup OLAP, PySpark hourly ETL, and Temporal.io saga compensation workflows (`services/streaming_workflows`)
6. **AI RAG & Tool-Calling Agents**: Multi-LLM router (`gemini-4-hydrogen`, OpenAI `gpt-4o`, Anthropic `claude-3-7-sonnet`) + `gemini-embedding-2` hybrid `pgvector` HNSW + BM25 RRF retrieval (`services/ai_rag_orchestrator`)

## Quick Start (Docker Compose)

```bash
cp .env.example .env
make proto
make up
make migrate
make test
```

## Load Testing (1M Requests/Hour Target)

```bash
locust -f tests/locustfile_1m_rph.py --headless -u 450 -r 30 -t 10m --host http://localhost:8080
```
