from __future__ import annotations  # WHY: Keeps type annotations lazy cleanly. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import Django `migrations` and `models`.

from django.db import migrations, models  # WHY: Django migrations declaratively describe DDL changes versioned in Git. | DOES: Imports `migrations` operations framework and `models` fields. | HOW: Standard Django migration imports. | NEXT: Declare `Migration(migrations.Migration)`.


class Migration(migrations.Migration):  # WHY: Creates `billing_ledger_entries` table and `idx_ledger_ref_ts` index in Aurora MySQL (`--database=billing_mysql`). | DOES: Defines initial migration for `billing_ledger`. | HOW: Subclasses `migrations.Migration`. | NEXT: Mark `initial = True` with empty `dependencies` and `CreateModel` + `AddIndex` operations.
    initial = True  # WHY: Tells Django this is the root schema migration for `billing_ledger`. | DOES: Marks initial migration. | HOW: Boolean class attribute. | NEXT: Declare `dependencies = []`.
    dependencies = []  # WHY: `BillingLedgerEntry` has no cross-DB foreign keys to Postgres tables. | DOES: Declares zero migration dependencies. | HOW: Empty list. | NEXT: List `operations` creating table and composite index.

    operations = [  # WHY: Ordered list of DDL operations applied by `migrate`. | DOES: Opens migration operations list. | HOW: Evaluated sequentially by SchemaEditor. | NEXT: Create `BillingLedgerEntry` model table.
        migrations.CreateModel(  # WHY: Generates `CREATE TABLE billing_ledger_entries (...)`. | DOES: Creates table matching `apps/billing_ledger/models.py`. | HOW: `migrations.CreateModel`. | NEXT: Specify model name, columns, and table `options`.
            name="BillingLedgerEntry",  # WHY: Matches class name in `models.py`. | DOES: Names model `"BillingLedgerEntry"`. | HOW: String arg. | NEXT: Declare fields list matching `models.py` 1-to-1.
            fields=[  # WHY: Columns must match `models.py` exactly so `makemigrations --check` sees zero drift! | DOES: Opens field tuples list. | HOW: List of `(name, field_instance)` tuples. | NEXT: Add all 9 columns.
                ("ledger_id", models.BigAutoField(primary_key=True, serialize=False)),  # WHY: 64-bit auto-increment PK. | DOES: Adds `ledger_id` PK. | HOW: `BigAutoField`. | NEXT: Add `idempotency_key`.
                ("idempotency_key", models.CharField(max_length=96, unique=True)),  # WHY: Enforces unique payout idempotency key in MySQL. | DOES: Adds unique `idempotency_key`. | HOW: `CharField(unique=True)`. | NEXT: Add `reference_id`.
                ("reference_id", models.CharField(db_index=True, max_length=64)),  # WHY: Indexed claim/invoice correlation column. | DOES: Adds `reference_id`. | HOW: `CharField(db_index=True)`. | NEXT: Add `debit_account`.
                ("debit_account", models.CharField(max_length=32)),  # WHY: Debited GL account code. | DOES: Adds `debit_account`. | HOW: `CharField`. | NEXT: Add `credit_account`.
                ("credit_account", models.CharField(max_length=32)),  # WHY: Credited GL account code. | DOES: Adds `credit_account`. | HOW: `CharField`. | NEXT: Add `amount_cents`.
                ("amount_cents", models.BigIntegerField()),  # WHY: Exact 64-bit integer cents column. | DOES: Adds `amount_cents`. | HOW: `BigIntegerField`. | NEXT: Add `currency`.
                ("currency", models.CharField(default="USD", max_length=3)),  # WHY: ISO currency code defaulting to `"USD"`. | DOES: Adds `currency`. | HOW: `CharField`. | NEXT: Add `domain`.
                ("domain", models.CharField(max_length=24)),  # WHY: Financial product line domain tag. | DOES: Adds `domain`. | HOW: `CharField`. | NEXT: Add `created_at`.
                ("created_at", models.DateTimeField(auto_now_add=True)),  # WHY: Auto-stamped UTC insertion timestamp. | DOES: Adds `created_at`. | HOW: `DateTimeField(auto_now_add=True)`. | NEXT: Close `fields` list.
            ],  # WHY: Closes `fields` list. | DOES: Finishes column definitions. | HOW: Ends list literal. | NEXT: Match `Meta.db_table` inside `options`.
            options={  # WHY: Preserves explicit `db_table` option from `models.py`. | DOES: Sets `db_table = "billing_ledger_entries"`. | HOW: Dict literal. | NEXT: Close `CreateModel`.
                "db_table": "billing_ledger_entries",  # WHY: Matches SQL schema and `models.py`. | DOES: Sets MySQL table name. | HOW: Key-value pair. | NEXT: Close `options`.
            },  # WHY: Closes `options`. | DOES: Ends model options. | HOW: Ends dict literal. | NEXT: Add `idx_ledger_ref_ts` index operation.
        ),  # WHY: Closes `CreateModel`. | DOES: Completes table DDL operation. | HOW: Ends operation call. | NEXT: Create composite index `(reference_id, created_at)`.
        migrations.AddIndex(  # WHY: Creates `idx_ledger_ref_ts` matching `BillingLedgerEntry.Meta.indexes`. | DOES: Adds composite index migration step. | HOW: `migrations.AddIndex`. | NEXT: Specify `model_name` and `index`.
            model_name="billingledgerentry",  # WHY: Lowercased model name targeted by `AddIndex`. | DOES: Targets `BillingLedgerEntry`. | HOW: String arg. | NEXT: Pass `models.Index(...)`.
            index=models.Index(fields=["reference_id", "created_at"], name="idx_ledger_ref_ts"),  # WHY: Matches `models.py` index definition identically. | DOES: Emits `CREATE INDEX idx_ledger_ref_ts`. | HOW: `models.Index`. | NEXT: Close `AddIndex` and `operations`.
        ),  # WHY: Closes `AddIndex`. | DOES: Completes index step. | HOW: Ends operation call. | NEXT: Complete `apps/telecom/` and `apps/insurance/` packages next.
    ]  # WHY: Closes `operations`. | DOES: Completes `billing_ledger/migrations/0001_initial.py`. | HOW: Ends list literal. | NEXT: Build `apps/telecom/` package files.
