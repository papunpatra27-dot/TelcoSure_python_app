from __future__ import annotations  # WHY: Keep annotations lazy cleanly. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import Django `migrations`, `models`, and `deletion`.

from django.db import migrations, models  # WHY: Declarative DDL migration operations and fields. | DOES: Imports `migrations` and `models`. | HOW: Standard Django migration imports. | NEXT: Import `django.db.models.deletion`.
import django.db.models.deletion  # WHY: Preserves `on_delete=PROTECT` on `InsuranceClaim.policy`. | DOES: Imports `deletion` module. | HOW: Standard Django import. | NEXT: Define `Migration` creating `insurance_policies` and `insurance_claims` + composite indexes.


class Migration(migrations.Migration):  # WHY: Creates `insurance_policies` and `insurance_claims` in PostgreSQL `"default"`. | DOES: Defines initial migration for `apps.insurance`. | HOW: Subclasses `migrations.Migration`. | NEXT: Mark `initial = True`, empty `dependencies`, and ordered `operations`.
    initial = True  # WHY: Root schema migration for `apps.insurance`. | DOES: Marks initial migration. | HOW: Boolean attribute. | NEXT: Declare `dependencies = []`.
    dependencies = []  # WHY: `InsurancePolicy` uses string `subscriber_id` rather than cross-app FK, keeping dependencies clean and zero-cycle. | DOES: Sets empty dependencies list. | HOW: Empty list. | NEXT: Add `CreateModel` and `AddIndex` operations.

    operations = [  # WHY: `InsurancePolicy` must exist before `InsuranceClaim` adds FK referencing it! | DOES: Opens migration operations list. | HOW: Applied in exact order. | NEXT: Create `InsurancePolicy` model table.
        migrations.CreateModel(  # WHY: Emits `CREATE TABLE insurance_policies (...)`. | DOES: Creates `InsurancePolicy` schema. | HOW: `migrations.CreateModel`. | NEXT: List all 8 fields matching `apps/insurance/models.py`.
            name="InsurancePolicy",  # WHY: Matches model class name. | DOES: Names model `"InsurancePolicy"`. | HOW: String arg. | NEXT: Define fields list.
            fields=[  # WHY: Matches `InsurancePolicy` columns identically. | DOES: Opens fields list. | HOW: List of tuples. | NEXT: Enumerate policy columns.
                ("policy_id", models.CharField(max_length=32, primary_key=True, serialize=False)),  # WHY: String PK (`POL-...`). | DOES: Adds `policy_id`. | HOW: `CharField`. | NEXT: Add `subscriber_id`, `product_line`, limits, active, effective dates.
                ("subscriber_id", models.CharField(db_index=True, max_length=64)),  # WHY: Indexed subscriber link. | DOES: Adds `subscriber_id`. | HOW: `CharField(db_index=True)`. | NEXT: Add `product_line`.
                ("product_line", models.CharField(max_length=32)),  # WHY: Insurance category. | DOES: Adds `product_line`. | HOW: `CharField`. | NEXT: Add `coverage_limit_usd`.
                ("coverage_limit_usd", models.DecimalField(decimal_places=2, max_digits=12)),  # WHY: Coverage ceiling. | DOES: Adds `coverage_limit_usd`. | HOW: `DecimalField`. | NEXT: Add `deductible_usd`.
                ("deductible_usd", models.DecimalField(decimal_places=2, max_digits=10)),  # WHY: Policy deductible. | DOES: Adds `deductible_usd`. | HOW: `DecimalField`. | NEXT: Add `active` & dates.
                ("active", models.BooleanField(db_index=True, default=True)),  # WHY: Indexed active flag. | DOES: Adds `active`. | HOW: `BooleanField`. | NEXT: Add `effective_from`.
                ("effective_from", models.DateField()),  # WHY: Coverage start date. | DOES: Adds `effective_from`. | HOW: `DateField`. | NEXT: Add `effective_until`.
                ("effective_until", models.DateField()),  # WHY: Coverage expiry date. | DOES: Adds `effective_until`. | HOW: `DateField`. | NEXT: Close `fields`.
            ],  # WHY: Closes `InsurancePolicy` fields. | DOES: Ends list. | HOW: Ends list literal. | NEXT: Set `db_table = "insurance_policies"`.
            options={"db_table": "insurance_policies"},  # WHY: Matches `InsurancePolicy.Meta.db_table`. | DOES: Names SQL table. | HOW: Dict literal. | NEXT: Create `InsuranceClaim` table.
        ),  # WHY: Closes `CreateModel("InsurancePolicy")`. | DOES: Completes policy table op. | HOW: Ends op call. | NEXT: Create `InsuranceClaim` table.
        migrations.CreateModel(  # WHY: Emits `CREATE TABLE insurance_claims (...)` referencing `insurance_policies`. | DOES: Creates `InsuranceClaim` schema. | HOW: `migrations.CreateModel`. | NEXT: List all 12 columns matching `apps/insurance/models.py`.
            name="InsuranceClaim",  # WHY: Matches model class name. | DOES: Names model `"InsuranceClaim"`. | HOW: String arg. | NEXT: Define fields list.
            fields=[  # WHY: Matches `InsuranceClaim` columns identically. | DOES: Opens fields list. | HOW: List of tuples. | NEXT: Enumerate claim columns.
                ("claim_id", models.CharField(max_length=32, primary_key=True, serialize=False)),  # WHY: String PK (`CLM-...`). | DOES: Adds `claim_id`. | HOW: `CharField`. | NEXT: Add `claim_type`, amounts, score, status, pointers, summary, timestamp, `policy` FK.
                ("claim_type", models.CharField(max_length=32)),  # WHY: Loss category. | DOES: Adds `claim_type`. | HOW: `CharField`. | NEXT: Add `claimed_amount_usd`.
                ("claimed_amount_usd", models.DecimalField(decimal_places=2, max_digits=12)),  # WHY: Requested USD amount. | DOES: Adds `claimed_amount_usd`. | HOW: `DecimalField`. | NEXT: Add `internal_reserve_usd`.
                ("internal_reserve_usd", models.DecimalField(decimal_places=2, default=0, max_digits=12)),  # WHY: Actuarial reserve amount. | DOES: Adds `internal_reserve_usd`. | HOW: `DecimalField`. | NEXT: Add `fraud_risk_score`.
                ("fraud_risk_score", models.FloatField(default=0.0)),  # WHY: Risk probability score. | DOES: Adds `fraud_risk_score`. | HOW: `FloatField`. | NEXT: Add `status`.
                ("status", models.CharField(choices=[("INTAKE_QUEUED", "Intake Queued"), ("AI_TRIAGE", "Ai Triage"), ("ADJUSTER_REVIEW", "Adjuster Review"), ("SIU_ESCALATION", "Siu Escalation"), ("APPROVED", "Approved"), ("SETTLED", "Settled")], db_index=True, default="INTAKE_QUEUED", max_length=24)),  # WHY: Exact `Status.choices` definition matching Django `makemigrations` output. | DOES: Adds constrained `status` column. | HOW: `CharField` with choices. | NEXT: Add Mongo & Temporal pointers.
                ("mongo_evidence_bundle_id", models.CharField(blank=True, default="", max_length=64)),  # WHY: MongoDB evidence bundle ID. | DOES: Adds `mongo_evidence_bundle_id`. | HOW: `CharField`. | NEXT: Add `temporal_workflow_id`.
                ("temporal_workflow_id", models.CharField(blank=True, default="", max_length=96)),  # WHY: Temporal workflow ID. | DOES: Adds `temporal_workflow_id`. | HOW: `CharField`. | NEXT: Add `incident_summary`.
                ("incident_summary", models.TextField()),  # WHY: Unstructured narrative text. | DOES: Adds `incident_summary`. | HOW: `TextField`. | NEXT: Add `created_at` & `policy` FK.
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),  # WHY: Indexed UTC creation timestamp. | DOES: Adds `created_at`. | HOW: `DateTimeField(auto_now_add=True)`. | NEXT: Add `policy` FK.
                ("policy", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="claims", to="insurance.insurancepolicy")),  # WHY: Protected FK referencing `InsurancePolicy`. | DOES: Adds `policy` FK. | HOW: `ForeignKey`. | NEXT: Close `fields`.
            ],  # WHY: Closes `InsuranceClaim` fields. | DOES: Ends list. | HOW: Ends list literal. | NEXT: Set `db_table = "insurance_claims"`.
            options={"db_table": "insurance_claims"},  # WHY: Matches `InsuranceClaim.Meta.db_table`. | DOES: Names SQL table. | HOW: Dict literal. | NEXT: Add composite indexes for `InsurancePolicy` and `InsuranceClaim`.
        ),  # WHY: Closes `CreateModel("InsuranceClaim")`. | DOES: Completes claim table op. | HOW: Ends op call. | NEXT: Add `idx_policy_line_active` index.
        migrations.AddIndex(  # WHY: Creates `(product_line, active)` index matching `InsurancePolicy.Meta`. | DOES: Emits `idx_policy_line_active` DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `insurancepolicy`.
            model_name="insurancepolicy",  # WHY: Lowercased model name. | DOES: Targets `InsurancePolicy`. | HOW: String arg. | NEXT: Pass `models.Index`.
            index=models.Index(fields=["product_line", "active"], name="idx_policy_line_active"),  # WHY: Matches `InsurancePolicy.Meta.indexes`. | DOES: Creates `idx_policy_line_active`. | HOW: `models.Index`. | NEXT: Add `idx_claim_status_created` index.
        ),  # WHY: Closes policy `AddIndex`. | DOES: Completes policy index op. | HOW: Ends op call. | NEXT: Add `idx_claim_status_created` index.
        migrations.AddIndex(  # WHY: Creates `(status, -created_at)` index matching `InsuranceClaim.Meta`. | DOES: Emits `idx_claim_status_created` DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `insuranceclaim`.
            model_name="insuranceclaim",  # WHY: Lowercased model name. | DOES: Targets `InsuranceClaim`. | HOW: String arg. | NEXT: Pass `models.Index`.
            index=models.Index(fields=["status", "-created_at"], name="idx_claim_status_created"),  # WHY: Matches `InsuranceClaim.Meta.indexes`. | DOES: Creates `idx_claim_status_created`. | HOW: `models.Index`. | NEXT: Close `operations`.
        ),  # WHY: Closes claim `AddIndex`. | DOES: Completes `insurance/migrations/0001_initial.py`. | HOW: Ends op call. | NEXT: Next upgrade Temporal workflows/worker and Kafka/FastAPI/gRPC integration!
    ]  # WHY: Closes `operations`. | DOES: Completes migration class. | HOW: Ends list literal. | NEXT: Move to `streaming_workflows/temporal_workflows.py`.
