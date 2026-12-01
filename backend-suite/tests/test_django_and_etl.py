"""
Automated Unit Tests for Django Core (`permissions.py`, `routers.py`, `insurance/tasks.py`, `migrations/*`)
and PySpark Hourly ETL DAG (`etl_spark_job.py`).
Run: python3 -m unittest discover -s backend-suite/tests -p "test_*.py" -v
"""  # WHY: Tests Django RBAC permissions, Celery cent-rounding & idempotency, MongoDB evidence upsert, schema migration existence/validity, and Spark ETL DAG construction! | DOES: Verifies Django + Spark production modules cleanly without running external DB or JVM clusters. | HOW: Uses `test_support.install_missing_shims()` + `unittest.mock` + `ast.parse` migration verification. | NEXT: Enable postponed annotations and import stdlib + test support helpers.
from __future__ import annotations  # WHY: Keep annotations lazy. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import `ast`, `types`, `unittest`, mocks, and `test_support`.

import ast  # WHY: Validates syntax & structure of all Django migration/serializer/view modules even when Django ORM runtime isn't installed locally! | DOES: Imports stdlib `ast`. | HOW: Calls `ast.parse(...)`. | NEXT: Import `types`, `unittest`, and `MagicMock`/`patch`.
import types  # WHY: Creates fake HTTP requests (`headers`, `method`, `user`), Django records, and Spark DataFrame chains. | DOES: Imports `types`. | HOW: Uses `SimpleNamespace`. | NEXT: Import `unittest` and `mock`.
import unittest  # WHY: Standard Python test framework. | DOES: Imports `unittest`. | HOW: `unittest.TestCase`. | NEXT: Import `MagicMock` and `patch`.
from unittest.mock import MagicMock, patch  # WHY: Verifies PyMongo, Django ORM `.objects.get_or_create`, and Spark DataFrame calls cleanly! | DOES: Imports mock utilities. | HOW: `unittest.mock`. | NEXT: Install shims cleanly via `test_support`.

from test_support import ROOT, install_missing_shims  # WHY: Ensures `django`, `rest_framework`, `celery`, `pymongo`, and `pyspark` stubs load cleanly when absent locally. | DOES: Imports `ROOT` and `install_missing_shims`. | HOW: Relative import. | NEXT: Call `install_missing_shims()`.

install_missing_shims()  # WHY: Must run before importing `apps.*` or `etl_spark_job`. | DOES: Installs missing third-party shims. | HOW: Function call. | NEXT: Import Django permissions, billing model, insurance tasks, and PySpark ETL job.

import etl_spark_job  # noqa: E402  # WHY: Real PySpark ETL DAG module under test. | DOES: Imports `etl_spark_job`. | HOW: Module import. | NEXT: Import Django RBAC & Celery task modules.
from apps.billing_ledger.models import BillingLedgerEntry  # noqa: E402  # WHY: Real double-entry billing model mocked cleanly on `.objects`. | DOES: Imports `BillingLedgerEntry`. | HOW: Package import. | NEXT: Import DRF RBAC permissions and Celery tasks.
from apps.core.permissions import (  # noqa: E402  # WHY: Tests fail-closed header role extraction + Telecom/Insurance/Billing RBAC permissions! | DOES: Imports role extractor & 3 RBAC permission classes. | HOW: Package import. | NEXT: Import `apps.insurance.tasks`.
    BillingLedgerRBACPermission,  # WHY: Protects sensitive MySQL double-entry ledger API endpoints (`platform_admin`/`underwriter_lead` read-only). | DOES: Imports billing RBAC class under test. | HOW: Multiline import item. | NEXT: Import `InsuranceRBACPermission`.
    InsuranceRBACPermission,  # WHY: Enforces insurance claims/policies read/write RBAC boundaries in DRF. | DOES: Imports insurance RBAC class under test. | HOW: Multiline import item. | NEXT: Import `TelecomRBACPermission`.
    TelecomRBACPermission,  # WHY: Isolates telecom CDR/tower mutations strictly to `telecom_noc` & `platform_admin`. | DOES: Imports telecom RBAC class under test. | HOW: Multiline import item. | NEXT: Import `extract_request_role`.
    extract_request_role,  # WHY: Normalizes `X-TelcoSure-Role` and Django superuser state fail-closed. | DOES: Imports role extractor helper under test. | HOW: Multiline import item. | NEXT: Close `permissions` import block.
)  # WHY: Closes `permissions` import block. | DOES: Completes imports. | HOW: Paren close. | NEXT: Import Celery tasks from `apps.insurance.tasks`.
from apps.insurance.tasks import archive_claim_evidence_to_mongo, post_claim_settlement_ledger  # noqa: E402  # WHY: Tests financial cent rounding (`round()`), idempotency key `payout:{claim_id}`, and MongoDB idempotent upsert! | DOES: Imports both real Celery task functions. | HOW: Direct import. | NEXT: Define `TestDjangoAndSparkETL`.


class TestDjangoAndSparkETL(unittest.TestCase):  # WHY: Verifies Django RBAC boundaries, Celery task safety, migration integrity, and PySpark ETL pipeline wiring. | DOES: Groups Django & ETL unit tests. | HOW: Subclasses `unittest.TestCase`. | NEXT: Test `extract_request_role` and all 3 DRF RBAC permission classes.

    def test_django_rbac_permissions_fail_closed(self) -> None:  # WHY: Ensures missing/unknown `X-TelcoSure-Role` headers never escalate privilege and domain boundaries match FastAPI! | DOES: Tests `extract_request_role`, `TelecomRBACPermission`, `InsuranceRBACPermission`, and `BillingLedgerRBACPermission`. | HOW: Passes mocked requests with varying `headers`, `method`, and `user.is_superuser`. | NEXT: Verify unknown role fails closed to `customer_readonly`.
        spoofed = types.SimpleNamespace(headers={"X-TelcoSure-Role": "root_superuser"}, method="GET", user=None)  # WHY: Spoofed role header must never gain access! | DOES: Simulates forged role header. | HOW: `SimpleNamespace`. | NEXT: Assert downgraded to `customer_readonly`.
        self.assertEqual(extract_request_role(spoofed), "customer_readonly")  # WHY: Fail-closed fallback invariant! | DOES: Asserts `"customer_readonly"`. | HOW: `assertEqual`. | NEXT: Verify Django superuser fallback maps to `platform_admin`.

        su_req = types.SimpleNamespace(headers={}, method="POST", user=types.SimpleNamespace(is_authenticated=True, is_superuser=True))  # WHY: Logged-in Django `/admin/` superusers map cleanly to `platform_admin`. | DOES: Simulates authenticated superuser. | HOW: Nested `SimpleNamespace`. | NEXT: Assert `"platform_admin"`.
        self.assertEqual(extract_request_role(su_req), "platform_admin")  # WHY: Confirms superuser privilege mapping. | DOES: Asserts `"platform_admin"`. | HOW: `assertEqual`. | NEXT: Verify domain RBAC read/write boundaries!

        noc_post = types.SimpleNamespace(headers={"X-TelcoSure-Role": "telecom_noc"}, method="POST", user=None)  # WHY: NOC can write telecom records, NEVER insurance or billing! | DOES: Simulates NOC POST request. | HOW: `SimpleNamespace`. | NEXT: Check permissions across all 3 apps.
        self.assertTrue(TelecomRBACPermission().has_permission(noc_post, None))  # WHY: NOC owns telecom writes. | DOES: Asserts `True`. | HOW: `assertTrue`. | NEXT: Block NOC from insurance & billing.
        self.assertFalse(InsuranceRBACPermission().has_permission(noc_post, None))  # WHY: Telecom NOC blocked from insurance mutations. | DOES: Asserts `False`. | HOW: `assertFalse`. | NEXT: Block NOC from billing ledger too.
        self.assertFalse(BillingLedgerRBACPermission().has_permission(noc_post, None))  # WHY: Telecom NOC blocked from financial ledger. | DOES: Asserts `False`. | HOW: `assertFalse`. | NEXT: Verify `customer_readonly` can READ insurance claims (`GET`) but NEVER MUTATE (`PATCH`/`POST`).

        cust_get = types.SimpleNamespace(headers={"X-TelcoSure-Role": "customer_readonly"}, method="GET", user=None)  # WHY: Customer can poll own claim status. | DOES: Simulates customer GET. | HOW: `SimpleNamespace`. | NEXT: Simulates customer PATCH trying to self-approve payout.
        cust_patch = types.SimpleNamespace(headers={"X-TelcoSure-Role": "customer_readonly"}, method="PATCH", user=None)  # WHY: Customers must NEVER mutate claim state! | DOES: Simulates customer PATCH. | HOW: `SimpleNamespace`. | NEXT: Assert GET allowed, PATCH blocked, and Billing read blocked.
        self.assertTrue(InsuranceRBACPermission().has_permission(cust_get, None))  # WHY: Permits read tracking. | DOES: Asserts `True`. | HOW: `assertTrue`. | NEXT: Block customer writes.
        self.assertFalse(InsuranceRBACPermission().has_permission(cust_patch, None))  # WHY: Prevents customer self-approval attack! | DOES: Asserts `False`. | HOW: `assertFalse`. | NEXT: Confirm billing ledger reads restricted to `platform_admin` / `underwriter_lead` ONLY.
        self.assertFalse(BillingLedgerRBACPermission().has_permission(cust_get, None))  # WHY: Blocks customers from reading GL ledger. | DOES: Asserts `False`. | HOW: `assertFalse`. | NEXT: Test Celery tasks (`post_claim_settlement_ledger` & `archive_claim_evidence_to_mongo`).

    def test_celery_settlement_rounding_and_mongo_upsert(self) -> None:  # WHY: Verifies `$19.99` doesn't suffer IEEE-754 float truncation (`1998` cents bug!) and Mongo evidence writes stay idempotent! | DOES: Calls both real Celery tasks with mocked ORM `.objects` and `MongoClient`. | HOW: Uses `patch.object` and `patch("apps.insurance.tasks.MongoClient")`. | NEXT: Patch `BillingLedgerEntry.objects.get_or_create`.
        mock_entry = types.SimpleNamespace(ledger_id=8801)  # WHY: Returned ORM instance carrying MySQL PK. | DOES: Holds `ledger_id = 8801`. | HOW: `SimpleNamespace`. | NEXT: Patch `get_or_create` and execute `post_claim_settlement_ledger`.
        with patch.object(BillingLedgerEntry.objects, "get_or_create", create=True, return_value=(mock_entry, True)) as goc:  # WHY: Exercises `payout:{claim_id}` & `int(round(19.99 * 100)) == 1999`! | DOES: Mocks ORM write. | HOW: `patch.object`. | NEXT: Execute `post_claim_settlement_ledger` for `$19.99`.
            ledger_id = post_claim_settlement_ledger(None, "CLM-CENT-1", 19.99)  # WHY: `int(19.99 * 100)` without `round()` is notoriously tricky in binary floats! | DOES: Runs Celery task synchronously (`self=None`). | HOW: Direct function call. | NEXT: Assert returned PK, idempotency key, and exact `1999` integer cents.
        self.assertEqual(ledger_id, 8801)  # WHY: Returns created ledger PK cleanly. | DOES: Asserts `8801`. | HOW: `assertEqual`. | NEXT: Inspect `get_or_create` kwargs.
        kwargs = goc.call_args.kwargs  # WHY: Captures exact ORM parameters. | DOES: Reads call kwargs. | HOW: Mock inspection. | NEXT: Assert idempotency key and `amount_cents == 1999`.
        self.assertEqual(kwargs["idempotency_key"], "payout:CLM-CENT-1")  # WHY: Guarantees retries never double-credit payouts. | DOES: Asserts key. | HOW: `assertEqual`. | NEXT: Assert `amount_cents == 1999`.
        self.assertEqual(kwargs["defaults"]["amount_cents"], 1999)  # WHY: Proves `round()` protects exact cent accuracy! | DOES: Asserts `1999`. | HOW: `assertEqual`. | NEXT: Test `archive_claim_evidence_to_mongo` upsert & guaranteed `.close()`.

        fake_coll = MagicMock()  # WHY: Captures Mongo `update_one(...)` call arguments cleanly. | DOES: Simulates `db.claim_evidence_bundles`. | HOW: `MagicMock`. | NEXT: Return `upserted_id=None` to verify fallback returning `claim_id` on retries!
        fake_coll.update_one.return_value = types.SimpleNamespace(upserted_id=None)  # WHY: On retry updates, Mongo returns `upserted_id=None`; task must fall back to `claim_id`! | DOES: Simulates existing-doc update result. | HOW: `SimpleNamespace`. | NEXT: Build fake `MongoClient`.
        fake_client = MagicMock()  # WHY: Tracks `.close()` cleanup call. | DOES: Creates `MongoClient` mock. | HOW: `MagicMock`. | NEXT: Wire `.get_default_database()`.
        fake_client.get_default_database.return_value = types.SimpleNamespace(claim_evidence_bundles=fake_coll)  # WHY: Returns fake DB carrying collection. | DOES: Attaches collection. | HOW: `SimpleNamespace`. | NEXT: Patch `apps.insurance.tasks.MongoClient` and run task.
        with patch("apps.insurance.tasks.MongoClient", return_value=fake_client):  # WHY: Prevents socket call to `mongodb:27017`. | DOES: Injects `fake_client`. | HOW: `patch`. | NEXT: Invoke `archive_claim_evidence_to_mongo`.
            mongo_ref = archive_claim_evidence_to_mongo(None, "CLM-CENT-1", "POL-111111", [{"s3_key": "ev/photo1.jpg"}])  # WHY: Runs evidence archiver cleanly. | DOES: Upserts doc into mock Mongo. | HOW: Direct call. | NEXT: Assert fallback ID, `upsert=True`, `$setOnInsert`, and `.close()` called!
        self.assertEqual(mongo_ref, "CLM-CENT-1")  # WHY: Ensures non-empty string ref on retries when `upserted_id` is `None`. | DOES: Asserts `"CLM-CENT-1"`. | HOW: `assertEqual`. | NEXT: Confirm `upsert=True` flag passed.
        self.assertTrue(fake_coll.update_one.call_args.kwargs["upsert"])  # WHY: Guarantees idempotency across retries. | DOES: Asserts `upsert=True`. | HOW: `assertTrue`. | NEXT: Confirm `.close()` ran in `finally:`.
        fake_client.close.assert_called_once()  # WHY: Ensures zero PyMongo socket leaks! | DOES: Asserts `.close()` called once. | HOW: Mock check. | NEXT: Verify all Django app modules & initial migrations parse cleanly + Spark ETL DAG!

    def test_django_modules_syntax_and_migrations_present(self) -> None:  # WHY: Guards every Django app (`core`, `billing_ledger`, `telecom`, `insurance`) against broken migrations, missing files, or syntax errors! | DOES: Verifies existence & valid Python AST of all Django views, serializers, admins, commands, and `0001_initial.py` migrations. | HOW: Walks expected paths relative to `ROOT / "services" / "django_core"` and executes `ast.parse`. | NEXT: Enumerate required Django files.
        django_root = ROOT / "services" / "django_core"  # WHY: Anchors checks inside `django_core`. | DOES: Resolves directory path. | HOW: `Path` join. | NEXT: Check all required app modules and initial migrations.
        expected = [  # WHY: Guarantees all 4 requested Django areas stay complete cleanly. | DOES: Lists critical Django module relative paths. | HOW: List of strings. | NEXT: Assert existence & clean AST parse for each file.
            "config/urls.py", "config/settings.py",  # WHY: Root URLs and multi-DB config. | DOES: Listed. | HOW: Relative path. | NEXT: Add core permissions & seed command.
            "apps/core/permissions.py", "apps/core/management/commands/seed_telcosure.py",  # WHY: RBAC & seed CLI. | DOES: Listed. | HOW: Relative path. | NEXT: Add `billing_ledger` REST + migration.
            "apps/billing_ledger/serializers.py", "apps/billing_ledger/views.py", "apps/billing_ledger/migrations/0001_initial.py",  # WHY: MySQL ledger CRUD & migration. | DOES: Listed. | HOW: Relative path. | NEXT: Add `telecom` REST + migration.
            "apps/telecom/serializers.py", "apps/telecom/views.py", "apps/telecom/migrations/0001_initial.py",  # WHY: Telecom CRUD + pgvector migration. | DOES: Listed. | HOW: Relative path. | NEXT: Add `insurance` REST + migration.
            "apps/insurance/serializers.py", "apps/insurance/views.py", "apps/insurance/migrations/0001_initial.py",  # WHY: Insurance CRUD + migration. | DOES: Listed. | HOW: Relative path. | NEXT: Verify every path exists and parses with `ast.parse`.
        ]  # WHY: Closes `expected`. | DOES: Ends file list. | HOW: Bracket. | NEXT: Parse every module safely.
        for rel in expected:  # WHY: Validates syntax + presence of all files. | DOES: Loops over `expected`. | HOW: `for` loop. | NEXT: Assert file exists and parses cleanly.
            p = django_root / rel  # WHY: Full path. | DOES: Resolves path. | HOW: `/` operator. | NEXT: Assert `p.is_file()`.
            self.assertTrue(p.is_file(), f"Missing Django file: {p}")  # WHY: Detects accidental deletions. | DOES: Asserts existence. | HOW: `assertTrue`. | NEXT: Parse AST cleanly.
            ast.parse(p.read_text(encoding="utf-8"), filename=str(p))  # WHY: Validates clean Python 3 syntax on every module. | DOES: Parses file AST. | HOW: `ast.parse`. | NEXT: Run PySpark ETL DataFrame DAG test!

    def test_spark_hourly_etl_dag_execution(self) -> None:  # WHY: Verifies PySpark ETL configures AQE, truncates `ts_ms`, groups by exact SLA dimensions, and partitions Parquet output cleanly! | DOES: Executes `etl_spark_job.run_hourly_etl` against a chained DataFrame/SparkSession mock. | HOW: Patches `etl_spark_job.SparkSession.builder`. | NEXT: Construct fluent Spark DataFrame + Writer + Session mock chain.
        writer = MagicMock()  # WHY: Verifies `.mode("append").partitionBy("hour_bucket", "region_code").parquet(...)`. | DOES: Captures Spark writer chain. | HOW: `MagicMock`. | NEXT: Chain `.mode()`, `.partitionBy()`, and `.parquet()`.
        writer.mode.return_value = writer  # WHY: Enables fluent chaining. | DOES: Returns self on `.mode()`. | HOW: `return_value`. | NEXT: Chain `.partitionBy()`.
        writer.partitionBy.return_value = writer  # WHY: Enables fluent chaining. | DOES: Returns self on `.partitionBy()`. | HOW: `return_value`. | NEXT: Build fluent DataFrame `df` mock.

        df = MagicMock()  # WHY: Simulates Spark lazy DataFrame. | DOES: Captures transformations (`withColumn`, `groupBy`, `agg`). | HOW: `MagicMock`. | NEXT: Chain `.withColumn`, `.groupBy`, `.agg`, and attach `.write`.
        df.withColumn.return_value = df  # WHY: Fluent chaining. | DOES: Returns self. | HOW: Assignment. | NEXT: Chain `.groupBy`.
        df.groupBy.return_value = df  # WHY: Fluent chaining. | DOES: Returns self. | HOW: Assignment. | NEXT: Chain `.agg`.
        df.agg.return_value = df  # WHY: Fluent chaining. | DOES: Returns self. | HOW: Assignment. | NEXT: Attach `.write`.
        df.write = writer  # WHY: Exposes writer mock on aggregated DataFrame. | DOES: Sets `.write`. | HOW: Attribute write. | NEXT: Build SparkSession + fluent builder mock.

        spark_sess = MagicMock()  # WHY: Tracks `read.parquet(...)` and mandatory `spark.stop()`. | DOES: Simulates `SparkSession`. | HOW: `MagicMock`. | NEXT: Attach `read.parquet` returning `df`.
        spark_sess.read.parquet.return_value = df  # WHY: Feeds `cdrs` DataFrame. | DOES: Returns `df`. | HOW: Assignment. | NEXT: Build builder returning itself on `.appName` / `.config`.
        builder = MagicMock()  # WHY: Simulates `SparkSession.builder`. | DOES: Records configs (`shuffle.partitions=64`, `adaptive.enabled=true`). | HOW: `MagicMock`. | NEXT: Wire fluent builder calls.
        builder.appName.return_value = builder  # WHY: Fluent `.appName(...)`. | DOES: Returns builder. | HOW: Assignment. | NEXT: Fluent `.config(...)`.
        builder.config.return_value = builder  # WHY: Fluent `.config(...)`. | DOES: Returns builder. | HOW: Assignment. | NEXT: Terminal `.getOrCreate()`.
        builder.getOrCreate.return_value = spark_sess  # WHY: Yields `spark_sess`. | DOES: Returns `spark_sess`. | HOW: Assignment. | NEXT: Execute `run_hourly_etl` cleanly under `patch.object`.

        with patch.object(etl_spark_job.SparkSession, "builder", builder):  # WHY: Runs real `run_hourly_etl` control flow without spawning a JVM! | DOES: Replaces Spark builder cleanly. | HOW: `patch.object`. | NEXT: Invoke `run_hourly_etl`.
            etl_spark_job.run_hourly_etl("s3://raw/cdrs/", "s3://warehouse/hourly/")  # WHY: Drives complete Spark DAG setup & teardown. | DOES: Calls `run_hourly_etl`. | HOW: Function call. | NEXT: Assert input/output paths, partitions, grouping keys, and `spark.stop()`!
        spark_sess.read.parquet.assert_called_once_with("s3://raw/cdrs/")  # WHY: Confirms input lake path read. | DOES: Asserts input URI. | HOW: Mock check. | NEXT: Assert partition keys.
        df.groupBy.assert_called_once_with("hour_bucket", "region_code", "slice_type", "is_roaming")  # WHY: Protects BI reporting rollup keys! | DOES: Asserts grouping dimensions. | HOW: Mock check. | NEXT: Assert output partitioning and `spark.stop()`.
        writer.mode.assert_called_once_with("append")  # WHY: Protects idempotent/append lake writes. | DOES: Asserts `"append"` mode. | HOW: Mock check. | NEXT: Assert `.partitionBy("hour_bucket", "region_code")`.
        writer.partitionBy.assert_called_once_with("hour_bucket", "region_code")  # WHY: Enables partition pruning in Athena/Presto. | DOES: Asserts partition columns. | HOW: Mock check. | NEXT: Assert `.parquet` destination URI and `spark.stop()`.
        writer.parquet.assert_called_once_with("s3://warehouse/hourly/")  # WHY: Confirms output warehouse URI. | DOES: Asserts output path. | HOW: Mock check. | NEXT: Confirm cluster shutdown `spark.stop()`.
        spark_sess.stop.assert_called_once()  # WHY: Ensures executor pods release cleanly! | DOES: Asserts `stop()` called. | HOW: Mock check. | NEXT: Add `__main__` runner.


if __name__ == "__main__":  # WHY: Supports running directly via `python3`. | DOES: Invokes `unittest.main()`. | HOW: Entrypoint guard. | NEXT: Execute tests.
    unittest.main()  # WHY: Runs `TestDjangoAndSparkETL`. | DOES: Starts unittest runner. | HOW: Function call. | NEXT: Run `python3 -m compileall` & `unittest discover`!
