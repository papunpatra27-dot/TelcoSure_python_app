"""
Temporal.io Durable Workflow Orchestration with Real Postgres/MySQL/AI Integration & Saga Compensation.
Coordinates Insurance Claim Adjudication (`ClaimAdjudicationWorkflow`) and Telecom SLA Remediation (`NetworkSLARemediationWorkflow`).
"""  # WHY: Replaces stubbed workflow helpers with real asyncpg, aiomysql, and HTTPX AI RAG activity integrations plus deterministic Saga rollback! | DOES: Implements `ClaimAdjudicationWorkflow`, `NetworkSLARemediationWorkflow`, and real external activities. | HOW: Uses Temporal SDK + async Postgres/MySQL/HTTP drivers cleanly isolated in testable functions. | NEXT: Enable postponed annotations and import dataclass, timedelta, os, uuid, typing, and temporalio SDK.
from __future__ import annotations  # WHY: Keeps type annotations lazy inside Temporal workflows (required for deterministic sandbox replay!). | DOES: Defers annotation parsing. | HOW: PEP 563 compiler directive; must come first. | NEXT: Import stdlib modules before Temporal imports.

import json  # WHY: Encodes `event_outbox` JSONB payloads cleanly for PostgreSQL audit inserts. | DOES: Imports stdlib `json`. | HOW: Used by `json.dumps`. | NEXT: Import `os`, `uuid`, `dataclass`, `timedelta`, and `Any`.
import os  # WHY: Activities read DSNs and service URLs (`POSTGRES_DSN`, `MYSQL_HOST`, `AI_RAG_URL`) from environment variables. | DOES: Imports stdlib `os`. | HOW: Exposes `os.getenv`. | NEXT: Import `uuid` for `event_outbox` UUID PKs.
import uuid  # WHY: Generates UUIDv4 primary keys for transactional `event_outbox` rows. | DOES: Imports stdlib `uuid`. | HOW: Calls `str(uuid.uuid4())`. | NEXT: Import `dataclass`, `timedelta`, and `Any`.
from dataclasses import dataclass  # WHY: Temporal serializes `@dataclass` inputs/outputs deterministically across worker restarts. | DOES: Imports `dataclass`. | HOW: Standard library dataclasses. | NEXT: Import `timedelta` for explicit retry & execution timeouts.
from datetime import timedelta  # WHY: Distributed workflows must bound every activity timeout explicitly. | DOES: Imports `timedelta`. | HOW: Used in `RetryPolicy` and `start_to_close_timeout`. | NEXT: Import `Any` for flexible dict return typing.
from typing import Any  # WHY: Annotates dictionary return payloads cleanly. | DOES: Imports `Any`. | HOW: Type hint helper. | NEXT: Import Temporal `activity`, `workflow`, and `RetryPolicy`.

from temporalio import activity, workflow  # WHY: Separates deterministic orchestration (`@workflow`) from side-effectful I/O (`@activity`). | DOES: Imports `activity` and `workflow` modules. | HOW: Temporal Python SDK. | NEXT: Import `RetryPolicy`.
from temporalio.common import RetryPolicy  # WHY: Declarative exponential backoff retries survive transient DB/HTTP blips cleanly. | DOES: Imports `RetryPolicy`. | HOW: Passed into `workflow.execute_activity(...)`. | NEXT: Define pure domain helper functions (`compute_net_reserve`, `evaluate_risk_signals`) usable by both activities and unit tests!


def compute_net_reserve(claimed_amount_usd: float, coverage_limit_usd: float, deductible_usd: float, policy_active: bool) -> float:  # WHY: Pure math helper makes underwriting reserve cap calculations 100% unit-testable without a Postgres socket! | DOES: Computes net claim reserve clamped by active policy ceiling minus deductible. | HOW: Returns `0.0` if inactive or claimed <= deductible, else `min(claimed - deductible, coverage_limit)`. | NEXT: Guard inactive policies first.
    if not policy_active:  # WHY: Inactive or lapsed policies cannot hold payout reserves. | DOES: Returns `0.0` for inactive policies. | HOW: Boolean check. | NEXT: Subtract deductible and clamp to coverage limit.
        return 0.0  # WHY: Zero reserve blocks payout downstream. | DOES: Early return `0.0`. | HOW: Float literal. | NEXT: Compute net payout above deductible capped by `coverage_limit_usd`.
    net_above_deductible = max(0.0, claimed_amount_usd - deductible_usd)  # WHY: Policyholder absorbs the deductible before insurer liability begins. | DOES: Subtracts deductible without going negative. | HOW: `max(0.0, ...)`. | NEXT: Cap against `coverage_limit_usd` and round to cents.
    return round(min(net_above_deductible, coverage_limit_usd), 2)  # WHY: Insurer never reserves more than the contractual `coverage_limit_usd`. | DOES: Returns 2-decimal rounded USD reserve amount. | HOW: `min(...)` + `round(..., 2)`. | NEXT: Implement deterministic `evaluate_risk_signals` helper used alongside AI RAG triage.


def evaluate_risk_signals(claimed_amount_usd: float, incident_summary: str) -> dict[str, Any]:  # WHY: Combines deterministic rule scoring with LLM reasoning so AI outages never bypass fraud rules! | DOES: Scores claim fraud risk `[0.14..0.99]` and lists triggered rule tags. | HOW: Applies exact `$75k` high-value and suspicious-keyword rules matching `grpc_server.py`. | NEXT: Initialize baseline score `0.14` and empty `triggered` list.
    score = 0.14  # WHY: Baseline prior matches gRPC risk engine. | DOES: Sets starting fraud score `0.14`. | HOW: Float assignment. | NEXT: Initialize rule list.
    triggered: list[str] = []  # WHY: Records deterministic rules for SIU/adjuster explainability. | DOES: Allocates empty list of rule tags. | HOW: Typed list. | NEXT: Check high-value `$75,000` cutoff.
    if claimed_amount_usd > 75_000:  # WHY: High-severity claims warrant mandatory review/scrutiny. | DOES: Checks `claimed_amount_usd > 75_000`. | HOW: Numeric comparison. | NEXT: Add `0.42` risk weight and record rule code.
        score += 0.42  # WHY: Pushes score to `0.56` (`>= 0.35` adjuster review). | DOES: Increments `score`. | HOW: `+= 0.42`. | NEXT: Append rule code.
        triggered.append("HIGH_VALUE_THRESHOLD_75K")  # WHY: Explains high-value rule trigger. | DOES: Appends rule tag. | HOW: `.append()`. | NEXT: Scan normalized summary text for loss keywords.
    lower = incident_summary.lower()  # WHY: Case-insensitive keyword scan. | DOES: Lowercases `incident_summary` once. | HOW: `.lower()`. | NEXT: Check `"stolen"`, `"unattended"`, or `"tampered"`.
    if "stolen" in lower or "unattended" in lower or "tampered" in lower:  # WHY: Detects common fraud/SIU incident indicators. | DOES: Checks suspicious keyword substrings. | HOW: Compound `or` test. | NEXT: Add `0.25` risk weight and record rule code.
        score += 0.25  # WHY: Combined with `> $75k` pushes score to `0.81` (`>= 0.70` SIU escalation!). | DOES: Increments `score`. | HOW: `+= 0.25`. | NEXT: Append keyword rule code.
        triggered.append("KEYWORD_LOSS_PATTERN")  # WHY: Explains textual loss pattern hit. | DOES: Appends rule tag. | HOW: `.append()`. | NEXT: Return capped score and triggered rules.
    return {"fraud_risk_score": round(min(score, 0.99), 3), "triggered_rules": triggered}  # WHY: Caps score cleanly below `1.0`. | DOES: Returns normalized risk dictionary. | HOW: Dict literal. | NEXT: Define workflow input `@dataclass` contracts.


@dataclass  # WHY: Bundles claim workflow parameters into one Temporal-serializable input payload. | DOES: Defines `ClaimAdjudicationInput`. | HOW: Dataclass decorator. | NEXT: Declare `claim_id`, `policy_id`, `claimed_amount_usd`, and optional `incident_summary`.
class ClaimAdjudicationInput:  # WHY: Passed to `client.start_workflow(ClaimAdjudicationWorkflow.run, ...)` by Kafka/FastAPI. | DOES: Models claim adjudication workflow input. | HOW: Dataclass class. | NEXT: Declare fields with safe optional default for `incident_summary`.
    claim_id: str  # WHY: Claim PK (`CLM-...`). | DOES: Stores claim identifier. | HOW: String field. | NEXT: Declare `policy_id`.
    policy_id: str  # WHY: Policy PK (`POL-...`). | DOES: Stores policy identifier. | HOW: String field. | NEXT: Declare `claimed_amount_usd`.
    claimed_amount_usd: float  # WHY: Claimed payout amount in USD. | DOES: Stores claimed USD float. | HOW: Float field. | NEXT: Declare `incident_summary` defaulting to `""`.
    incident_summary: str = ""  # WHY: Default `""` preserves backwards compatibility with callers omitting summary. | DOES: Carries incident description for AI/rule triage. | HOW: String field with default. | NEXT: Define `NetworkSLARemediationInput` for the 5G cell-tower workflow.


@dataclass  # WHY: Models input for automated 5G SLA breach remediation workflows triggered by gRPC `StreamTelemetry`. | DOES: Defines `NetworkSLARemediationInput`. | HOW: Dataclass decorator. | NEXT: Declare `tower_id`, `severity`, `p99_latency_ms`, `packet_loss_pct`.
class NetworkSLARemediationInput:  # WHY: Carries tower telemetry breach snapshot into Temporal durability. | DOES: Models SLA workflow input. | HOW: Dataclass class. | NEXT: Declare tower and KPI fields.
    tower_id: str  # WHY: Target degraded tower (`TWR-...`). | DOES: Stores tower identifier. | HOW: String field. | NEXT: Store alert severity.
    severity: str  # WHY: `"WARNING"` or `"CRITICAL"`. | DOES: Stores severity tag. | HOW: String field. | NEXT: Store measured p99 latency & packet loss.
    p99_latency_ms: float  # WHY: Measured 99th-percentile latency triggering breach. | DOES: Stores latency ms. | HOW: Float field. | NEXT: Store packet loss %.
    packet_loss_pct: float  # WHY: Measured packet drop rate triggering breach. | DOES: Stores packet loss percentage. | HOW: Float field. | NEXT: Implement real Postgres/MySQL/AI activities inside `ClaimActivities` + `@activity.defn` wrappers!


class _DependencyLoader:  # WHY: Lazy-imports `asyncpg`, `aiomysql`, and `httpx` inside activities so Temporal's deterministic workflow sandbox doesn't inspect heavy I/O modules during workflow replay! | DOES: Provides clean async helpers connecting to Postgres, MySQL, and AI RAG Orchestrator. | HOW: Reads `POSTGRES_DSN`, `MYSQL_*`, and `AI_RAG_URL` dynamically from env. | NEXT: Write `reserve_claim_funds`, `release_claim_reserve`, `run_ai_fraud_triage`, `settle_mysql_ledger`, and SLA tower activities.

    @staticmethod  # WHY: Stateless helper usable from any activity coroutine. | DOES: Opens a short-lived `asyncpg` connection using `POSTGRES_DSN`. | HOW: Lazy-imports `asyncpg` inside activity worker process. | NEXT: Connect to `POSTGRES_DSN`.
    async def pg_connect():  # WHY: Activities run outside the deterministic sandbox and safely perform real DB I/O. | DOES: Returns live `asyncpg.Connection`. | HOW: Reads `POSTGRES_DSN` from env. | NEXT: Import `asyncpg` and connect.
        import asyncpg  # WHY: Deferred import keeps workflow sandbox import-clean! | DOES: Imports `asyncpg`. | HOW: Local import. | NEXT: Connect using `POSTGRES_DSN`.
        return await asyncpg.connect(os.getenv("POSTGRES_DSN", "postgresql://telcosure_app:dev_pg_pass@pgbouncer:6432/telcosure"))  # WHY: Targets PgBouncer/Postgres from container env. | DOES: Opens Postgres connection. | HOW: Awaits `asyncpg.connect`. | NEXT: Define `mysql_connect` helper for Aurora MySQL ledger settlement.

    @staticmethod  # WHY: Keeps MySQL driver import isolated to activity runtime. | DOES: Opens async `aiomysql` connection to `billing_ledger`. | HOW: Reads `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`. | NEXT: Import `aiomysql` and connect.
    async def mysql_connect():  # WHY: Connects directly to Aurora MySQL financial ledger (`billing_mysql`). | DOES: Returns live `aiomysql.Connection`. | HOW: Uses environment credentials with autocommit off for transactional safety. | NEXT: Import `aiomysql` and return connection.
        import aiomysql  # WHY: Deferred import keeps workflow validation fast & clean. | DOES: Imports `aiomysql`. | HOW: Local import. | NEXT: Awaits `aiomysql.connect(...)`.
        return await aiomysql.connect(  # WHY: Opens TCP connection to MySQL financial DB. | DOES: Connects to MySQL ledger. | HOW: Awaits `aiomysql.connect`. | NEXT: Pass host, port, user, password, db, and `autocommit=False`.
            host=os.getenv("MYSQL_HOST", "mysql"),  # WHY: Matches Docker Compose `"mysql"` / EKS Aurora MySQL host. | DOES: Sets MySQL host. | HOW: `os.getenv`. | NEXT: Pass port `3306`.
            port=int(os.getenv("MYSQL_PORT", "3306")),  # WHY: Standard MySQL port. | DOES: Sets integer port. | HOW: `int(os.getenv(...))`. | NEXT: Pass `user`, `password`, and `db`.
            user=os.getenv("MYSQL_USER", "ledger_svc"),  # WHY: Least-privilege financial ledger account. | DOES: Sets MySQL user. | HOW: `os.getenv`. | NEXT: Pass password.
            password=os.getenv("MYSQL_PASSWORD", "dev_mysql_pass"),  # WHY: Reads MySQL secret from env. | DOES: Sets password. | HOW: `os.getenv`. | NEXT: Pass database name.
            db=os.getenv("MYSQL_DATABASE", "billing_ledger"),  # WHY: Targets `billing_ledger` schema. | DOES: Sets database name. | HOW: `os.getenv`. | NEXT: Disable autocommit so commit is explicit.
            autocommit=False,  # WHY: Financial inserts require explicit `await conn.commit()`. | DOES: Enables transaction control. | HOW: Boolean kwarg. | NEXT: Define real `@activity.defn` functions below.
        )  # WHY: Closes `aiomysql.connect(...)`. | DOES: Returns connection handle. | HOW: Awaits connection. | NEXT: Implement `reserve_claim_funds` activity.


@activity.defn  # WHY: Step 1 of Claim Saga validates policy coverage in Postgres, locks reserve amount, transitions claim to `AI_TRIAGE`, and writes transactional outbox! | DOES: Registers `reserve_claim_funds` Temporal activity. | HOW: Executes atomic Postgres transaction via `asyncpg`. | NEXT: Define async `reserve_claim_funds`.
async def reserve_claim_funds(claim_id: str, policy_id: str, amount: float) -> str:  # WHY: Real database-backed reservation ensures claims on inactive policies never reserve funds! | DOES: Verifies active policy, updates `insurance_claims`, records `event_outbox`, and returns reservation token. | HOW: Atomic `asyncpg` transaction (`async with conn.transaction():`). | NEXT: Open Postgres connection and ensure clean close in `finally:`.
    conn = await _DependencyLoader.pg_connect()  # WHY: Connects to PostgreSQL primary via PgBouncer. | DOES: Opens `asyncpg` connection. | HOW: Calls `_DependencyLoader.pg_connect()`. | NEXT: Wrap queries in `try ... finally` so connection always closes.
    try:  # WHY: Prevents leaking Postgres sockets on SQL/constraint errors. | DOES: Starts socket-safe transaction block. | HOW: Paired with `finally: await conn.close()`. | NEXT: Run lookup + update + outbox inside `async with conn.transaction():`.
        async with conn.transaction():  # WHY: Ensures `insurance_claims` update and `event_outbox` insert commit or roll back atomically together! | DOES: Opens PostgreSQL `BEGIN ... COMMIT` block. | HOW: `asyncpg` transaction manager. | NEXT: Fetch policy limits (`coverage_limit_usd`, `deductible_usd`, `active`).
            pol = await conn.fetchrow(  # WHY: Checks underwriting limits directly from authoritative Postgres state. | DOES: Fetches active flag, limit, and deductible for `policy_id`. | HOW: Parameterized `$1` query. | NEXT: Pass SQL query and `policy_id`.
                "SELECT coverage_limit_usd, deductible_usd, active FROM insurance_policies WHERE policy_id = $1",  # WHY: Never trust client-supplied limits—always read from DB! | DOES: Queries `insurance_policies`. | HOW: Parameterized `SELECT`. | NEXT: Bind `$1 = policy_id`.
                policy_id,  # WHY: Safe `$1` bind parameter prevents SQL injection. | DOES: Supplies `policy_id`. | HOW: Positional arg. | NEXT: Compute net reserve using `compute_net_reserve`.
            )  # WHY: Closes `conn.fetchrow(...)`. | DOES: Stores policy row or `None`. | HOW: Awaited query. | NEXT: Compute capped reserve (raise non-retryable/clear error if policy inactive/missing).
            if not pol or not pol["active"]:  # WHY: Missing or lapsed policies must fail reserve placement immediately! | DOES: Rejects claims against missing or inactive policies. | HOW: Null + boolean check. | NEXT: Raise `ValueError` so Saga halts cleanly.
                raise ValueError(f"Policy {policy_id} is missing or inactive")  # WHY: Surfaces explicit underwriting failure in Temporal history. | DOES: Aborts reservation. | HOW: Raises `ValueError`. | NEXT: Compute net reserve capped by policy limit minus deductible.
            reserve_usd = compute_net_reserve(amount, float(pol["coverage_limit_usd"]), float(pol["deductible_usd"]), True)  # WHY: Caps reserved funds strictly inside contract coverage limits. | DOES: Computes net reserve USD. | HOW: Calls `compute_net_reserve`. | NEXT: Construct deterministic reservation ID and update `insurance_claims`.
            res_id = f"RES-{claim_id}-{int(round(reserve_usd))}"  # WHY: Deterministic reservation ID correlates Saga compensation logs & outbox events. | DOES: Formats `RES-<claim_id>-<usd>` token. | HOW: f-string interpolation. | NEXT: Atomically update claim status to `AI_TRIAGE` and store reserve + Temporal workflow ID.
            await conn.execute(  # WHY: Advances claim state machine and locks reserve atomically in Postgres. | DOES: Sets `status='AI_TRIAGE'`, `internal_reserve_usd=$2`, `temporal_workflow_id=$3`. | HOW: Parameterized `$1..$3` SQL `UPDATE`. | NEXT: Supply `UPDATE` SQL and bind arguments.
                """
                UPDATE insurance_claims
                SET status = 'AI_TRIAGE',
                    internal_reserve_usd = $2,
                    temporal_workflow_id = $3
                WHERE claim_id = $1
                """,  # WHY: Single atomic update keeps status, reserve, and workflow ID consistent. | DOES: Updates `insurance_claims`. | HOW: Parameterized SQL. | NEXT: Pass `claim_id`, `reserve_usd`, and `wf-claim-{claim_id}`.
                claim_id,  # WHY: Binds `$1`. | DOES: Matches claim row. | HOW: Positional arg 1. | NEXT: Bind `$2`.
                reserve_usd,  # WHY: Binds `$2`. | DOES: Stores computed reserve USD. | HOW: Positional arg 2. | NEXT: Bind `$3`.
                f"wf-claim-{claim_id}",  # WHY: Binds `$3`. | DOES: Records Temporal correlation ID. | HOW: Positional arg 3. | NEXT: Insert `RESERVE_PLACED` transactional outbox event.
            )  # WHY: Closes `conn.execute(...)`. | DOES: Updates claim row. | HOW: Awaited query. | NEXT: Record outbox row for downstream Kafka audit consumers.
            await conn.execute(  # WHY: Transactional outbox guarantees audit event survives even if Kafka is briefly down! | DOES: Inserts `RESERVE_PLACED` row into `event_outbox`. | HOW: Parameterized SQL `INSERT`. | NEXT: Pass `INSERT` SQL and bound values.
                """
                INSERT INTO event_outbox (outbox_id, aggregate_type, aggregate_id, topic, payload)
                VALUES ($1, 'InsuranceClaim', $2, 'insurance.claims.lifecycle.v1', $3::jsonb)
                """,  # WHY: Polled by `relay_transactional_outbox` in `kafka_pipeline.py`. | DOES: Persists unpublished lifecycle event. | HOW: Parameterized `$1..$3` SQL. | NEXT: Pass UUID, `claim_id`, and JSON payload.
                str(uuid.uuid4()),  # WHY: Unique UUID primary key for `event_outbox`. | DOES: Generates outbox UUID string. | HOW: `str(uuid.uuid4())`. | NEXT: Pass `claim_id`.
                claim_id,  # WHY: Aggregate correlation key. | DOES: Sets `aggregate_id`. | HOW: String arg. | NEXT: Serialize JSON payload string.
                json.dumps({"event": "RESERVE_PLACED", "claim_id": claim_id, "reservation_id": res_id, "reserve_usd": reserve_usd}),  # WHY: JSON-encoded payload cast to `jsonb`. | DOES: Serializes event payload. | HOW: `json.dumps`. | NEXT: Close `conn.execute(...)`.
            )  # WHY: Closes outbox `INSERT`. | DOES: Stages outbox record inside same Postgres transaction. | HOW: Awaited query. | NEXT: Return `res_id`.
        return res_id  # WHY: Returns reservation ID so Temporal can pass it to `release_claim_reserve` on rollback! | DOES: Returns `res_id` string. | HOW: Return statement. | NEXT: Close DB socket cleanly in `finally:`.
    finally:  # WHY: Runs regardless of exceptions. | DOES: Releases Postgres socket cleanly. | HOW: `finally` block. | NEXT: Close connection.
        await conn.close()  # WHY: Avoids dangling TCP connections on worker pod. | DOES: Closes `asyncpg` connection. | HOW: Awaits `.close()`. | NEXT: Implement Saga compensating activity `release_claim_reserve`.


@activity.defn  # WHY: Compensating undo activity releases locked claim reserves in Postgres whenever SIU escalation or payout failure occurs! | DOES: Registers `release_claim_reserve` Temporal activity. | HOW: Updates Postgres `insurance_claims` (`internal_reserve_usd = 0`, `status = next_status`) + writes outbox audit. | NEXT: Define async `release_claim_reserve`.
async def release_claim_reserve(claim_id: str, reservation_id: str, next_status: str = "SIU_ESCALATION") -> None:  # WHY: Prevents stranded payout reserves on workflow failure or fraud hold! | DOES: Zeroes claim reserve and transitions status cleanly in Postgres. | HOW: Atomic `asyncpg` transaction. | NEXT: Log compensation and open Postgres connection.
    activity.logger.info("Compensating reservation %s for claim=%s -> %s", reservation_id, claim_id, next_status)  # WHY: Temporal logs carry exact `WorkflowId` and `RunId` for financial audits. | DOES: Logs Saga rollback action. | HOW: `activity.logger.info`. | NEXT: Open `asyncpg` connection and release reserve atomically.
    conn = await _DependencyLoader.pg_connect()  # WHY: Connects to PostgreSQL primary to clear reserved funds. | DOES: Opens `asyncpg` connection. | HOW: Calls `_DependencyLoader.pg_connect()`. | NEXT: Wrap update + outbox insert in `try ... finally`.
    try:  # WHY: Guarantees socket cleanup even on transient DB errors. | DOES: Starts protected block. | HOW: Paired with `finally:`. | NEXT: Start Postgres transaction.
        async with conn.transaction():  # WHY: Updates claim & emits rollback audit atomically. | DOES: Opens Postgres transaction. | HOW: `conn.transaction()`. | NEXT: Zero `internal_reserve_usd` and set `next_status`.
            await conn.execute(  # WHY: Frees funds locked by `reserve_claim_funds` cleanly. | DOES: Sets `internal_reserve_usd = 0` and updates `status`. | HOW: Parameterized `$1..$2` SQL `UPDATE`. | NEXT: Pass SQL and bind args.
                "UPDATE insurance_claims SET internal_reserve_usd = 0, status = $2 WHERE claim_id = $1",  # WHY: Idempotent rollback works identically if Temporal retries this compensation! | DOES: Releases reserve on `claim_id`. | HOW: SQL `UPDATE`. | NEXT: Bind `claim_id` and `next_status`.
                claim_id,  # WHY: Binds `$1`. | DOES: Targets exact claim row. | HOW: Positional arg 1. | NEXT: Bind `$2`.
                next_status,  # WHY: Binds `$2` (`SIU_ESCALATION` or `INTAKE_QUEUED`). | DOES: Sets compensated status. | HOW: Positional arg 2. | NEXT: Record `RESERVE_RELEASED` outbox audit event.
            )  # WHY: Closes `UPDATE`. | DOES: Completes reserve release. | HOW: Awaited query. | NEXT: Insert outbox event.
            await conn.execute(  # WHY: Emits auditable compensation event into `event_outbox`. | DOES: Inserts `RESERVE_RELEASED` outbox row. | HOW: Parameterized `INSERT`. | NEXT: Pass SQL and bind args.
                """
                INSERT INTO event_outbox (outbox_id, aggregate_type, aggregate_id, topic, payload)
                VALUES ($1, 'InsuranceClaim', $2, 'insurance.claims.lifecycle.v1', $3::jsonb)
                """,  # WHY: Allows Kafka consumers/audit logs to trace every Saga rollback. | DOES: Inserts audit event. | HOW: Parameterized SQL. | NEXT: Pass UUID, `claim_id`, and JSON payload.
                str(uuid.uuid4()),  # WHY: Unique outbox UUID. | DOES: Generates PK. | HOW: `uuid4`. | NEXT: Pass `claim_id`.
                claim_id,  # WHY: Aggregate ID. | DOES: Sets `aggregate_id`. | HOW: String arg. | NEXT: Serialize JSON payload.
                json.dumps({"event": "RESERVE_RELEASED", "claim_id": claim_id, "reservation_id": reservation_id, "status": next_status}),  # WHY: Records full Saga context. | DOES: JSON string payload. | HOW: `json.dumps`. | NEXT: Close outbox `INSERT`.
            )  # WHY: Closes outbox `INSERT`. | DOES: Commits rollback audit. | HOW: Awaited query. | NEXT: Close connection in `finally:`.
    finally:  # WHY: Releases Postgres connection back cleanly. | DOES: Closes `conn`. | HOW: `finally` block. | NEXT: Await close.
        await conn.close()  # WHY: Prevents socket leaks across worker retries. | DOES: Closes `asyncpg` socket. | HOW: Awaits `.close()`. | NEXT: Implement `run_ai_fraud_triage` activity calling AI RAG Orchestrator + deterministic rules.


@activity.defn  # WHY: Step 2 calls AI RAG Orchestrator (`POST /agent/adjudicate`) + deterministic rules (`evaluate_risk_signals`) and updates `insurance_claims.fraud_risk_score`! | DOES: Registers `run_ai_fraud_triage` Temporal activity. | HOW: Uses `httpx.AsyncClient` against `AI_RAG_URL`, merges rule floor with AI signals, and persists score in Postgres. | NEXT: Define async `run_ai_fraud_triage`.
async def run_ai_fraud_triage(claim_id: str, policy_id: str, claimed_amount_usd: float, incident_summary: str) -> dict[str, Any]:  # WHY: Grounds fraud scoring in both deterministic policy rules and live Gemini/RAG tool-calling! | DOES: Evaluates risk, invokes AI orchestrator if reachable, updates Postgres, and returns score summary. | HOW: Deferred `httpx` import + Postgres update. | NEXT: Compute deterministic baseline via `evaluate_risk_signals`.
    baseline = evaluate_risk_signals(claimed_amount_usd, incident_summary)  # WHY: Deterministic rules act as a hard safety floor even if AI RAG service is degraded! | DOES: Computes deterministic `fraud_risk_score` and `triggered_rules`. | HOW: Calls `evaluate_risk_signals`. | NEXT: Query live `AI_RAG_URL/agent/adjudicate` for grounded KB + SQL tool rationale.
    score = float(baseline["fraud_risk_score"])  # WHY: Starts with deterministic baseline risk score. | DOES: Extracts numeric floor score. | HOW: `float(...)`. | NEXT: Initialize `ai_answer = ""` and invoke AI RAG orchestrator via `httpx`.
    ai_answer = ""  # WHY: Holds LLM rationale string returned by `/agent/adjudicate`. | DOES: Initializes rationale text. | HOW: Empty string default. | NEXT: Read `AI_RAG_URL` env var and call `/agent/adjudicate` safely.
    ai_rag_url = os.getenv("AI_RAG_URL", "http://ai-rag-orchestrator:8002")  # WHY: Targets containerized AI RAG service configurable by env. | DOES: Resolves AI orchestrator base URL. | HOW: `os.getenv`. | NEXT: Send async HTTP POST via `httpx.AsyncClient` with bounded timeout.
    try:  # WHY: Never let a slow/unavailable optional LLM API block deterministic underwriting rules permanently! | DOES: Attempts live AI RAG call with 12s timeout. | HOW: Catches HTTP/network errors cleanly and falls back to deterministic baseline. | NEXT: Lazy-import `httpx` and post adjudication query.
        import httpx  # WHY: Deferred import keeps workflow sandbox clean. | DOES: Imports async HTTP client. | HOW: Local import. | NEXT: Open `httpx.AsyncClient(timeout=12.0)`.
        async with httpx.AsyncClient(timeout=12.0) as client:  # WHY: Bounded 12s timeout leaves ample headroom inside Temporal's 30s activity SLA! | DOES: Opens HTTP/1.1 client pool. | HOW: Async context manager. | NEXT: POST claim context to `/agent/adjudicate`.
            resp = await client.post(  # WHY: Invokes hybrid pgvector + Gemini SQL-tool agent endpoint! | DOES: Sends adjudication prompt to AI RAG service. | HOW: Awaits `client.post`. | NEXT: Supply URL and `RagQueryRequest` JSON body.
                f"{ai_rag_url}/agent/adjudicate",  # WHY: Routes directly to tool-calling agent in `ai_rag_orchestrator/app/main.py`. | DOES: Builds endpoint URL. | HOW: f-string. | NEXT: Pass query, `"insurance"` domain, and `top_k=4`.
                json={  # WHY: Matches `RagQueryRequest` Pydantic model strictly! | DOES: Formats JSON request body. | HOW: Dict literal. | NEXT: Include `claim_id`, `policy_id`, amount, and summary in prompt.
                    "query": f"Adjudicate claim {claim_id} under policy {policy_id} for ${claimed_amount_usd:.2f}: {incident_summary}",  # WHY: Gives LLM + SQL tools exact claim & policy IDs to inspect! | DOES: Formats grounded agent prompt. | HOW: f-string. | NEXT: Scope RAG retrieval strictly to `"insurance"` domain.
                    "domain": "insurance",  # WHY: Limits vector search to underwriting & SIU rules. | DOES: Sets domain filter. | HOW: Literal string. | NEXT: Retrieve top 4 policy chunks.
                    "top_k": 4,  # WHY: Balanced context budget. | DOES: Requests 4 chunks. | HOW: Int literal. | NEXT: Close `json` and `.post(...)`.
                },  # WHY: Closes `json` dict. | DOES: Ends body. | HOW: Ends dict literal. | NEXT: Close `client.post(...)`.
            )  # WHY: Closes `await client.post(...)`. | DOES: Receives HTTP response. | HOW: Awaited call. | NEXT: Parse JSON answer on 200 OK and boost risk if AI flags high fraud indicators.
            if resp.status_code == 200:  # WHY: Only parse successful AI responses. | DOES: Checks HTTP 200 status. | HOW: Equality check. | NEXT: Extract `answer` string.
                data = resp.json()  # WHY: Decodes `{answer, tool_calls, sources}` response. | DOES: Parses response JSON. | HOW: `resp.json()`. | NEXT: Inspect answer for escalation signals.
                ai_answer = str(data.get("answer", ""))  # WHY: Captures grounded AI rationale for audit logs. | DOES: Stores answer string. | HOW: String cast. | NEXT: Raise score slightly if AI explicitly flags `SIU_ESCALATION` or `fraud`.
                if "SIU_ESCALATION" in ai_answer.upper():  # WHY: Allows AI SQL-tool findings (e.g., repeat suspicious claims) to elevate risk! | DOES: Bumps score to at least `0.78` when AI recommends SIU. | HOW: Substring check + `max()`. | NEXT: Update `score`.
                    score = max(score, 0.78)  # WHY: Ensures AI-detected fraud patterns cross the `0.70` SIU cutoff. | DOES: Raises `score` floor to `0.78`. | HOW: `max(...)`. | NEXT: Record AI flag in `triggered_rules`.
                    baseline["triggered_rules"].append("AI_AGENT_SIU_RECOMMENDATION")  # WHY: Transparently logs that AI agent recommended escalation. | DOES: Appends AI trigger tag. | HOW: List `.append()`. | NEXT: Close AI response block.
    except Exception as exc:  # WHY: Logs transient AI degradation cleanly while keeping deterministic underwriting operational! | DOES: Falls back to deterministic rules if AI service is unreachable. | HOW: Logs warning via `activity.logger`. | NEXT: Emit warning log.
        activity.logger.warning("AI RAG unavailable for claim=%s, using deterministic baseline: %s", claim_id, exc)  # WHY: Alerts SREs without failing claim adjudication. | DOES: Logs degraded-mode fallback. | HOW: `activity.logger.warning`. | NEXT: Persist evaluated `fraud_risk_score` to PostgreSQL `insurance_claims`.

    conn = await _DependencyLoader.pg_connect()  # WHY: Saves authoritative evaluated score onto Postgres claim record. | DOES: Opens Postgres connection. | HOW: Calls `_DependencyLoader.pg_connect()`. | NEXT: Run `UPDATE` safely inside `try ... finally`.
    try:  # WHY: Guarantees Postgres socket closes cleanly. | DOES: Starts protected block. | HOW: Paired with `finally:`. | NEXT: Update `fraud_risk_score` on `insurance_claims`.
        await conn.execute(  # WHY: Records evaluated score in PostgreSQL so UI/GraphQL/Django reflect latest triage score immediately. | DOES: Updates `fraud_risk_score` for `claim_id`. | HOW: Parameterized `$1..$2` `UPDATE`. | NEXT: Pass SQL and arguments.
            "UPDATE insurance_claims SET fraud_risk_score = $2 WHERE claim_id = $1",  # WHY: Atomic column update. | DOES: Updates `fraud_risk_score`. | HOW: SQL `UPDATE`. | NEXT: Bind `claim_id` and `score`.
            claim_id,  # WHY: Binds `$1`. | DOES: Selects target claim. | HOW: Positional arg 1. | NEXT: Bind `$2`.
            score,  # WHY: Binds `$2`. | DOES: Stores rounded float score. | HOW: Positional arg 2. | NEXT: Close `conn.execute(...)`.
        )  # WHY: Closes `conn.execute(...)`. | DOES: Persists score. | HOW: Awaited query. | NEXT: Close socket in `finally:`.
    finally:  # WHY: Releases Postgres connection. | DOES: Closes `conn`. | HOW: `finally` block. | NEXT: Await close.
        await conn.close()  # WHY: Clean socket teardown. | DOES: Closes `asyncpg` socket. | HOW: Awaits `.close()`. | NEXT: Return combined score, triggered rules, and AI rationale.

    return {"fraud_risk_score": score, "triggered_rules": baseline["triggered_rules"], "ai_rationale": ai_answer[:500]}  # WHY: Truncating rationale at 500 chars keeps Temporal workflow event history compact! | DOES: Returns triage summary dict. | HOW: Dict literal. | NEXT: Implement `settle_mysql_ledger` executing idempotent double-entry MySQL write + Postgres status transition.


@activity.defn  # WHY: Step 3 posts an idempotent double-entry payout into Aurora MySQL (`billing_ledger_entries`) and marks Postgres claim `SETTLED`! | DOES: Registers `settle_mysql_ledger` Temporal activity. | HOW: Uses `aiomysql` `ON DUPLICATE KEY UPDATE` + Postgres `UPDATE` + `event_outbox`. | NEXT: Define async `settle_mysql_ledger`.
async def settle_mysql_ledger(claim_id: str, amount_usd: float) -> str:  # WHY: Executes real polyglot financial settlement across MySQL ledger + Postgres claim state! | DOES: Writes `payout:{claim_id}` double-entry row in MySQL, marks Postgres `SETTLED`, and returns TX ID. | HOW: `aiomysql` transactional insert + `asyncpg` transactional update. | NEXT: Compute deterministic integer cents & idempotency key (`round()` prevents float truncation!).
    amount_cents = int(round(amount_usd * 100))  # WHY: Financial systems use exact integer cents (`round()` avoids `19.99 * 100 -> 1998` bugs!). | DOES: Converts USD dollars into integer cents. | HOW: Multiplies by 100, rounds, casts `int`. | NEXT: Format deterministic idempotency key and TX reference.
    idem_key = f"payout:{claim_id}"  # WHY: Matches `BillingLedgerEntry` unique constraint (`uq_ledger_idempotency`) in MySQL! | DOES: Builds `"payout:<claim_id>"`. | HOW: f-string. | NEXT: Open MySQL connection and insert double-entry ledger row idempotently.

    mysql_conn = await _DependencyLoader.mysql_connect()  # WHY: Writes authoritative financial accounting entry to Aurora MySQL. | DOES: Opens `aiomysql` connection. | HOW: Calls `_DependencyLoader.mysql_connect()`. | NEXT: Ensure MySQL cursor & connection close cleanly.
    try:  # WHY: Guarantees MySQL cleanup even if deadlock/constraint error occurs. | DOES: Starts MySQL transaction block. | HOW: Paired with `finally:`. | NEXT: Open `aiomysql` cursor.
        async with mysql_conn.cursor() as cur:  # WHY: Context manager closes MySQL cursor automatically. | DOES: Acquires async MySQL cursor. | HOW: `async with mysql_conn.cursor()`. | NEXT: Ensure GL accounts exist and insert idempotent `billing_ledger_entries` row!
            await cur.execute(  # WHY: MySQL `ON DUPLICATE KEY UPDATE ledger_id = ledger_id` makes Temporal retries 100% idempotent even under FK/PK checks! | DOES: Inserts double-entry row or no-ops cleanly on duplicate `idempotency_key`. | HOW: Parameterized `%s` MySQL statement. | NEXT: Pass SQL and exact 6 bind args.
                """
                INSERT INTO billing_ledger_entries
                    (idempotency_key, reference_id, debit_account, credit_account, amount_cents, currency, domain)
                VALUES (%s, %s, 'CLAIMS_RESERVE_GL', 'POLICYHOLDER_DISBURSEMENT', %s, 'USD', 'INSURANCE_PAYOUT')
                ON DUPLICATE KEY UPDATE ledger_id = ledger_id
                """,  # WHY: Prevents duplicate financial payouts if Temporal replays or retries after network drop! | DOES: Inserts or idempotently touches existing MySQL ledger entry. | HOW: Parameterized MySQL SQL (`%s` placeholders). | NEXT: Pass `idem_key`, `claim_id`, and `amount_cents`.
                (idem_key, claim_id, amount_cents),  # WHY: Positional tuple binds cleanly via MySQL DB-API. | DOES: Supplies bind parameters. | HOW: 3-tuple. | NEXT: Commit MySQL transaction.
            )  # WHY: Closes `cur.execute(...)`. | DOES: Stages MySQL ledger insert. | HOW: Awaited query. | NEXT: Commit MySQL transaction (`await mysql_conn.commit()`).
        await mysql_conn.commit()  # WHY: Persists MySQL double-entry row durably before updating Postgres status! | DOES: Commits MySQL transaction. | HOW: Awaits `.commit()`. | NEXT: Close MySQL connection in `finally:`.
    finally:  # WHY: Always frees MySQL connection. | DOES: Closes `mysql_conn`. | HOW: `finally` block. | NEXT: Call `.close()`.
        mysql_conn.close()  # WHY: `aiomysql.Connection.close()` is synchronous cleanup closing transport. | DOES: Closes MySQL socket. | HOW: `.close()`. | NEXT: Mark Postgres `insurance_claims.status = 'SETTLED'` and write `CLAIM_SETTLED` outbox event.

    pg_conn = await _DependencyLoader.pg_connect()  # WHY: Updates operational claim view in Postgres after MySQL ledger committed. | DOES: Opens Postgres connection. | HOW: Calls `_DependencyLoader.pg_connect()`. | NEXT: Run atomic Postgres update + outbox insert.
    try:  # WHY: Prevents connection leaks. | DOES: Starts Postgres block. | HOW: Paired with `finally:`. | NEXT: Open transaction.
        async with pg_conn.transaction():  # WHY: Marks claim `SETTLED` and logs outbox event together. | DOES: Opens Postgres transaction. | HOW: `pg_conn.transaction()`. | NEXT: Update `insurance_claims` status to `SETTLED`.
            await pg_conn.execute(  # WHY: Completes claim lifecycle in PostgreSQL. | DOES: Sets `status = 'SETTLED'` on `claim_id`. | HOW: Parameterized `$1` SQL `UPDATE`. | NEXT: Pass SQL and `claim_id`.
                "UPDATE insurance_claims SET status = 'SETTLED' WHERE claim_id = $1",  # WHY: Transitions claim to terminal `SETTLED` state. | DOES: Updates claim status. | HOW: SQL `UPDATE`. | NEXT: Bind `claim_id`.
                claim_id,  # WHY: Binds `$1`. | DOES: Targets exact claim. | HOW: Positional arg. | NEXT: Emit `CLAIM_SETTLED` outbox audit event.
            )  # WHY: Closes `UPDATE`. | DOES: Stages claim status update. | HOW: Awaited query. | NEXT: Insert `CLAIM_SETTLED` outbox record.
            await pg_conn.execute(  # WHY: Publishes settlement completion downstream via transactional outbox relay. | DOES: Inserts `CLAIM_SETTLED` outbox row. | HOW: Parameterized SQL `INSERT`. | NEXT: Pass SQL and bind values.
                """
                INSERT INTO event_outbox (outbox_id, aggregate_type, aggregate_id, topic, payload)
                VALUES ($1, 'InsuranceClaim', $2, 'insurance.claims.lifecycle.v1', $3::jsonb)
                """,  # WHY: Durable completion event for notifications & analytics. | DOES: Inserts outbox record. | HOW: Parameterized SQL. | NEXT: Pass UUID, `claim_id`, and JSON payload.
                str(uuid.uuid4()),  # WHY: Unique outbox UUID. | DOES: Generates PK. | HOW: `uuid4`. | NEXT: Pass `claim_id`.
                claim_id,  # WHY: Aggregate ID. | DOES: Sets `aggregate_id`. | HOW: String arg. | NEXT: Serialize JSON payload.
                json.dumps({"event": "CLAIM_SETTLED", "claim_id": claim_id, "amount_cents": amount_cents, "idempotency_key": idem_key}),  # WHY: Audit payload matching MySQL entry. | DOES: Serializes completion JSON. | HOW: `json.dumps`. | NEXT: Close outbox `INSERT`.
            )  # WHY: Closes outbox `INSERT`. | DOES: Stages outbox record. | HOW: Awaited query. | NEXT: Close Postgres connection in `finally:`.
    finally:  # WHY: Releases Postgres socket cleanly. | DOES: Closes `pg_conn`. | HOW: `finally` block. | NEXT: Await close.
        await pg_conn.close()  # WHY: Clean connection teardown. | DOES: Closes `asyncpg` socket. | HOW: Awaits `.close()`. | NEXT: Return deterministic ledger TX reference string.

    return f"LEDGER-TX-{claim_id}"  # WHY: Returns auditable settlement correlation token stored in Temporal workflow result. | DOES: Returns `"LEDGER-TX-<claim_id>"`. | HOW: f-string interpolation. | NEXT: Implement Telecom SLA remediation activities (`quarantine_degraded_tower`, `notify_noc_pager`).


@activity.defn  # WHY: Updates `telecom_cell_towers.status` in Postgres when gRPC `StreamTelemetry` detects critical SLA violations! | DOES: Marks a cell tower `"DEGRADED"` (or `"QUARANTINED"` for CRITICAL) in Postgres and emits outbox alert. | HOW: Atomic `asyncpg` transaction. | NEXT: Define async `quarantine_degraded_tower`.
async def quarantine_degraded_tower(tower_id: str, severity: str) -> str:  # WHY: Gives automated 5G SLA workflows real database remediation instead of log-only placeholders! | DOES: Updates cell tower status in PostgreSQL and records `TOWER_SLA_BREACH` outbox event. | HOW: Parameterized `asyncpg` update + outbox insert. | NEXT: Map severity to target tower status and connect to Postgres.
    new_status = "QUARANTINED" if severity == "CRITICAL" else "DEGRADED"  # WHY: Escalates critical packet loss/latency (`>50ms`) to `"QUARANTINED"` so traffic reroutes cleanly. | DOES: Picks target operational status. | HOW: Conditional expression. | NEXT: Open Postgres connection.
    conn = await _DependencyLoader.pg_connect()  # WHY: Connects to PostgreSQL primary. | DOES: Opens `asyncpg` socket. | HOW: `_DependencyLoader.pg_connect()`. | NEXT: Wrap DB update + outbox insert in `try ... finally`.
    try:  # WHY: Prevents socket leaks. | DOES: Starts protected block. | HOW: Paired with `finally:`. | NEXT: Open transaction.
        async with conn.transaction():  # WHY: Updates tower status and records outbox alert atomically. | DOES: Opens Postgres transaction. | HOW: `conn.transaction()`. | NEXT: Update `telecom_cell_towers`.
            await conn.execute(  # WHY: Marks tower status in Postgres so NOC/BFF/Django dashboards reflect live health immediately! | DOES: Updates `telecom_cell_towers.status`. | HOW: Parameterized `$1..$2` `UPDATE`. | NEXT: Pass SQL and bind args.
                "UPDATE telecom_cell_towers SET status = $2 WHERE tower_id = $1",  # WHY: Targets specific degraded tower. | DOES: Updates `status`. | HOW: SQL `UPDATE`. | NEXT: Bind `tower_id` and `new_status`.
                tower_id,  # WHY: Binds `$1`. | DOES: Matches `tower_id`. | HOW: Positional arg 1. | NEXT: Bind `$2`.
                new_status,  # WHY: Binds `$2`. | DOES: Sets `QUARANTINED` or `DEGRADED`. | HOW: Positional arg 2. | NEXT: Record SLA breach event in `event_outbox`.
            )  # WHY: Closes `UPDATE`. | DOES: Stages tower update. | HOW: Awaited query. | NEXT: Insert outbox alert.
            await conn.execute(  # WHY: Emits structured SLA alert event downstream. | DOES: Inserts `TOWER_SLA_BREACH` outbox row. | HOW: Parameterized `INSERT`. | NEXT: Pass SQL and bind values.
                """
                INSERT INTO event_outbox (outbox_id, aggregate_type, aggregate_id, topic, payload)
                VALUES ($1, 'CellTower', $2, 'telecom.sla.alerts.v1', $3::jsonb)
                """,  # WHY: Feeds downstream NOC alerting & incident tracking. | DOES: Inserts outbox record. | HOW: Parameterized SQL. | NEXT: Pass UUID, `tower_id`, and JSON payload.
                str(uuid.uuid4()),  # WHY: Unique outbox UUID. | DOES: Generates PK. | HOW: `uuid4`. | NEXT: Pass `tower_id`.
                tower_id,  # WHY: Aggregate ID. | DOES: Sets `aggregate_id`. | HOW: String arg. | NEXT: Serialize JSON payload.
                json.dumps({"event": "TOWER_SLA_BREACH", "tower_id": tower_id, "severity": severity, "new_status": new_status}),  # WHY: Preserves full alert context. | DOES: Serializes JSON. | HOW: `json.dumps`. | NEXT: Close outbox `INSERT`.
            )  # WHY: Closes outbox `INSERT`. | DOES: Stages outbox alert. | HOW: Awaited query. | NEXT: Return `new_status`.
        return new_status  # WHY: Workflow returns final tower status for auditability. | DOES: Returns `new_status`. | HOW: Return statement. | NEXT: Close socket in `finally:`.
    finally:  # WHY: Clean connection teardown. | DOES: Closes `conn`. | HOW: `finally` block. | NEXT: Await close.
        await conn.close()  # WHY: Frees socket. | DOES: Closes `asyncpg` socket. | HOW: Awaits `.close()`. | NEXT: Define `notify_noc_pager` activity.


@activity.defn  # WHY: Sends webhook/audit alert to NOC alerting channel (configurable via `NOC_PAGER_WEBHOOK_URL`). | DOES: Registers `notify_noc_pager` activity. | HOW: Posts JSON alert via `httpx` if webhook env configured, else logs structured notification. | NEXT: Define async `notify_noc_pager`.
async def notify_noc_pager(tower_id: str, severity: str, p99_latency_ms: float, packet_loss_pct: float) -> str:  # WHY: Ensures critical tower degradations page on-call NOC engineers reliably with Temporal retries! | DOES: Dispatches SLA webhook notification or logs structured alert and returns alert ID. | HOW: Reads `NOC_PAGER_WEBHOOK_URL` from env. | NEXT: Generate alert correlation ID and post webhook if configured.
    alert_ref = f"NOC-{tower_id}-{severity}"  # WHY: Deterministic reference prevents duplicate pager storms on retries. | DOES: Formats alert reference string. | HOW: f-string interpolation. | NEXT: Check optional `NOC_PAGER_WEBHOOK_URL`.
    webhook_url = os.getenv("NOC_PAGER_WEBHOOK_URL", "")  # WHY: Allows connecting PagerDuty/Slack/OpsGenie in production without changing code. | DOES: Reads `NOC_PAGER_WEBHOOK_URL`. | HOW: `os.getenv`. | NEXT: POST webhook payload when configured.
    if webhook_url:  # WHY: Skips external network call gracefully when running offline/local without a webhook configured. | DOES: Checks webhook URL presence. | HOW: Truthiness check. | NEXT: Lazy-import `httpx` and POST JSON alert.
        import httpx  # WHY: Keeps workflow sandbox clean. | DOES: Imports `httpx`. | HOW: Local import. | NEXT: Open async client and post payload.
        async with httpx.AsyncClient(timeout=5.0) as client:  # WHY: 5s timeout protects worker slots if webhook endpoint is slow. | DOES: Opens HTTP client. | HOW: Async context manager. | NEXT: Send alert JSON and raise on non-2xx so Temporal retries!
            resp = await client.post(  # WHY: Pushes SLA alert payload to external NOC webhook. | DOES: Posts alert JSON. | HOW: Awaits `client.post`. | NEXT: Supply URL and JSON payload.
                webhook_url,  # WHY: Target OpsGenie/Slack/PagerDuty webhook. | DOES: Sets destination URL. | HOW: String variable. | NEXT: Build structured incident JSON.
                json={"alert_ref": alert_ref, "tower_id": tower_id, "severity": severity, "p99_latency_ms": p99_latency_ms, "packet_loss_pct": packet_loss_pct},  # WHY: Gives responders exact KPI metrics immediately. | DOES: Serializes alert JSON. | HOW: Dict literal. | NEXT: Close `client.post(...)`.
            )  # WHY: Closes `client.post(...)`. | DOES: Receives HTTP response. | HOW: Awaited call. | NEXT: Assert 2xx status (`raise_for_status()`) so Temporal retries transient 503s!
            resp.raise_for_status()  # WHY: Triggers Temporal retry backoff if external webhook returns 5xx/429. | DOES: Raises `HTTPStatusError` on failure. | HOW: `httpx` response check. | NEXT: Log alert dispatch and return `alert_ref`.
    activity.logger.info("NOC paged alert_ref=%s latency=%.2fms loss=%.2f%%", alert_ref, p99_latency_ms, packet_loss_pct)  # WHY: Always emits structured log trail alongside optional webhook. | DOES: Logs NOC alert dispatch. | HOW: `activity.logger.info`. | NEXT: Return `alert_ref`.
    return alert_ref  # WHY: Recorded in Temporal workflow completion metadata. | DOES: Returns `alert_ref`. | HOW: Return statement. | NEXT: Implement `ClaimAdjudicationWorkflow` and `NetworkSLARemediationWorkflow` below.


@workflow.defn  # WHY: Marks class as a durable Temporal Workflow whose execution survives pod crashes & deploys! | DOES: Registers `ClaimAdjudicationWorkflow` in worker runtime. | HOW: Replayed deterministically from Temporal event history. | NEXT: Define `@workflow.run` entrypoint method.
class ClaimAdjudicationWorkflow:  # WHY: Coordinates real fund reserve -> AI + rule fraud triage -> MySQL settlement (or Saga reserve release). | DOES: Orchestrates forward activities and compensating rollbacks cleanly. | HOW: Calls `await workflow.execute_activity(...)` with explicit timeouts & `RetryPolicy`. | NEXT: Decorate `run` with `@workflow.run`.
    @workflow.run  # WHY: Designates single Temporal workflow entrypoint method. | DOES: Registers `run()` as workflow entrypoint. | HOW: Temporal decorator. | NEXT: Define `async def run(self, data: ClaimAdjudicationInput)`.
    async def run(self, data: ClaimAdjudicationInput) -> dict[str, object]:  # WHY: Durable Saga orchestrating end-to-end claim payout or fraud hold. | DOES: Reserves funds, runs AI triage, settles MySQL or releases reserves via Saga compensation. | HOW: Uses `try/except` around post-reserve steps calling `release_claim_reserve`. | NEXT: Configure exponential backoff `RetryPolicy` (`2s` initial, `4` max attempts).
        retry = RetryPolicy(initial_interval=timedelta(seconds=2), maximum_attempts=4)  # WHY: Survives transient DB failovers and AI timeouts automatically. | DOES: Creates shared Temporal `RetryPolicy`. | HOW: Configures interval & attempt cap. | NEXT: Execute Step 1 (`reserve_claim_funds`) BEFORE entering compensation `try:` block.
        reservation_id = await workflow.execute_activity(  # WHY: Reserves net claim payout in Postgres first; if inactive policy fails here, nothing needs compensating! | DOES: Runs `reserve_claim_funds` durably and returns `reservation_id`. | HOW: Awaits Temporal activity stub. | NEXT: Pass activity ref, `[claim_id, policy_id, claimed_amount_usd]`, 15s timeout, and `retry`.
            reserve_claim_funds,  # WHY: Activity function reference. | DOES: Targets `reserve_claim_funds`. | HOW: Function ref. | NEXT: Pass exact 3 positional activity args.
            args=[data.claim_id, data.policy_id, data.claimed_amount_usd],  # WHY: Supplies claim, policy, and requested USD to Postgres activity. | DOES: Passes activity args. | HOW: List arg. | NEXT: Set 15s timeout and attach `retry`.
            start_to_close_timeout=timedelta(seconds=15),  # WHY: Detects crashed activity workers within 15s. | DOES: Sets attempt timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
            retry_policy=retry,  # WHY: Retries transient Postgres locks up to 4 times. | DOES: Attaches `RetryPolicy`. | HOW: Keyword arg. | NEXT: Close reserve call and enter compensation `try:` block.
        )  # WHY: Closes `execute_activity(reserve_claim_funds, ...)`. | DOES: Captures `reservation_id`. | HOW: Awaited call. | NEXT: Enter `try:` block guarding triage and MySQL payout with Saga compensation!
        try:  # WHY: Once funds are reserved, *any* fraud escalation or unrecoverable crash must execute `release_claim_reserve`! | DOES: Wraps triage + MySQL settlement with Saga compensation. | HOW: Standard `try/except` replayed deterministically. | NEXT: Execute Step 2 (`run_ai_fraud_triage`) returning `{fraud_risk_score, triggered_rules, ai_rationale}`.
            triage = await workflow.execute_activity(  # WHY: Runs AI RAG + rule triage inside a 30s durable activity so replay never re-bills LLM tokens! | DOES: Executes `run_ai_fraud_triage` and captures result dict. | HOW: Awaits Temporal activity stub. | NEXT: Pass activity ref, 4 args, 30s timeout, and `retry`.
                run_ai_fraud_triage,  # WHY: Activity function reference. | DOES: Targets `run_ai_fraud_triage`. | HOW: Function ref. | NEXT: Pass claim ID, policy ID, amount, and incident summary.
                args=[data.claim_id, data.policy_id, data.claimed_amount_usd, data.incident_summary],  # WHY: Supplies full claim context to AI + rule engine. | DOES: Passes 4 activity args. | HOW: List arg. | NEXT: Set 30s timeout and attach `retry`.
                start_to_close_timeout=timedelta(seconds=30),  # WHY: Allows time for embedding + vector search + tool-calling turns. | DOES: Sets 30s attempt timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
                retry_policy=retry,  # WHY: Retries transient HTTP/DB glitches. | DOES: Attaches `RetryPolicy`. | HOW: Keyword arg. | NEXT: Close triage call and extract `fraud_score`.
            )  # WHY: Closes `execute_activity(run_ai_fraud_triage, ...)`. | DOES: Captures triage dict. | HOW: Awaited call. | NEXT: Support both legacy float mock returns in tests AND dict returns in production cleanly!
            fraud_score = float(triage["fraud_risk_score"] if isinstance(triage, dict) else triage)  # WHY: Defensive handling lets unit tests mock `run_ai_fraud_triage` as either `0.81` or `{"fraud_risk_score": 0.81}` cleanly! | DOES: Extracts numeric float `fraud_score`. | HOW: `isinstance(..., dict)` check. | NEXT: Escalate high fraud (`>= 0.70`) to SIU and release reserved payout funds via Saga compensation!
            if fraud_score >= 0.70:  # WHY: Canonical SIU fraud cutoff matching gRPC & Django actions. | DOES: Branches high-risk claims to Saga compensation + SIU escalation. | HOW: Float comparison. | NEXT: Release reserve via `release_claim_reserve` with `SIU_ESCALATION`.
                await workflow.execute_activity(  # WHY: Unlocks payout reserve while Special Investigations Unit reviews the claim. | DOES: Runs compensating `release_claim_reserve`. | HOW: Awaits Temporal activity stub. | NEXT: Pass `[claim_id, reservation_id, "SIU_ESCALATION"]` and 10s timeout.
                    release_claim_reserve,  # WHY: Compensating undo activity. | DOES: Targets `release_claim_reserve`. | HOW: Function ref. | NEXT: Pass args.
                    args=[data.claim_id, reservation_id, "SIU_ESCALATION"],  # WHY: Releases exact hold and transitions Postgres claim to `SIU_ESCALATION`. | DOES: Passes 3 args. | HOW: List arg. | NEXT: Set 10s timeout.
                    start_to_close_timeout=timedelta(seconds=10),  # WHY: Fast compensation SLA. | DOES: Sets 10s timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
                    retry_policy=retry,  # WHY: Ensures compensation retries if Postgres has a brief failover! | DOES: Attaches retry policy to compensation too. | HOW: Keyword arg. | NEXT: Close compensation call and return `SIU_ESCALATION` summary.
                )  # WHY: Closes compensation `execute_activity`. | DOES: Completes SIU rollback. | HOW: Awaited call. | NEXT: Return SIU escalation status dict.
                return {"claim_id": data.claim_id, "status": "SIU_ESCALATION", "fraud_score": fraud_score}  # WHY: Terminates workflow cleanly with fraud metadata. | DOES: Returns SIU summary dict. | HOW: Early return. | NEXT: Proceed to Step 3 (`settle_mysql_ledger`) for cleared claims (`< 0.70`).

            tx_id = await workflow.execute_activity(  # WHY: Cleared claims commit idempotent MySQL payout + Postgres `SETTLED` update. | DOES: Executes `settle_mysql_ledger` durably. | HOW: Awaits Temporal activity stub. | NEXT: Pass `[claim_id, claimed_amount_usd]`, 20s timeout, and `retry`.
                settle_mysql_ledger,  # WHY: Double-entry settlement activity. | DOES: Targets `settle_mysql_ledger`. | HOW: Function ref. | NEXT: Pass claim ID and USD amount.
                args=[data.claim_id, data.claimed_amount_usd],  # WHY: Supplies payout parameters. | DOES: Passes 2 args. | HOW: List arg. | NEXT: Set 20s timeout and attach `retry`.
                start_to_close_timeout=timedelta(seconds=20),  # WHY: Bounds cross-DB MySQL + Postgres commit per retry. | DOES: Sets 20s timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
                retry_policy=retry,  # WHY: Idempotent SQL lets Temporal retry safely on MySQL deadlock. | DOES: Attaches `RetryPolicy`. | HOW: Keyword arg. | NEXT: Close settlement call and return `SETTLED` result.
            )  # WHY: Closes `execute_activity(settle_mysql_ledger, ...)`. | DOES: Captures MySQL TX ID. | HOW: Awaited call. | NEXT: Return `SETTLED` workflow result.
            return {"claim_id": data.claim_id, "status": "SETTLED", "ledger_tx": tx_id, "fraud_score": fraud_score}  # WHY: Records full settlement provenance in Temporal UI. | DOES: Returns settled summary dict. | HOW: Dict literal. | NEXT: Catch unhandled failures in `except Exception:` to run compensating rollback (`INTAKE_QUEUED`).
        except Exception:  # WHY: Any unrecoverable crash after `reserve_claim_funds` MUST release the locked funds so balances never drift! | DOES: Runs `release_claim_reserve(..., "INTAKE_QUEUED")` then re-raises original error. | HOW: Saga compensation catch-and-rethrow pattern. | NEXT: Execute `release_claim_reserve` cleanly and `raise`.
            await workflow.execute_activity(  # WHY: Guarantees reserve hold rolls back to `0` even if triage or MySQL fails permanently. | DOES: Invokes compensating rollback activity. | HOW: Awaits Temporal activity stub. | NEXT: Pass `[claim_id, reservation_id, "INTAKE_QUEUED"]`, 10s timeout, and `retry`.
                release_claim_reserve,  # WHY: Compensating undo activity. | DOES: Targets `release_claim_reserve`. | HOW: Function ref. | NEXT: Pass args resetting status back to `INTAKE_QUEUED`.
                args=[data.claim_id, reservation_id, "INTAKE_QUEUED"],  # WHY: Rewinds claim cleanly back to `INTAKE_QUEUED` after infra failure. | DOES: Passes 3 args. | HOW: List arg. | NEXT: Set 10s timeout and retry policy.
                start_to_close_timeout=timedelta(seconds=10),  # WHY: Bounds compensation attempt. | DOES: Sets 10s timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
                retry_policy=retry,  # WHY: Ensures compensation persists through transient DB hiccups. | DOES: Attaches retry policy. | HOW: Keyword arg. | NEXT: Close compensation call and re-raise original exception.
            )  # WHY: Closes rollback `execute_activity`. | DOES: Completes Saga undo. | HOW: Awaited call. | NEXT: Re-raise original failure so Temporal marks execution `FAILED` cleanly!
            raise  # WHY: Re-throwing preserves true failure visibility in Temporal & SRE alerting! | DOES: Propagates original exception. | HOW: Python bare `raise`. | NEXT: Implement `NetworkSLARemediationWorkflow` for 5G tower SLA breaches.


@workflow.defn  # WHY: Durable workflow automating 5G cell-tower degradation response without manual NOC scrambling! | DOES: Registers `NetworkSLARemediationWorkflow` in Temporal worker runtime. | HOW: Quarantines/degrades tower in Postgres then pages NOC on-call reliably. | NEXT: Define `@workflow.run` entrypoint method.
class NetworkSLARemediationWorkflow:  # WHY: Triggered by gRPC `StreamTelemetry` whenever latency > 30ms or packet loss > 0.35%. | DOES: Coordinates automated tower status transition and NOC pager notification. | HOW: Executes `quarantine_degraded_tower` then `notify_noc_pager` with retry policies. | NEXT: Decorate `run` with `@workflow.run`.
    @workflow.run  # WHY: Single workflow entrypoint required by Temporal SDK. | DOES: Registers `run()`. | HOW: Temporal decorator. | NEXT: Define `async def run(self, data: NetworkSLARemediationInput)`.
    async def run(self, data: NetworkSLARemediationInput) -> dict[str, object]:  # WHY: Ensures SLA remediation finishes reliably even if NOC pager webhook briefly returns 503. | DOES: Marks tower status in Postgres and pages NOC, returning remediation summary. | HOW: Awaits two durable activities sequentially. | NEXT: Define `RetryPolicy` and execute `quarantine_degraded_tower`.
        retry = RetryPolicy(initial_interval=timedelta(seconds=1), maximum_attempts=3)  # WHY: Fast 1s retry suits real-time telecom NOC alerting. | DOES: Configures 3-attempt retry policy. | HOW: `RetryPolicy`. | NEXT: Update cell tower status in Postgres first.
        tower_status = await workflow.execute_activity(  # WHY: Traffic routing sees `QUARANTINED`/`DEGRADED` status immediately before human responds to page! | DOES: Runs `quarantine_degraded_tower` durably. | HOW: Awaits Temporal activity. | NEXT: Pass `[tower_id, severity]`, 10s timeout, and `retry`.
            quarantine_degraded_tower,  # WHY: Activity function ref. | DOES: Targets `quarantine_degraded_tower`. | HOW: Function ref. | NEXT: Pass tower ID and severity.
            args=[data.tower_id, data.severity],  # WHY: Supplies offending tower and severity. | DOES: Passes 2 args. | HOW: List arg. | NEXT: Set 10s timeout and attach `retry`.
            start_to_close_timeout=timedelta(seconds=10),  # WHY: Fast DB update SLA. | DOES: Sets 10s timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
            retry_policy=retry,  # WHY: Retries transient Postgres glitches. | DOES: Attaches `RetryPolicy`. | HOW: Keyword arg. | NEXT: Close call and page NOC engineer.
        )  # WHY: Closes `execute_activity(quarantine_degraded_tower, ...)`. | DOES: Captures resulting `tower_status`. | HOW: Awaited call. | NEXT: Execute `notify_noc_pager`.
        alert_ref = await workflow.execute_activity(  # WHY: Durable activity ensures pager notification doesn't drop silently if webhook blips! | DOES: Runs `notify_noc_pager` durably. | HOW: Awaits Temporal activity. | NEXT: Pass `[tower_id, severity, p99_latency_ms, packet_loss_pct]`, 10s timeout, and `retry`.
            notify_noc_pager,  # WHY: Activity function ref. | DOES: Targets `notify_noc_pager`. | HOW: Function ref. | NEXT: Pass tower & KPI metrics.
            args=[data.tower_id, data.severity, data.p99_latency_ms, data.packet_loss_pct],  # WHY: Supplies incident telemetry to pager webhook. | DOES: Passes 4 args. | HOW: List arg. | NEXT: Set 10s timeout and attach `retry`.
            start_to_close_timeout=timedelta(seconds=10),  # WHY: Bounds webhook HTTP attempt. | DOES: Sets 10s timeout. | HOW: `timedelta`. | NEXT: Attach `retry_policy=retry`.
            retry_policy=retry,  # WHY: Retries temporary webhook 5xx errors automatically. | DOES: Attaches `RetryPolicy`. | HOW: Keyword arg. | NEXT: Close call and return remediation summary dict.
        )  # WHY: Closes `execute_activity(notify_noc_pager, ...)`. | DOES: Captures `alert_ref`. | HOW: Awaited call. | NEXT: Return completed SLA workflow summary.
        return {"tower_id": data.tower_id, "tower_status": tower_status, "alert_ref": alert_ref}  # WHY: Records full remediation outcome cleanly in Temporal UI. | DOES: Returns summary dict. | HOW: Dict literal. | NEXT: Register both workflows & all 6 activities inside `worker.py`!
