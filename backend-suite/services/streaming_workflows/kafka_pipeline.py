"""
Apache Kafka Consistent-Hashing Partitioner, Enrichment Sink, Transactional Outbox Relay, & DLQ Consumer.
- Routes `telecom.cdr.raw.v1` -> Postgres idempotent CDR insert + `telecom.cdr.enriched.v1` (Apache Druid).
- Routes `insurance.claims.intake.v1` -> starts durable Temporal `ClaimAdjudicationWorkflow`.
- Polls Postgres `event_outbox` to guarantee zero lost lifecycle events.
"""  # WHY: Summarizes real downstream Kafka wiring (CDR enrichment + Postgres sink + Temporal trigger + Outbox relay + DLQ). | DOES: Implements partitioner, enrichment helper, Kafka message router, outbox relay, and DLQ loop. | HOW: Uses `ConsistentHashRing`, `asyncpg`, `AIOKafkaConsumer`/`Producer`, and Temporal `Client`. | NEXT: Enable postponed annotations and import stdlib + aiokafka modules.
from __future__ import annotations  # WHY: Defers annotation parsing until runtime inspection. | DOES: Keeps type hints lazy across file. | HOW: PEP 563 directive; must precede other imports. | NEXT: Import `asyncio`, `bisect`, `hashlib`, `json`, `logging`, `os`, `datetime`, and `typing`.

import asyncio  # WHY: Needed for outbox polling sleep & concurrent consumer/outbox tasks. | DOES: Imports stdlib `asyncio`. | HOW: Async runtime primitives. | NEXT: Import `bisect` for O(log N) binary search on consistent hash ring.
import bisect  # WHY: Binary search (`bisect_right`) resolves partitions in O(log N) instead of linear scanning vnodes. | DOES: Imports stdlib `bisect`. | HOW: Searches sorted `self.keys`. | NEXT: Import `hashlib` for deterministic process-independent MD5 hashing.
import hashlib  # WHY: Python's built-in `hash()` changes per restart (`PYTHONHASHSEED`); MD5 stays identical across all pods! | DOES: Imports `hashlib`. | HOW: Hashes `"p-{p}-v-{v}"` and `routing_key`. | NEXT: Import `json`, `logging`, and `os`.
import json  # WHY: Decodes/encodes UTF-8 JSON Kafka event payloads cleanly. | DOES: Imports stdlib `json`. | HOW: Used by `loads` and `dumps`. | NEXT: Import `logging` and `os`.
import logging  # WHY: Emits structured alerts for DLQ quarantine and Temporal workflow dispatch. | DOES: Imports stdlib `logging`. | HOW: Backs `logger`. | NEXT: Import `os`, `datetime`, `Any`, and `Iterable`.
import os  # WHY: Reads `KAFKA_BOOTSTRAP_SERVERS`, `POSTGRES_DSN`, and `TEMPORAL_ADDRESS` from env. | DOES: Imports stdlib `os`. | HOW: Exposes `os.getenv`. | NEXT: Import `datetime`, `timezone` for CDR `recorded_at` timestamps.
from datetime import datetime, timezone  # WHY: Converts `ts_ms` epoch integers into timezone-aware UTC `datetime`s for Postgres. | DOES: Imports `datetime` and `timezone`. | HOW: `datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc)`. | NEXT: Import `Any` and `Iterable`.
from typing import Any, Iterable  # WHY: Clean typing for payloads and arbitrary partition iterables. | DOES: Imports `Any` and `Iterable`. | HOW: Typing constructs. | NEXT: Import async Kafka consumer and producer.

from aiokafka import AIOKafkaConsumer, AIOKafkaProducer  # WHY: Async Kafka client sustaining high-throughput streaming without blocking. | DOES: Imports `AIOKafkaConsumer` and `AIOKafkaProducer`. | HOW: `aiokafka` library. | NEXT: Create module logger `"telcosure.kafka"` and implement `ConsistentHashRing`.

logger = logging.getLogger("telcosure.kafka")  # WHY: Namespaces streaming logs for easy CloudWatch/Loki filtering. | DOES: Creates `"telcosure.kafka"` logger. | HOW: `logging.getLogger`. | NEXT: Implement `ConsistentHashRing`.


class ConsistentHashRing:  # WHY: Distributes keys uniformly across 32 partitions via virtual nodes while preserving deterministic per-subscriber order. | DOES: Maps string `routing_key`s consistently to partition integers. | HOW: Places `vnodes` points per partition around a 64-bit sorted ring. | NEXT: Build sorted ring in `__init__`.
    def __init__(self, partitions: Iterable[int], vnodes: int = 128) -> None:  # WHY: 128 virtual nodes/partition eliminates partition hot-spotting. | DOES: Builds sorted ring of `(hash_pos, partition_id)`. | HOW: MD5 hashes `(p, v)` pairs and sorts ascending. | NEXT: Initialize `self.ring`.
        self.ring: list[tuple[int, int]] = []  # WHY: Stores sorted ring tuples. | DOES: Allocates empty list. | HOW: Typed attribute. | NEXT: Populate vnodes for each partition.
        for p in partitions:  # WHY: Every physical partition gets `vnodes` markers around the circle. | DOES: Loops over partitions (`0..31`). | HOW: `for` loop. | NEXT: Inner loop creating `vnodes` virtual markers.
            for v in range(vnodes):  # WHY: More vnodes improve statistical spread across partitions. | DOES: Loops `0..vnodes-1`. | HOW: Inner `for` loop. | NEXT: Compute deterministic 64-bit ring coordinate via MD5.
                digest = hashlib.md5(f"p-{p}-v-{v}".encode()).hexdigest()  # WHY: Deterministic hex digest independent of `PYTHONHASHSEED`. | DOES: Hashes vnode string. | HOW: `.encode()` -> `md5` -> `.hexdigest()`. | NEXT: Append `(int_token, p)`.
                self.ring.append((int(digest[:16], 16), p))  # WHY: First 16 hex chars form a clean 64-bit unsigned integer coordinate. | DOES: Appends tuple to `self.ring`. | HOW: `int(..., 16)` conversion. | NEXT: Sort ring ascending by token.
        self.ring.sort(key=lambda item: item[0])  # WHY: Required for O(log N) binary search via `bisect_right`. | DOES: Sorts `self.ring` in place by hash integer. | HOW: `.sort(key=...)`. | NEXT: Extract flat sorted `self.keys` list for faster `bisect_right`.
        self.keys = [item[0] for item in self.ring]  # WHY: Searching flat ints is faster than custom tuple comparisons. | DOES: Stores parallel sorted token list. | HOW: List comprehension. | NEXT: Implement `get_partition(routing_key)`.

    def get_partition(self, routing_key: str) -> int:  # WHY: Maps `subscriber_id` consistently to its owning Kafka partition. | DOES: Returns target partition integer for `routing_key`. | HOW: Binary-searches `self.keys` and wraps modulo ring size. | NEXT: Guard empty ring.
        if not self.ring:  # WHY: Avoids `ZeroDivisionError` when ring is empty. | DOES: Returns `0` safely. | HOW: Truthiness check. | NEXT: Hash `routing_key` identically.
            return 0  # WHY: Fallback partition. | DOES: Returns `0`. | HOW: Early return. | NEXT: Compute 64-bit MD5 coordinate `h`.
        h = int(hashlib.md5(routing_key.encode()).hexdigest()[:16], 16)  # WHY: Uses identical hash space (`digest[:16]`) as `__init__`. | DOES: Computes integer ring coordinate `h`. | HOW: MD5 hex slice -> `int(..., 16)`. | NEXT: Binary-search clockwise neighbor and wrap modulo length.
        idx = bisect.bisect_right(self.keys, h) % len(self.ring)  # WHY: Modulo wraps keys beyond the highest vnode seamlessly back to index `0`. | DOES: Resolves clockwise vnode index. | HOW: `bisect_right` + `%`. | NEXT: Return physical partition ID.
        return self.ring[idx][1]  # WHY: Tuple index `[1]` stores owning partition integer. | DOES: Returns partition ID. | HOW: Indexing. | NEXT: Define pure `enrich_cdr_event` helper turning raw FastAPI CDR payloads into Druid/Postgres-ready records.


DEFAULT_RING = ConsistentHashRing(partitions=range(32), vnodes=128)  # WHY: Shared 32-partition ring reused across enrichment calls without rebuilding 4,096 vnodes per message! | DOES: Instantiates default 32-partition `ConsistentHashRing`. | HOW: Module singleton. | NEXT: Implement `enrich_cdr_event(payload, ring)`.


def enrich_cdr_event(payload: dict[str, Any], ring: ConsistentHashRing = DEFAULT_RING) -> dict[str, Any]:  # WHY: Isolating CDR anomaly & partition/shard tagging as a pure function makes streaming enrichment 100% unit-testable! | DOES: Adds `anomaly_flag` (`is_roaming` & `>2.5GB`), `kafka_partition`, `pg_shard`, and ISO/UTC `recorded_at`. | HOW: Reads fields from `payload`, computes flags & ring partition, and returns enriched copy. | NEXT: Detect roaming bill-shock anomalies above `2_500_000_000` bytes.
    is_roaming = bool(payload.get("is_roaming", False))  # WHY: Extracts roaming status cleanly. | DOES: Normalizes `is_roaming` bool. | HOW: `bool(payload.get(...))`. | NEXT: Extract transferred byte volume.
    bytes_transferred = int(payload.get("bytes_transferred", 0))  # WHY: Needed for >2.5 GB roaming anomaly check. | DOES: Extracts integer byte count. | HOW: `int(payload.get(...))`. | NEXT: Compute anomaly flag matching Express & Django rules!
    anomaly_flag = bool(payload.get("anomaly_flag")) or (is_roaming and bytes_transferred > 2_500_000_000)  # WHY: Roaming sessions exceeding 2.5 GB trigger proactive fraud/bill-shock alerts! | DOES: Sets `anomaly_flag=True` if already flagged OR roaming > 2.5GB. | HOW: Boolean expression. | NEXT: Resolve `subscriber_id`, consistent-hash partition, and Postgres shard (`partition % 3`).
    subscriber_id = str(payload.get("subscriber_id", ""))  # WHY: Consistent-hash key guarantees ordered CDRs per subscriber. | DOES: Extracts `subscriber_id` string. | HOW: `str(payload.get(...))`. | NEXT: Compute Kafka partition & shard ID.
    partition = ring.get_partition(subscriber_id) if subscriber_id else 0  # WHY: Records deterministic partition assignment matching Kafka brokers. | DOES: Assigns `0..31` partition. | HOW: Calls `ring.get_partition`. | NEXT: Compute UTC timestamp from `ts_ms` (defaulting to now).
    ts_ms = int(payload.get("ts_ms") or int(datetime.now(timezone.utc).timestamp() * 1000))  # WHY: Matches `ts_ms` stamped by FastAPI gateway and expected by Apache Druid `druid_ingestion_spec.json`! | DOES: Extracts or synthesizes UTC epoch ms. | HOW: `int(...)` with fallback. | NEXT: Return enriched dict copy ready for Druid + Postgres.
    return {  # WHY: Preserves all original fields while adding server-verified enrichment metadata. | DOES: Returns enriched CDR dictionary. | HOW: Dict unpacking + extra keys. | NEXT: Populate `anomaly_flag`, `kafka_partition`, `pg_shard`, `ts_ms`, and `recorded_at`.
        **payload,  # WHY: Copies raw validated CDR fields (`event_id`, `subscriber_id`, `cell_tower_id`, etc.). | DOES: Preserves original keys. | HOW: Dict unpack `**payload`. | NEXT: Add computed `anomaly_flag`.
        "anomaly_flag": anomaly_flag,  # WHY: Consumed by Druid OLAP & Postgres partial index `idx_cdr_anomaly_partial`. | DOES: Sets `anomaly_flag`. | HOW: Key-value pair. | NEXT: Add `kafka_partition` and `pg_shard`.
        "kafka_partition": partition,  # WHY: Tracks owning partition for shard debugging. | DOES: Sets `kafka_partition`. | HOW: Key-value pair. | NEXT: Derive Postgres shard (`partition % 3`).
        "pg_shard": partition % 3,  # WHY: Mirrors TelcoSure's 3-shard PostgreSQL layout (`shard = partition % 3`). | DOES: Computes `0`, `1`, or `2` shard ID. | HOW: Modulo 3. | NEXT: Include `ts_ms` and ISO `recorded_at`.
        "ts_ms": ts_ms,  # WHY: Apache Druid `timestampSpec` reads numeric epoch milliseconds from `"ts_ms"`. | DOES: Sets `ts_ms`. | HOW: Key-value pair. | NEXT: Format ISO-8601 `recorded_at`.
        "recorded_at": datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).isoformat(),  # WHY: Human-readable UTC timestamp for downstream analytics/logs. | DOES: Formats UTC ISO string. | HOW: `datetime.fromtimestamp(..., tz=UTC).isoformat()`. | NEXT: Implement `process_kafka_event` dispatching CDRs and Insurance claims to real sinks!
    }  # WHY: Closes `enrich_cdr_event` return dict. | DOES: Completes CDR enrichment helper. | HOW: Ends dict literal. | NEXT: Implement `process_kafka_event`.


async def process_kafka_event(  # WHY: Bridges raw Kafka topics to real downstream engines: Postgres + Druid (`telecom.cdr.enriched.v1`) AND Temporal workflows (`ClaimAdjudicationWorkflow`)! | DOES: Routes parsed event dicts by `topic` to the proper database/workflow sink. | HOW: Accepts optional `pg_pool`, `enriched_producer`, and `temporal_client` for clean dependency injection & testing. | NEXT: Define parameters with optional clients cleanly typed.
    topic: str,  # WHY: Distinguishes `"telecom.cdr.raw.v1"` from `"insurance.claims.intake.v1"`. | DOES: Identifies source Kafka topic. | HOW: String parameter. | NEXT: Accept parsed JSON dict `payload`.
    payload: dict[str, Any],  # WHY: Parsed JSON body validated in consumer loop. | DOES: Holds event dictionary. | HOW: Dict parameter. | NEXT: Accept optional Postgres pool, Kafka producer, and Temporal client.
    pg_pool: Any = None,  # WHY: Enables idempotent Postgres CDR inserts without creating per-message connections. | DOES: Optional `asyncpg.Pool` dependency. | HOW: Injected by `consume_with_dlq` or test mock. | NEXT: Accept `enriched_producer`.
    enriched_producer: Any = None,  # WHY: Publishes enriched CDRs onto `"telecom.cdr.enriched.v1"` for Apache Druid ingestion! | DOES: Optional `AIOKafkaProducer` dependency. | HOW: Calls `.send_and_wait(...)`. | NEXT: Accept `temporal_client`.
    temporal_client: Any = None,  # WHY: Starts durable Temporal workflows directly when insurance intake events arrive! | DOES: Optional `temporalio.client.Client` dependency. | HOW: Calls `.start_workflow(...)`. | NEXT: Branch on `topic == "telecom.cdr.raw.v1"` vs `"insurance.claims.intake.v1"`.
) -> dict[str, Any]:  # WHY: Returning a structured summary makes automated unit testing clean and explicit! | DOES: Dispatches event and returns summary metadata (`action`, `enriched`/`workflow_id`). | HOW: Async function branching by topic. | NEXT: Handle Telecom raw CDR enrichment + Postgres + Druid emission.
    if topic == "telecom.cdr.raw.v1":  # WHY: Telecom CDR events need anomaly enrichment, Postgres persistence, and Druid topic forwarding. | DOES: Handles raw telecom CDR stream. | HOW: Topic string match. | NEXT: Enrich payload via `enrich_cdr_event`.
        enriched = enrich_cdr_event(payload)  # WHY: Computes `anomaly_flag`, partition/shard tags, and `recorded_at`. | DOES: Builds enriched CDR dict. | HOW: Calls `enrich_cdr_event`. | NEXT: Persist idempotently into `telecom_cdr_events` if `pg_pool` is attached.
        if pg_pool is not None:  # WHY: Guarantees safe persistence when Postgres pool is active. | DOES: Inserts CDR row idempotently (`ON CONFLICT DO NOTHING`). | HOW: Borrows connection from `pg_pool`. | NEXT: Execute parameterized SQL `INSERT`.
            recorded_dt = datetime.fromtimestamp(enriched["ts_ms"] / 1000, tz=timezone.utc)  # WHY: `asyncpg` binds native `datetime` objects directly to `TIMESTAMPTZ` columns! | DOES: Converts `ts_ms` to UTC `datetime`. | HOW: `datetime.fromtimestamp`. | NEXT: Acquire Postgres connection and insert row.
            async with pg_pool.acquire() as conn:  # WHY: Releases connection immediately back to pool. | DOES: Leases `conn`. | HOW: `async with`. | NEXT: Run `ON CONFLICT (event_id, recorded_at) DO NOTHING` matching partitioned PK!
                await conn.execute(  # WHY: Partitioned table PK `(event_id, recorded_at)` makes duplicate Kafka deliveries completely idempotent! | DOES: Inserts CDR into PostgreSQL `telecom_cdr_events`. | HOW: Parameterized `$1..$9` SQL. | NEXT: Pass SQL and exact column values.
                    """
                    INSERT INTO telecom_cdr_events
                        (event_id, subscriber_id, tower_id, slice_type, duration_ms, bytes_transferred, is_roaming, anomaly_flag, recorded_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                    ON CONFLICT (event_id, recorded_at) DO NOTHING
                    """,  # WHY: Avoids failing consumer on Kafka at-least-once replays! | DOES: Inserts or ignores duplicate CDR. | HOW: Postgres `ON CONFLICT DO NOTHING`. | NEXT: Pass exact 9 bind values.
                    str(enriched["event_id"]),  # WHY: `$1` -> `event_id`. | DOES: Supplies event PK. | HOW: String cast. | NEXT: `$2` -> `subscriber_id`.
                    str(enriched["subscriber_id"]),  # WHY: `$2` -> `subscriber_id`. | DOES: Supplies subscriber FK. | HOW: String cast. | NEXT: `$3` -> `tower_id` (from `cell_tower_id`).
                    str(enriched["cell_tower_id"]),  # WHY: FastAPI sends `cell_tower_id`; SQL column is `tower_id` (`$3`). | DOES: Maps `cell_tower_id` -> `tower_id`. | HOW: String cast. | NEXT: `$4..$9`.
                    str(enriched["slice_type"]),  # WHY: `$4` -> `slice_type`. | DOES: Supplies 5G slice. | HOW: String cast. | NEXT: `$5` -> `duration_ms`.
                    int(enriched["duration_ms"]),  # WHY: `$5` -> `duration_ms`. | DOES: Supplies integer duration. | HOW: `int` cast. | NEXT: `$6` -> `bytes_transferred`.
                    int(enriched["bytes_transferred"]),  # WHY: `$6` -> `bytes_transferred`. | DOES: Supplies integer bytes. | HOW: `int` cast. | NEXT: `$7` -> `is_roaming`.
                    bool(enriched["is_roaming"]),  # WHY: `$7` -> `is_roaming`. | DOES: Supplies roaming flag. | HOW: `bool` cast. | NEXT: `$8` -> `anomaly_flag`.
                    bool(enriched["anomaly_flag"]),  # WHY: `$8` -> `anomaly_flag`. | DOES: Supplies anomaly flag. | HOW: `bool` cast. | NEXT: `$9` -> `recorded_at`.
                    recorded_dt,  # WHY: `$9` -> `recorded_at` TIMESTAMPTZ. | DOES: Supplies UTC datetime. | HOW: `datetime` object. | NEXT: Close `conn.execute(...)`.
                )  # WHY: Closes `conn.execute(...)`. | DOES: Persists CDR row. | HOW: Awaited query. | NEXT: Forward enriched JSON to `telecom.cdr.enriched.v1` for Apache Druid!
        if enriched_producer is not None:  # WHY: Feeds enriched events directly into Apache Druid's Kafka supervisor (`druid_ingestion_spec.json`!). | DOES: Publishes enriched CDR JSON to `"telecom.cdr.enriched.v1"`. | HOW: Calls `send_and_wait`. | NEXT: Send enriched payload keyed by `subscriber_id`.
            await enriched_producer.send_and_wait(  # WHY: Waits for broker ACK before consumer commits raw offset! | DOES: Publishes to `"telecom.cdr.enriched.v1"`. | HOW: Awaits `send_and_wait`. | NEXT: Pass topic, key, and JSON bytes.
                "telecom.cdr.enriched.v1",  # WHY: Exact topic name matched in `druid_ingestion_spec.json`! | DOES: Targets Druid ingestion topic. | HOW: Topic string. | NEXT: Pass UTF-8 `subscriber_id` key.
                key=str(enriched.get("subscriber_id", "")).encode("utf-8"),  # WHY: Preserves per-subscriber partition ordering into Druid too. | DOES: Encodes partition key. | HOW: `.encode("utf-8")`. | NEXT: Serialize enriched JSON bytes.
                value=json.dumps(enriched).encode("utf-8"),  # WHY: Raw JSON UTF-8 bytes accepted by bare `AIOKafkaProducer`! | DOES: Serializes enriched event. | HOW: `json.dumps(...).encode()`. | NEXT: Close `send_and_wait(...)`.
            )  # WHY: Closes `send_and_wait`. | DOES: Confirms Druid feed emission. | HOW: Awaited publish. | NEXT: Return CDR processing summary.
        return {"action": "cdr_enriched", "event_id": enriched.get("event_id"), "anomaly_flag": enriched["anomaly_flag"]}  # WHY: Structured status for logs/tests. | DOES: Returns summary dict. | HOW: Dict literal. | NEXT: Handle `insurance.claims.intake.v1` -> Temporal workflow start!

    if topic == "insurance.claims.intake.v1":  # WHY: Bridges FastAPI claim intake events straight into durable Temporal `ClaimAdjudicationWorkflow`! | DOES: Starts Temporal workflow `wf-claim-{claim_id}` on `"telcosure-claims-tq"`. | HOW: Calls `temporal_client.start_workflow(...)`. | NEXT: Build deterministic workflow ID and `ClaimAdjudicationInput`.
        claim_id = str(payload["claim_id"])  # WHY: Required claim ID from FastAPI intake payload. | DOES: Extracts `claim_id`. | HOW: Dict lookup. | NEXT: Format deterministic workflow ID `wf-claim-{claim_id}` preventing duplicate runs on Kafka replay!
        workflow_id = f"wf-claim-{claim_id}"  # WHY: Temporal guarantees at most one active execution per `workflow_id`, making Kafka retries idempotent! | DOES: Builds deterministic Temporal ID. | HOW: f-string. | NEXT: Start `ClaimAdjudicationWorkflow` when `temporal_client` is active.
        if temporal_client is not None:  # WHY: Allows running consumer/tests cleanly when Temporal client is attached or mocked. | DOES: Starts Temporal workflow execution asynchronously. | HOW: Imports `ClaimAdjudicationInput` & `ClaimAdjudicationWorkflow` and calls `start_workflow`. | NEXT: Import workflow symbols and start execution.
            from temporal_workflows import ClaimAdjudicationInput, ClaimAdjudicationWorkflow  # WHY: Deferred import prevents circular dependencies when `worker.py` loads `temporal_workflows`. | DOES: Imports workflow & input dataclass. | HOW: Local import. | NEXT: Call `await temporal_client.start_workflow(...)`.
            await temporal_client.start_workflow(  # WHY: Enqueues durable claim adjudication workflow without blocking the Kafka consumer on LLM calls! | DOES: Launches `ClaimAdjudicationWorkflow.run`. | HOW: Awaits `start_workflow`. | NEXT: Pass workflow `.run`, `ClaimAdjudicationInput`, deterministic `id`, and `task_queue`.
                ClaimAdjudicationWorkflow.run,  # WHY: Target Temporal workflow entrypoint. | DOES: Specifies workflow method. | HOW: Method reference. | NEXT: Pass typed input payload.
                ClaimAdjudicationInput(  # WHY: Packs claim fields cleanly into dataclass payload. | DOES: Constructs `ClaimAdjudicationInput`. | HOW: Dataclass constructor. | NEXT: Supply `claim_id`, `policy_id`, `claimed_amount_usd`, and `incident_summary`.
                    claim_id=claim_id,  # WHY: Claim PK. | DOES: Sets `claim_id`. | HOW: Keyword arg. | NEXT: Pass `policy_id`.
                    policy_id=str(payload["policy_id"]),  # WHY: Underwriting policy PK. | DOES: Sets `policy_id`. | HOW: Keyword arg. | NEXT: Pass `claimed_amount_usd`.
                    claimed_amount_usd=float(payload["claimed_amount_usd"]),  # WHY: Requested USD payout. | DOES: Sets `claimed_amount_usd`. | HOW: Keyword arg. | NEXT: Pass `incident_summary`.
                    incident_summary=str(payload.get("incident_summary", "")),  # WHY: Narrative passed to AI RAG fraud agent. | DOES: Sets `incident_summary`. | HOW: Keyword arg. | NEXT: Close `ClaimAdjudicationInput`.
                ),  # WHY: Closes `ClaimAdjudicationInput(...)`. | DOES: Completes workflow payload. | HOW: Ends constructor. | NEXT: Pass deterministic `id` and canonical `task_queue`.
                id=workflow_id,  # WHY: Prevents duplicate workflows if Kafka delivers `claim_id` twice! | DOES: Sets Temporal workflow ID. | HOW: Keyword `id=`. | NEXT: Target `"telcosure-claims-tq"`.
                task_queue=os.getenv("TEMPORAL_TASK_QUEUE", "telcosure-claims-tq"),  # WHY: Matches `worker.py` polled task queue! | DOES: Sets target queue. | HOW: `os.getenv`. | NEXT: Close `start_workflow(...)`.
            )  # WHY: Closes `temporal_client.start_workflow(...)`. | DOES: Dispatches durable workflow. | HOW: Awaited RPC to Temporal frontend. | NEXT: Return workflow dispatch summary.
        return {"action": "workflow_started", "claim_id": claim_id, "workflow_id": workflow_id}  # WHY: Confirms Temporal workflow launch. | DOES: Returns summary dict. | HOW: Dict literal. | NEXT: Return ignored summary for unknown future topics.

    return {"action": "ignored", "topic": topic}  # WHY: Safely handles unrecognized topics without crashing. | DOES: Returns ignored marker. | HOW: Dict literal. | NEXT: Implement `relay_transactional_outbox` polling Postgres `event_outbox`.


async def relay_transactional_outbox(pg_pool: Any, producer: Any, batch_size: int = 100) -> int:  # WHY: Implements transactional outbox pattern (`001_postgres_partitions_pgvector.sql` `event_outbox` table) so DB mutations and Kafka events stay atomic! | DOES: Publishes unpublished `event_outbox` rows to Kafka and stamps `published_at = NOW()`, returning published count. | HOW: Uses `FOR UPDATE SKIP LOCKED` so multiple relay pods never publish the same row twice! | NEXT: Borrow Postgres connection and run inside transaction.
    published = 0  # WHY: Tracks how many outbox records drained in this batch. | DOES: Initializes counter `0`. | HOW: Integer counter. | NEXT: Acquire connection and open transaction.
    async with pg_pool.acquire() as conn:  # WHY: Borrows connection cleanly from `pg_pool`. | DOES: Leases `conn`. | HOW: Async context manager. | NEXT: Wrap `SELECT ... FOR UPDATE SKIP LOCKED` + publish + `UPDATE` inside one transaction!
        async with conn.transaction():  # WHY: Locks selected rows solely for this relay instance until `published_at` is stamped! | DOES: Opens transaction. | HOW: `conn.transaction()`. | NEXT: Fetch up to `batch_size` unpublished outbox rows cleanly without blocking sibling workers (`SKIP LOCKED`).
            rows = await conn.fetch(  # WHY: `FOR UPDATE SKIP LOCKED` is the gold-standard Postgres pattern for parallel queue/outbox workers! | DOES: Claims up to `batch_size` unpublished rows. | HOW: Parameterized `$1` query. | NEXT: Pass SQL and `batch_size`.
                """
                SELECT outbox_id, aggregate_id, topic, payload
                FROM event_outbox
                WHERE published_at IS NULL
                ORDER BY outbox_id
                LIMIT $1
                FOR UPDATE SKIP LOCKED
                """,  # WHY: Uses partial index `idx_outbox_unpublished` (`WHERE published_at IS NULL`)! | DOES: Queries unpublished events safely. | HOW: Parameterized SQL. | NEXT: Bind `$1 = batch_size`.
                batch_size,  # WHY: Bounds memory per batch. | DOES: Sets `LIMIT`. | HOW: Int arg. | NEXT: Publish each row to Kafka and stamp `published_at = NOW()`.
            )  # WHY: Closes `conn.fetch(...)`. | DOES: Stores locked outbox rows. | HOW: Awaited query. | NEXT: Iterate locked rows, publish to Kafka, and mark published.
            for row in rows:  # WHY: Publishes each outbox event sequentially inside the locked batch. | DOES: Iterates outbox rows. | HOW: `for` loop. | NEXT: Normalize payload bytes (handles dict or JSON string cleanly) and send to Kafka.
                raw_payload = row["payload"]  # WHY: `asyncpg` returns `jsonb` either as JSON str or dict depending on codec. | DOES: Reads `payload` column. | HOW: Record key lookup. | NEXT: Encode to UTF-8 bytes cleanly.
                value_bytes = (raw_payload if isinstance(raw_payload, str) else json.dumps(raw_payload)).encode("utf-8")  # WHY: Handles both string and dict `jsonb` representations cleanly! | DOES: Converts payload to UTF-8 bytes. | HOW: Conditional `json.dumps` + `.encode`. | NEXT: Send to target Kafka topic keyed by `aggregate_id`.
                await producer.send_and_wait(  # WHY: Waits for broker ACK before marking row `published_at = NOW()`. | DOES: Publishes outbox event to Kafka. | HOW: Awaits `send_and_wait`. | NEXT: Pass topic, key, and `value_bytes`.
                    str(row["topic"]),  # WHY: Routes to exact topic recorded when transaction committed. | DOES: Sets Kafka topic. | HOW: String cast. | NEXT: Key by `aggregate_id` to maintain ordering per claim/tower!
                    key=str(row["aggregate_id"]).encode("utf-8"),  # WHY: Guarantees ordering per entity. | DOES: Sets UTF-8 partition key. | HOW: `.encode("utf-8")`. | NEXT: Pass `value_bytes`.
                    value=value_bytes,  # WHY: Sends raw UTF-8 JSON bytes. | DOES: Sets Kafka message payload. | HOW: Keyword arg. | NEXT: Close `send_and_wait`.
                )  # WHY: Closes `producer.send_and_wait(...)`. | DOES: Confirms Kafka delivery. | HOW: Awaited publish. | NEXT: Mark outbox row published so it won't replay again.
                await conn.execute("UPDATE event_outbox SET published_at = NOW() WHERE outbox_id = $1", row["outbox_id"])  # WHY: Marks row done so `idx_outbox_unpublished` immediately excludes it! | DOES: Sets `published_at = NOW()`. | HOW: Parameterized `$1` `UPDATE`. | NEXT: Increment `published` counter.
                published += 1  # WHY: Counts delivered outbox rows. | DOES: Increments counter. | HOW: `+= 1`. | NEXT: Return `published` count.
    return published  # WHY: Lets caller/metrics track outbox drain rate cleanly. | DOES: Returns count of published rows. | HOW: Return statement. | NEXT: Update `consume_with_dlq` to wire live Postgres pool, enriched Kafka producer, Temporal client, and DLQ producer!


async def consume_with_dlq(bootstrap_servers: str) -> None:  # WHY: Production streaming loop connecting raw Kafka topics -> Postgres/Druid/Temporal with DLQ fallback! | DOES: Consumes raw CDR & claim topics, dispatches via `process_kafka_event`, and shunts poison pills to `<topic>.dlq`. | HOW: Connects `AIOKafkaConsumer`, `AIOKafkaProducer`, optional `asyncpg` pool, and optional Temporal `Client`. | NEXT: Start consumer, producer, Postgres pool, and Temporal client.
    consumer = AIOKafkaConsumer(  # WHY: Subscribes to both raw telecom & insurance streams under one horizontally scalable consumer group. | DOES: Creates `AIOKafkaConsumer`. | HOW: Manual commits (`enable_auto_commit=False`) ensure zero message loss! | NEXT: Pass topic names and consumer configs.
        "telecom.cdr.raw.v1",  # WHY: Raw 5G CDR stream. | DOES: Subscribes to CDRs. | HOW: Positional arg 1. | NEXT: Also subscribe to `insurance.claims.intake.v1`.
        "insurance.claims.intake.v1",  # WHY: Raw claim intake stream. | DOES: Subscribes to claims. | HOW: Positional arg 2. | NEXT: Configure brokers, consumer group, manual commits, and batch cap.
        bootstrap_servers=bootstrap_servers,  # WHY: Targets Kafka brokers. | DOES: Sets bootstrap list. | HOW: Keyword arg. | NEXT: Join consumer group.
        group_id="telcosure-enrichment-cg",  # WHY: Horizontal pods share partitions automatically. | DOES: Sets consumer group ID. | HOW: Keyword arg. | NEXT: Disable auto-commit.
        enable_auto_commit=False,  # WHY: Commit ONLY after sink write or DLQ write succeeds! | DOES: Enables explicit commits. | HOW: Boolean flag. | NEXT: Bound `max_poll_records=500`.
        max_poll_records=500,  # WHY: Prevents rebalance timeouts on heavy batches. | DOES: Caps poll size at 500. | HOW: Consumer setting. | NEXT: Create producer for both enriched events (`telecom.cdr.enriched.v1`) and `.dlq` isolation!
    )  # WHY: Closes `AIOKafkaConsumer(...)`. | DOES: Stores consumer handle. | HOW: Ends constructor. | NEXT: Instantiate `producer` used for enriched + DLQ emissions.
    producer = AIOKafkaProducer(bootstrap_servers=bootstrap_servers)  # WHY: Reusing one producer cleanly handles both `telecom.cdr.enriched.v1` and `<topic>.dlq`. | DOES: Creates `AIOKafkaProducer`. | HOW: Constructor call. | NEXT: Initialize optional Postgres pool and Temporal client from env vars cleanly.

    pg_pool = None  # WHY: Keeps consumer startup resilient if running in isolated/partial test topologies. | DOES: Initializes nullable Postgres pool reference. | HOW: Variable initialization. | NEXT: Connect Postgres pool when `POSTGRES_DSN` is available.
    temporal_client = None  # WHY: Holds optional connected Temporal client. | DOES: Initializes nullable Temporal client reference. | HOW: Variable initialization. | NEXT: Connect `asyncpg` & Temporal inside guarded `try` blocks, then start consumer/producer.
    try:  # WHY: Connects Postgres pool for CDR persistence + outbox relay cleanly when configured. | DOES: Attempts `asyncpg.create_pool` if `POSTGRES_DSN` is set. | HOW: Lazy-imports `asyncpg`. | NEXT: Check `POSTGRES_DSN` env var.
        if os.getenv("POSTGRES_DSN"):  # WHY: Avoids failing startup in Kafka-only smoke runs if Postgres DSN isn't configured. | DOES: Checks `POSTGRES_DSN`. | HOW: Truthiness check. | NEXT: Create bounded `asyncpg` pool.
            import asyncpg  # WHY: Lazy import keeps unit tests clean without asyncpg installed. | DOES: Imports `asyncpg`. | HOW: Local import. | NEXT: Create pool.
            pg_pool = await asyncpg.create_pool(dsn=os.environ["POSTGRES_DSN"], min_size=2, max_size=20)  # WHY: Pools 2-20 sockets for streaming CDR inserts. | DOES: Initializes `pg_pool`. | HOW: Awaits `create_pool`. | NEXT: Connect optional Temporal client.
    except Exception as exc:  # WHY: Logs DB connection warning clearly without silently hiding errors. | DOES: Logs Postgres init error. | HOW: `logger.warning`. | NEXT: Continue to Temporal client connect.
        logger.warning("Postgres pool unavailable in Kafka pipeline: %s", exc)  # WHY: Gives operators clear visibility. | DOES: Emits warning log. | HOW: Logger call. | NEXT: Connect Temporal client if `TEMPORAL_ADDRESS` is set.

    try:  # WHY: Connects Temporal client cleanly so insurance intake messages start durable workflows immediately. | DOES: Attempts `Client.connect(...)` when `TEMPORAL_ADDRESS` is configured. | HOW: Lazy-imports `temporalio.client.Client`. | NEXT: Check `TEMPORAL_ADDRESS` env var.
        if os.getenv("TEMPORAL_ADDRESS"):  # WHY: Only connects when Temporal address is configured. | DOES: Checks `TEMPORAL_ADDRESS`. | HOW: Truthiness check. | NEXT: Connect client to `telcosure-prod`.
            from temporalio.client import Client  # WHY: Deferred import keeps Kafka module importable cleanly. | DOES: Imports `Client`. | HOW: Local import. | NEXT: Connect to namespace.
            temporal_client = await Client.connect(os.environ["TEMPORAL_ADDRESS"], namespace=os.getenv("TEMPORAL_NAMESPACE", "telcosure-prod"))  # WHY: Targets configured Temporal cluster & namespace. | DOES: Connects Temporal client. | HOW: Awaits `Client.connect`. | NEXT: Handle connection error gracefully.
    except Exception as exc:  # WHY: Logs Temporal error visibly while still keeping DLQ consumer functional. | DOES: Logs Temporal init error. | HOW: `logger.warning`. | NEXT: Start consumer & producer.
        logger.warning("Temporal client unavailable in Kafka pipeline: %s", exc)  # WHY: Surfaces issue in logs. | DOES: Emits warning log. | HOW: Logger call. | NEXT: Start Kafka consumer & producer.

    await consumer.start()  # WHY: Connects brokers and triggers consumer-group partition assignment. | DOES: Starts `AIOKafkaConsumer`. | HOW: Awaits `.start()`. | NEXT: Start `producer`.
    await producer.start()  # WHY: Connects `AIOKafkaProducer` before reading messages. | DOES: Starts `AIOKafkaProducer`. | HOW: Awaits `.start()`. | NEXT: Enter `try ... finally` message loop dispatching `process_kafka_event`.

    try:  # WHY: Guarantees clean `.stop()` / `.close()` teardown on shutdown. | DOES: Guards main message loop. | HOW: Paired with `finally:`. | NEXT: Stream records via `async for msg in consumer:`.
        async for msg in consumer:  # WHY: Streams Kafka records non-blockingly. | DOES: Yields each `ConsumerRecord`. | HOW: Async iterator. | NEXT: Isolate per-record decode + sink write inside inner `try/except`.
            try:  # WHY: One poison pill must NEVER stall healthy records on the same partition! | DOES: Guards parsing and sink processing of a single `msg`. | HOW: Catches `Exception` -> routes to DLQ. | NEXT: Decode JSON payload and invoke `process_kafka_event`.
                payload = json.loads(msg.value.decode("utf-8"))  # WHY: Validates UTF-8 & JSON format cleanly. | DOES: Parses `msg.value` bytes into Python dict. | HOW: `.decode` -> `json.loads`. | NEXT: Route to Postgres/Druid/Temporal via `process_kafka_event`.
                await process_kafka_event(msg.topic, payload, pg_pool=pg_pool, enriched_producer=producer, temporal_client=temporal_client)  # WHY: Persists CDRs to Postgres + Druid AND launches Temporal workflows for claims! | DOES: Dispatches message to real downstream sinks. | HOW: Awaits `process_kafka_event`. | NEXT: Commit offset ONLY after sink execution succeeded!
                await consumer.commit()  # WHY: At-least-once guarantee ensures crashes replay uncommitted events cleanly. | DOES: Commits Kafka partition offset. | HOW: Awaits `.commit()`. | NEXT: Handle poison pills via `.dlq` topic.
            except Exception as exc:  # WHY: Routes malformed JSON or permanent sink errors to `<topic>.dlq` so consumer keeps moving! | DOES: Logs error, writes untouched bytes to `.dlq`, and commits offset. | HOW: `send_and_wait` before `commit()`. | NEXT: Log error with offset.
                logger.error("Poison message routed to DLQ topic=%s offset=%s err=%s", msg.topic, msg.offset, exc)  # WHY: Alerts SREs with exact topic & offset for forensic replay. | DOES: Logs DLQ event. | HOW: `logger.error`. | NEXT: Publish raw key & value to `{msg.topic}.dlq`.
                await producer.send_and_wait(  # WHY: Ensures poison pill landed safely in DLQ BEFORE committing source offset! | DOES: Publishes untouched `msg.key` & `msg.value` to `{msg.topic}.dlq`. | HOW: Awaits `send_and_wait`. | NEXT: Pass DLQ topic, key, and value.
                    f"{msg.topic}.dlq",  # WHY: Isolates telecom vs insurance DLQs cleanly. | DOES: Formats DLQ topic name. | HOW: f-string. | NEXT: Preserve key & raw payload bytes.
                    key=msg.key,  # WHY: Preserves ordering key for replay tools. | DOES: Passes `msg.key`. | HOW: Keyword arg. | NEXT: Pass raw bytes `msg.value`.
                    value=msg.value,  # WHY: Preserves corrupt payload verbatim. | DOES: Passes `msg.value`. | HOW: Keyword arg. | NEXT: Close `send_and_wait(...)`.
                )  # WHY: Closes `producer.send_and_wait(...)`. | DOES: Confirms DLQ durability. | HOW: Awaited call. | NEXT: Commit source offset now that message is safely quarantined.
                await consumer.commit()  # WHY: Advances past quarantined poison pill without data loss. | DOES: Commits Kafka offset. | HOW: Awaits `.commit()`. | NEXT: Clean up all handles in `finally:`.
    finally:  # WHY: Runs unconditionally on exit/SIGTERM to release consumer group & DB sockets cleanly. | DOES: Stops consumer, producer, and Postgres pool. | HOW: `finally` cleanup block. | NEXT: Stop consumer, producer, and close `pg_pool`.
        await consumer.stop()  # WHY: Triggers immediate consumer-group rebalance. | DOES: Stops `AIOKafkaConsumer`. | HOW: Awaits `.stop()`. | NEXT: Stop producer.
        await producer.stop()  # WHY: Flushes any buffered messages and closes sockets. | DOES: Stops `AIOKafkaProducer`. | HOW: Awaits `.stop()`. | NEXT: Close `pg_pool` if opened.
        if pg_pool is not None:  # WHY: Guards nullable pool teardown. | DOES: Checks `pg_pool is not None`. | HOW: Identity check. | NEXT: Close pool cleanly.
            await pg_pool.close()  # WHY: Returns Postgres pool sockets cleanly on exit. | DOES: Closes `asyncpg.Pool`. | HOW: Awaits `.close()`. | NEXT: Upgrade `fastapi_gateway/app/` next!
