-- PostgreSQL 16 Production Schema: Partitioned CDRs, pgvector HNSW RAG, Transactional Outbox
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

CREATE TABLE IF NOT EXISTS telecom_subscribers (
    subscriber_id       VARCHAR(64) PRIMARY KEY,
    imsi_hash           VARCHAR(128) NOT NULL UNIQUE,
    msisdn_masked       VARCHAR(32) NOT NULL,
    plan_tier           VARCHAR(48) NOT NULL,
    home_region         VARCHAR(24) NOT NULL,
    roaming_enabled     BOOLEAN NOT NULL DEFAULT TRUE,
    monthly_quota_gb    INTEGER NOT NULL DEFAULT 100,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_sub_region_tier ON telecom_subscribers (home_region, plan_tier);

CREATE TABLE IF NOT EXISTS telecom_cell_towers (
    tower_id            VARCHAR(32) PRIMARY KEY,
    region_code         VARCHAR(24) NOT NULL,
    slice_capabilities  JSONB NOT NULL DEFAULT '[]'::jsonb,
    max_capacity_gbps   NUMERIC(8,2) NOT NULL,
    status              VARCHAR(24) NOT NULL DEFAULT 'NOMINAL'
);

CREATE INDEX IF NOT EXISTS idx_tower_slices_gin ON telecom_cell_towers USING GIN (slice_capabilities);

-- Range-partitioned high-volume CDR table (supports millions of rows/hour with zero vacuum stalls)
CREATE TABLE IF NOT EXISTS telecom_cdr_events (
    event_id            VARCHAR(64) NOT NULL,
    subscriber_id       VARCHAR(64) NOT NULL REFERENCES telecom_subscribers(subscriber_id),
    tower_id            VARCHAR(32) NOT NULL REFERENCES telecom_cell_towers(tower_id),
    slice_type          VARCHAR(16) NOT NULL,
    duration_ms         BIGINT NOT NULL CHECK (duration_ms > 0),
    bytes_transferred   BIGINT NOT NULL CHECK (bytes_transferred >= 0),
    is_roaming          BOOLEAN NOT NULL DEFAULT FALSE,
    anomaly_flag        BOOLEAN NOT NULL DEFAULT FALSE,
    recorded_at         TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (event_id, recorded_at)
) PARTITION BY RANGE (recorded_at);

CREATE TABLE IF NOT EXISTS telecom_cdr_events_2026_11
    PARTITION OF telecom_cdr_events
    FOR VALUES FROM ('2026-11-01 00:00:00Z') TO ('2026-12-01 00:00:00Z');

CREATE TABLE IF NOT EXISTS telecom_cdr_events_2026_12
    PARTITION OF telecom_cdr_events
    FOR VALUES FROM ('2026-12-01 00:00:00Z') TO ('2027-01-01 00:00:00Z');

CREATE INDEX IF NOT EXISTS idx_cdr_recorded_brin ON telecom_cdr_events USING BRIN (recorded_at);
CREATE INDEX IF NOT EXISTS idx_cdr_anomaly_partial
    ON telecom_cdr_events (subscriber_id, recorded_at DESC)
    WHERE anomaly_flag = TRUE;

-- Insurance Core
CREATE TABLE IF NOT EXISTS insurance_policies (
    policy_id           VARCHAR(32) PRIMARY KEY,
    subscriber_id       VARCHAR(64) NOT NULL REFERENCES telecom_subscribers(subscriber_id),
    product_line        VARCHAR(32) NOT NULL,
    coverage_limit_usd  NUMERIC(12,2) NOT NULL,
    deductible_usd      NUMERIC(10,2) NOT NULL,
    active              BOOLEAN NOT NULL DEFAULT TRUE,
    effective_from      DATE NOT NULL,
    effective_until     DATE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_policy_line_active ON insurance_policies (product_line, active);

CREATE TABLE IF NOT EXISTS insurance_claims (
    claim_id                 VARCHAR(32) PRIMARY KEY,
    policy_id                VARCHAR(32) NOT NULL REFERENCES insurance_policies(policy_id),
    claim_type               VARCHAR(32) NOT NULL,
    claimed_amount_usd       NUMERIC(12,2) NOT NULL,
    internal_reserve_usd     NUMERIC(12,2) NOT NULL DEFAULT 0,
    fraud_risk_score         DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    status                   VARCHAR(24) NOT NULL,
    mongo_evidence_bundle_id VARCHAR(64) NOT NULL DEFAULT '',
    temporal_workflow_id     VARCHAR(96) NOT NULL DEFAULT '',
    incident_summary         TEXT NOT NULL,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_claim_status_created ON insurance_claims (status, created_at DESC);

-- RAG Vector Store (768-dim Gemini / OpenAI embeddings + HNSW cosine index + FTS)
CREATE TABLE IF NOT EXISTS rag_knowledge_chunks (
    chunk_id    VARCHAR(64) PRIMARY KEY,
    domain      VARCHAR(24) NOT NULL,
    title       VARCHAR(255) NOT NULL,
    content     TEXT NOT NULL,
    source_uri  VARCHAR(255) NOT NULL,
    embedding   vector(768) NOT NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rag_embedding_hnsw
    ON rag_knowledge_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_rag_content_fts
    ON rag_knowledge_chunks USING GIN (to_tsvector('english', content));

-- Transactional Outbox for guaranteed Kafka event publishing
CREATE TABLE IF NOT EXISTS event_outbox (
    outbox_id       UUID PRIMARY KEY,
    aggregate_type  VARCHAR(64) NOT NULL,
    aggregate_id    VARCHAR(64) NOT NULL,
    topic           VARCHAR(128) NOT NULL,
    payload         JSONB NOT NULL,
    published_at    TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_outbox_unpublished
    ON event_outbox (outbox_id)
    WHERE published_at IS NULL;
