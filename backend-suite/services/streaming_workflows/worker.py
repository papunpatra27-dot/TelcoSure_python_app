"""
Temporal.io Worker Entrypoint: Executes durable ClaimAdjudicationWorkflow, NetworkSLARemediationWorkflow,
and all Postgres/MySQL/AI/Webhook activities.
"""  # WHY: Explains this worker hosts both Insurance Saga and Telecom SLA workflows plus all real I/O activities. | DOES: Connects to Temporal Server and polls `"telcosure-claims-tq"`. | HOW: Registers workflows and activities cleanly on `temporalio.worker.Worker`. | NEXT: Enable postponed annotations and import asyncio, logging, os, signal, Client, Worker, and workflows/activities.
from __future__ import annotations  # WHY: Defers annotation evaluation at import time. | DOES: Keeps type hints lazy. | HOW: PEP 563 compiler directive; must come first. | NEXT: Import `asyncio`, `logging`, and `os`.

import asyncio  # WHY: Temporal's Python SDK Client & Worker are natively `asyncio`-based. | DOES: Imports stdlib `asyncio`. | HOW: Used by `asyncio.run(main())`. | NEXT: Import `logging` so worker lifecycle banners appear in container stdout.
import logging  # WHY: Kubernetes stdout logging needs configured root level (`INFO`) to capture worker registration messages. | DOES: Imports stdlib `logging`. | HOW: Configures `basicConfig` and logs startup. | NEXT: Import `os` to read `TEMPORAL_ADDRESS` and `TEMPORAL_TASK_QUEUE`.
import os  # WHY: Temporal server host & namespace differ across Docker Compose and AWS EKS. | DOES: Imports stdlib `os`. | HOW: Exposes `os.getenv`. | NEXT: Import Temporal `Client` and `Worker`.

from temporalio.client import Client  # WHY: `Client.connect(...)` establishes gRPC connection to Temporal Server namespace. | DOES: Imports Temporal async `Client`. | HOW: Manages gRPC channel to Temporal frontend (`:7233`). | NEXT: Import `Worker`.
from temporalio.worker import Worker  # WHY: `Worker` long-polls the task queue and executes workflow/activity tasks concurrently. | DOES: Imports Temporal `Worker`. | HOW: Runs workflows + activities. | NEXT: Import all workflows and activities from `temporal_workflows.py`.

from temporal_workflows import (  # WHY: Temporal workers ONLY run workflows & activities registered explicitly in these lists! | DOES: Opens multi-line import from `temporal_workflows`. | HOW: Relative import on worker `PYTHONPATH`. | NEXT: Import both workflow classes and all 6 activities.
    ClaimAdjudicationWorkflow,  # WHY: Durable Claim Adjudication Saga workflow. | DOES: Imports claim workflow class. | HOW: Named import. | NEXT: Import `NetworkSLARemediationWorkflow`.
    NetworkSLARemediationWorkflow,  # WHY: Automated 5G tower SLA remediation workflow. | DOES: Imports SLA workflow class. | HOW: Named import. | NEXT: Import `notify_noc_pager`.
    notify_noc_pager,  # WHY: NOC alerting webhook/log activity. | DOES: Imports activity function. | HOW: Named import. | NEXT: Import `quarantine_degraded_tower`.
    quarantine_degraded_tower,  # WHY: Postgres tower status remediation activity. | DOES: Imports activity function. | HOW: Named import. | NEXT: Import `release_claim_reserve`.
    release_claim_reserve,  # WHY: Saga compensating undo activity releasing claim reserves. | DOES: Imports compensation activity function. | HOW: Named import. | NEXT: Import `reserve_claim_funds`.
    reserve_claim_funds,  # WHY: Step 1 Postgres active-policy verification + reserve lock activity. | DOES: Imports reservation activity. | HOW: Named import. | NEXT: Import `run_ai_fraud_triage`.
    run_ai_fraud_triage,  # WHY: Step 2 AI RAG + deterministic rule scoring activity. | DOES: Imports AI triage activity. | HOW: Named import. | NEXT: Import `settle_mysql_ledger`.
    settle_mysql_ledger,  # WHY: Step 3 idempotent MySQL ledger payout + Postgres settlement activity. | DOES: Imports settlement activity. | HOW: Named import. | NEXT: Close import and configure logging.
)  # WHY: Closes `from temporal_workflows import (...)`. | DOES: Completes workflow & activity imports. | HOW: Ends multi-line import. | NEXT: Set `INFO` logging level.

logging.basicConfig(level=logging.INFO)  # WHY: Python's default `WARNING` hides worker registration banners in pod logs. | DOES: Sets root log level to `INFO`. | HOW: Calls `logging.basicConfig`. | NEXT: Define async `main()` entrypoint.


async def main() -> None:  # WHY: Connects to Temporal namespace and starts long-polling worker loop cleanly. | DOES: Creates `Worker` bound to configured namespace & task queue and awaits `.run()`. | HOW: Reads `TEMPORAL_ADDRESS`, `TEMPORAL_NAMESPACE`, and `TEMPORAL_TASK_QUEUE`. | NEXT: Read Temporal target address, namespace, and queue name from env.
    target = os.getenv("TEMPORAL_ADDRESS", "temporal:7233")  # WHY: Avoids hardcoding cluster addresses across local/Docker/EKS. | DOES: Reads `TEMPORAL_ADDRESS`. | HOW: `os.getenv`. | NEXT: Read Temporal namespace.
    namespace = os.getenv("TEMPORAL_NAMESPACE", "telcosure-prod")  # WHY: Isolates production workflows from staging/dev histories. | DOES: Reads `TEMPORAL_NAMESPACE`. | HOW: `os.getenv`. | NEXT: Read task queue name.
    task_queue = os.getenv("TEMPORAL_TASK_QUEUE", "telcosure-claims-tq")  # WHY: Shared queue polled by worker pods horizontally. | DOES: Reads `TEMPORAL_TASK_QUEUE`. | HOW: `os.getenv`. | NEXT: Connect Temporal gRPC client.
    client = await Client.connect(target, namespace=namespace)  # WHY: Opens multiplexed gRPC connection to Temporal Server. | DOES: Connects `Client` to namespace. | HOW: Awaits `Client.connect`. | NEXT: Build `Worker` registering both workflows and all 6 activities.
    worker = Worker(  # WHY: Launches concurrent workflow + activity worker loop scaling horizontally across pods. | DOES: Instantiates Temporal `Worker`. | HOW: Registers workflows, activities, and concurrency cap. | NEXT: Pass client, task_queue, workflows, activities, and `max_concurrent_activities=64`.
        client,  # WHY: Connected Temporal client. | DOES: Supplies `client` positional arg. | HOW: `Client` instance. | NEXT: Pass `task_queue`.
        task_queue=task_queue,  # WHY: Matches `kafka_pipeline.py` and `grpc_server.py` workflow callers! | DOES: Sets polled queue name. | HOW: Keyword arg. | NEXT: Register both workflow classes.
        workflows=[ClaimAdjudicationWorkflow, NetworkSLARemediationWorkflow],  # WHY: Registers both Insurance and Telecom SLA workflows on the worker! | DOES: Registers workflow classes list. | HOW: List of 2 `@workflow.defn` classes. | NEXT: Register all 6 real Postgres/MySQL/AI/Webhook activities.
        activities=[  # WHY: Every activity invoked by either workflow must be registered here. | DOES: Opens activity allowlist. | HOW: List of `@activity.defn` functions. | NEXT: List all 6 activity callables.
            reserve_claim_funds,  # WHY: Postgres claim reserve hold. | DOES: Registers `reserve_claim_funds`. | HOW: Function ref. | NEXT: Register `release_claim_reserve`.
            release_claim_reserve,  # WHY: Postgres Saga compensation undo. | DOES: Registers `release_claim_reserve`. | HOW: Function ref. | NEXT: Register `run_ai_fraud_triage`.
            run_ai_fraud_triage,  # WHY: AI RAG + deterministic scoring. | DOES: Registers `run_ai_fraud_triage`. | HOW: Function ref. | NEXT: Register `settle_mysql_ledger`.
            settle_mysql_ledger,  # WHY: MySQL double-entry + Postgres settled. | DOES: Registers `settle_mysql_ledger`. | HOW: Function ref. | NEXT: Register `quarantine_degraded_tower`.
            quarantine_degraded_tower,  # WHY: Postgres cell tower status update. | DOES: Registers `quarantine_degraded_tower`. | HOW: Function ref. | NEXT: Register `notify_noc_pager`.
            notify_noc_pager,  # WHY: NOC webhook/log alert dispatch. | DOES: Registers `notify_noc_pager`. | HOW: Function ref. | NEXT: Close `activities` list and cap concurrency at 64.
        ],  # WHY: Closes `activities` list. | DOES: Completes activity registry. | HOW: Ends list literal. | NEXT: Set `max_concurrent_activities=64`.
        max_concurrent_activities=64,  # WHY: Prevents unbounded Postgres/MySQL/AI connection fan-out per pod. | DOES: Caps concurrent in-flight activities to 64. | HOW: Worker semaphore config. | NEXT: Close `Worker(...)`.
    )  # WHY: Closes `Worker(...)`. | DOES: Stores configured worker handle. | HOW: Ends constructor. | NEXT: Log startup banner and run worker loop until SIGTERM.
    logging.info("Temporal worker connected to %s namespace=%s queue=%s", target, namespace, task_queue)  # WHY: Confirms worker readiness in container logs. | DOES: Logs target, namespace, and queue. | HOW: `logging.info`. | NEXT: Start blocking worker poll loop.
    await worker.run()  # WHY: Keeps worker running until terminated cleanly. | DOES: Executes poll loop. | HOW: Awaits `worker.run()`. | NEXT: Guard CLI startup with `__name__ == "__main__"`.


if __name__ == "__main__":  # WHY: Safe import in tests without connecting to Temporal Server. | DOES: Executes `main()` only when run as script. | HOW: Standard entrypoint guard. | NEXT: Run `main()` via `asyncio.run`.
    asyncio.run(main())  # WHY: Runs async worker loop cleanly. | DOES: Starts event loop and awaits `main()`. | HOW: `asyncio.run(...)`. | NEXT: Upgrade `kafka_pipeline.py` next to wire Kafka events to Postgres, Druid, and Temporal!
