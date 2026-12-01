"""
Idempotent Django management command seeding Telecom, Insurance, RAG KB, and MySQL Billing baseline records.
Usage: python manage.py seed_telcosure
"""  # WHY: Gives engineers a one-command repeatable seed for Docker Compose, staging, and local integration tests. | DOES: Populates sample subscribers, cell towers, CDRs, policies, claims, KB chunks, and MySQL ledger rows idempotently. | HOW: Uses `update_or_create` / `get_or_create` so re-running never creates duplicates. | NEXT: Enable postponed annotations and import Django BaseCommand + domain models.
from __future__ import annotations  # WHY: Keeps type annotations lazy across Python versions. | DOES: Defers annotation parsing. | HOW: PEP 563 compiler directive. | NEXT: Import `datetime`, `Decimal`, `BaseCommand`, and domain ORM models.

from datetime import date, datetime, timezone  # WHY: Creates timezone-aware CDR timestamps and policy effective date bounds. | DOES: Imports `date`, `datetime`, and `timezone`. | HOW: Stdlib datetime API. | NEXT: Import `Decimal` for exact financial/capacity values.
from decimal import Decimal  # WHY: Django `DecimalField` expects `Decimal` (not float) to avoid binary rounding surprises. | DOES: Imports `Decimal`. | HOW: Stdlib decimal module. | NEXT: Import `BaseCommand` and domain models.

from django.core.management.base import BaseCommand  # WHY: Every `manage.py <command>` subclasses Django's `BaseCommand`. | DOES: Imports `BaseCommand`. | HOW: Django management framework. | NEXT: Import Telecom, Insurance, and Billing Ledger ORM models.

from apps.billing_ledger.models import BillingLedgerEntry  # WHY: Seeds initial MySQL settlement ledger row. | DOES: Imports `BillingLedgerEntry`. | HOW: Routed automatically to `billing_mysql`. | NEXT: Import Insurance models.
from apps.insurance.models import InsuranceClaim, InsurancePolicy  # WHY: Seeds policy contracts and initial claims. | DOES: Imports `InsurancePolicy` and `InsuranceClaim`. | HOW: Routed to PostgreSQL `"default"`. | NEXT: Import Telecom models.
from apps.telecom.models import CallDetailRecord, CellTower, DomainKnowledgeChunk, Subscriber  # WHY: Seeds subscriber, tower, CDR, and 768-dim RAG KB rows. | DOES: Imports all 4 Telecom ORM models. | HOW: Routed to PostgreSQL `"default"`. | NEXT: Implement `Command(BaseCommand)`.


class Command(BaseCommand):  # WHY: Django looks specifically for a class named `Command` inside management command modules. | DOES: Implements `python manage.py seed_telcosure`. | HOW: Subclasses `BaseCommand` and implements `handle(...)`. | NEXT: Set `help` text and implement `handle`.
    help = "Idempotently seed baseline TelcoSure Telecom, Insurance, RAG KB, and MySQL Ledger records."  # WHY: Displayed when operators run `python manage.py help seed_telcosure`. | DOES: Sets CLI help summary string. | HOW: Standard `BaseCommand.help` attribute. | NEXT: Implement `handle`.

    def handle(self, *args, **options) -> None:  # WHY: Executed by Django CLI runner when `seed_telcosure` is invoked. | DOES: Upserts baseline test/staging data across Postgres and MySQL safely. | HOW: Uses `update_or_create` / `get_or_create` on deterministic PKs/idempotency keys. | NEXT: Seed a default 5G subscriber first so FKs in `CallDetailRecord` and `InsurancePolicy` resolve cleanly.
        sub, _ = Subscriber.objects.update_or_create(  # WHY: Upsert guarantees re-running `seed_telcosure` refreshes cleanly without IntegrityError. | DOES: Creates or updates `SUB-884210`. | HOW: `update_or_create` keyed on PK `subscriber_id`. | NEXT: Supply PK and `defaults`.
            subscriber_id="SUB-884210",  # WHY: Matches demo subscriber used in unit tests and API docs. | DOES: Sets PK `"SUB-884210"`. | HOW: Lookup kwarg. | NEXT: Supply `defaults`.
            defaults={  # WHY: Populates subscriber plan, hashed IMSI, masked phone, and quota. | DOES: Opens defaults dict. | HOW: Dict literal. | NEXT: Populate subscriber attributes.
                "imsi_hash": "sha256:9f86d081884c7d659a2feaa0c55ad015",  # WHY: Never stores raw IMSI PII. | DOES: Sets deterministic SHA-256 IMSI token. | HOW: String literal. | NEXT: Set masked MSISDN.
                "msisdn_masked": "+1-***-***-4821",  # WHY: Safe display phone number. | DOES: Sets masked MSISDN. | HOW: String literal. | NEXT: Set plan tier and region.
                "plan_tier": "5G_ENTERPRISE_UNLIMITED",  # WHY: Matches `calculate_subscriber_usage` tier convention. | DOES: Sets plan tier. | HOW: String literal. | NEXT: Set `home_region` and quota.
                "home_region": "ap-south-1",  # WHY: Sets subscriber's home cloud/network region. | DOES: Sets `home_region`. | HOW: String literal. | NEXT: Enable roaming and set 200 GB monthly cap.
                "roaming_enabled": True,  # WHY: Allows roaming CDR testing. | DOES: Sets `roaming_enabled=True`. | HOW: Boolean literal. | NEXT: Set `monthly_quota_gb`.
                "monthly_quota_gb": 200,  # WHY: Enterprise plan quota. | DOES: Sets 200 GB allowance. | HOW: Integer literal. | NEXT: Close `defaults` and upsert call.
            },  # WHY: Closes subscriber `defaults`. | DOES: Completes field map. | HOW: Ends dict literal. | NEXT: Close `Subscriber.objects.update_or_create(...)`.
        )  # WHY: Closes `Subscriber` seed call. | DOES: Saves `SUB-884210` in Postgres. | HOW: ORM upsert. | NEXT: Seed a URLLC/eMBB-capable `CellTower`.

        tower, _ = CellTower.objects.update_or_create(  # WHY: CDRs require an existing `CellTower` foreign key. | DOES: Upserts `TWR-APSOUTH-019`. | HOW: `update_or_create` keyed on `tower_id`. | NEXT: Pass `tower_id` and `defaults`.
            tower_id="TWR-APSOUTH-019",  # WHY: Canonical `TWR-` prefixed tower ID matching Pydantic validator. | DOES: Sets PK `"TWR-APSOUTH-019"`. | HOW: Lookup kwarg. | NEXT: Provide slice capabilities and capacity.
            defaults={  # WHY: Configures JSONB slice list and capacity. | DOES: Opens `defaults` dict. | HOW: Dict literal. | NEXT: Populate fields.
                "region_code": "ap-south-1",  # WHY: Matches subscriber region. | DOES: Sets `region_code`. | HOW: String literal. | NEXT: Set supported 5G network slices list.
                "slice_capabilities": ["eMBB", "URLLC", "mMTC"],  # WHY: Exercises GIN JSONB index queries. | DOES: Sets JSON list of 3 slices. | HOW: List literal. | NEXT: Set decimal capacity.
                "max_capacity_gbps": Decimal("40.00"),  # WHY: Uses exact `Decimal` matching `DecimalField(8,2)`. | DOES: Sets 40.00 Gbps capacity. | HOW: `Decimal` constructor. | NEXT: Set status `"NOMINAL"`.
                "status": "NOMINAL",  # WHY: Healthy baseline status. | DOES: Sets `"NOMINAL"`. | HOW: String literal. | NEXT: Close `defaults`.
            },  # WHY: Closes tower `defaults`. | DOES: Ends dict. | HOW: Ends dict literal. | NEXT: Close `CellTower.objects.update_or_create(...)`.
        )  # WHY: Closes `CellTower` seed call. | DOES: Saves `TWR-APSOUTH-019` in Postgres. | HOW: ORM upsert. | NEXT: Seed sample `CallDetailRecord` event.

        CallDetailRecord.objects.update_or_create(  # WHY: Gives CDR views and partial anomaly indexes immediate sample data. | DOES: Upserts anomalous roaming CDR `cdr-seed-0001`. | HOW: Keyed on `event_id`. | NEXT: Pass `event_id` and `defaults`.
            event_id="cdr-seed-0001",  # WHY: Deterministic seed ID. | DOES: Sets PK `"cdr-seed-0001"`. | HOW: Lookup kwarg. | NEXT: Link `subscriber` and `tower` objects.
            defaults={  # WHY: Populates CDR duration, bytes (>2.5GB roaming anomaly), and UTC timestamp. | DOES: Opens `defaults` dict. | HOW: Dict literal. | NEXT: Populate fields.
                "subscriber": sub,  # WHY: Links FK to `SUB-884210`. | DOES: Sets `subscriber`. | HOW: ORM model reference. | NEXT: Link `tower`.
                "tower": tower,  # WHY: Links FK to `TWR-APSOUTH-019`. | DOES: Sets `tower`. | HOW: ORM model reference. | NEXT: Set `slice_type` and duration.
                "slice_type": "URLLC",  # WHY: Exercises ultra-reliable low-latency slice. | DOES: Sets `"URLLC"`. | HOW: String literal. | NEXT: Set duration ms.
                "duration_ms": 1420,  # WHY: 1.42s session. | DOES: Sets `duration_ms`. | HOW: Int literal. | NEXT: Set bytes transferred above 2.5GB roaming threshold.
                "bytes_transferred": 2_850_000_000,  # WHY: Triggers roaming anomaly flag cleanly (`> 2.5 GB`). | DOES: Sets ~2.85 GB transfer. | HOW: Int literal. | NEXT: Mark roaming and anomaly flags `True`.
                "is_roaming": True,  # WHY: Simulates international roaming session. | DOES: Sets `is_roaming=True`. | HOW: Bool literal. | NEXT: Mark `anomaly_flag=True` to populate partial index `idx_cdr_anomaly_partial`.
                "anomaly_flag": True,  # WHY: Exercises partial index lookup for NOC alerts. | DOES: Sets `anomaly_flag=True`. | HOW: Bool literal. | NEXT: Stamp timezone-aware UTC `recorded_at`.
                "recorded_at": datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc),  # WHY: Falls cleanly inside partitioned `2026_11` partition range! | DOES: Sets UTC timestamp. | HOW: Timezone-aware `datetime`. | NEXT: Close `defaults`.
            },  # WHY: Closes CDR `defaults`. | DOES: Ends dict. | HOW: Ends dict literal. | NEXT: Close `CallDetailRecord.objects.update_or_create(...)`.
        )  # WHY: Closes `CallDetailRecord` seed call. | DOES: Saves `cdr-seed-0001`. | HOW: ORM upsert. | NEXT: Seed an active `InsurancePolicy`.

        policy, _ = InsurancePolicy.objects.update_or_create(  # WHY: Claims require a valid parent `InsurancePolicy` FK. | DOES: Upserts `POL-TELE90412`. | HOW: Keyed on `policy_id`. | NEXT: Supply `policy_id` and `defaults`.
            policy_id="POL-TELE90412",  # WHY: Matches regex `^POL-[A-Z0-9]{6,20}$` in FastAPI gateway. | DOES: Sets PK `"POL-TELE90412"`. | HOW: Lookup kwarg. | NEXT: Set coverage limits, deductible, and effective dates.
            defaults={  # WHY: Populates policy underwriting values. | DOES: Opens `defaults` dict. | HOW: Dict literal. | NEXT: Populate fields.
                "subscriber_id": sub.subscriber_id,  # WHY: Ties policy back to `SUB-884210`. | DOES: Sets `subscriber_id`. | HOW: Attribute read. | NEXT: Set `product_line` to `"CYBER_TELECOM"`.
                "product_line": "CYBER_TELECOM",  # WHY: Demonstrates Telco + Insurance convergence line. | DOES: Sets `product_line`. | HOW: String literal. | NEXT: Set `$250,000.00` coverage limit and `$2,500.00` deductible.
                "coverage_limit_usd": Decimal("250000.00"),  # WHY: Exact `Decimal` ceiling matching gRPC `VerifyPolicyCoverage`. | DOES: Sets `coverage_limit_usd`. | HOW: `Decimal` constructor. | NEXT: Set `$2,500.00` deductible.
                "deductible_usd": Decimal("2500.00"),  # WHY: Standard enterprise deductible. | DOES: Sets `deductible_usd`. | HOW: `Decimal` constructor. | NEXT: Mark policy active across 2026-2027.
                "active": True,  # WHY: Active policy permits claims adjudication. | DOES: Sets `active=True`. | HOW: Bool literal. | NEXT: Set `effective_from`.
                "effective_from": date(2026, 1, 1),  # WHY: Coverage start date. | DOES: Sets `effective_from`. | HOW: `datetime.date`. | NEXT: Set `effective_until`.
                "effective_until": date(2027, 1, 1),  # WHY: Coverage expiry date. | DOES: Sets `effective_until`. | HOW: `datetime.date`. | NEXT: Close `defaults`.
            },  # WHY: Closes policy `defaults`. | DOES: Ends dict. | HOW: Ends dict literal. | NEXT: Close `InsurancePolicy.objects.update_or_create(...)`.
        )  # WHY: Closes `InsurancePolicy` seed call. | DOES: Saves `POL-TELE90412`. | HOW: ORM upsert. | NEXT: Seed a baseline `InsuranceClaim`.

        InsuranceClaim.objects.update_or_create(  # WHY: Provides an initial claim for adjuster ViewSets and Temporal testing. | DOES: Upserts `CLM-SEED1001`. | HOW: Keyed on `claim_id`. | NEXT: Pass `claim_id` and `defaults`.
            claim_id="CLM-SEED1001",  # WHY: Matches `CLM-...` domain convention. | DOES: Sets PK `"CLM-SEED1001"`. | HOW: Lookup kwarg. | NEXT: Populate claim fields.
            defaults={  # WHY: Opens claim `defaults` dict. | DOES: Defines seeded claim fields. | HOW: Dict literal. | NEXT: Set policy FK, amounts, score, status, workflow ID, and summary.
                "policy": policy,  # WHY: Attaches `POL-TELE90412` foreign key. | DOES: Sets `policy`. | HOW: ORM model ref. | NEXT: Set `claim_type`.
                "claim_type": "CYBER_TELECOM",  # WHY: Matches policy product line. | DOES: Sets `claim_type`. | HOW: String literal. | NEXT: Set claimed & reserve decimals.
                "claimed_amount_usd": Decimal("18500.00"),  # WHY: Realistic claim under $75k threshold. | DOES: Sets `claimed_amount_usd`. | HOW: `Decimal`. | NEXT: Set `internal_reserve_usd`.
                "internal_reserve_usd": Decimal("16000.00"),  # WHY: Net of $2,500 deductible. | DOES: Sets `internal_reserve_usd`. | HOW: `Decimal`. | NEXT: Set baseline risk score & status.
                "fraud_risk_score": 0.14,  # WHY: Baseline score matching `evaluate_claim_risk`. | DOES: Sets `fraud_risk_score`. | HOW: Float literal. | NEXT: Set `status` to `ADJUSTER_REVIEW`.
                "status": InsuranceClaim.Status.ADJUSTER_REVIEW,  # WHY: Places claim in adjuster queue using `TextChoices` enum. | DOES: Sets `status`. | HOW: Enum constant. | NEXT: Set Temporal workflow correlation ID and summary.
                "temporal_workflow_id": "wf-claim-CLM-SEED1001",  # WHY: Matches Temporal ID convention. | DOES: Sets `temporal_workflow_id`. | HOW: String literal. | NEXT: Set incident summary.
                "incident_summary": "5G enterprise backhaul DDoS interruption mitigated within 42 minutes.",  # WHY: Realistic summary analyzed by AI RAG agents. | DOES: Sets `incident_summary`. | HOW: String literal. | NEXT: Close `defaults`.
            },  # WHY: Closes claim `defaults`. | DOES: Ends dict. | HOW: Ends dict literal. | NEXT: Close `InsuranceClaim.objects.update_or_create(...)`.
        )  # WHY: Closes `InsuranceClaim` seed call. | DOES: Saves `CLM-SEED1001`. | HOW: ORM upsert. | NEXT: Seed a 768-dim `DomainKnowledgeChunk` for pgvector Hybrid RAG tests.

        DomainKnowledgeChunk.objects.update_or_create(  # WHY: Ensures pgvector + FTS RAG queries return real grounded SOP text immediately after seeding. | DOES: Upserts `kb-cyber-sla-01`. | HOW: Keyed on `chunk_id`. | NEXT: Supply `chunk_id` and `defaults` including a deterministic 768-d unit vector.
            chunk_id="kb-cyber-sla-01",  # WHY: Deterministic KB chunk ID. | DOES: Sets PK `"kb-cyber-sla-01"`. | HOW: Lookup kwarg. | NEXT: Populate domain, title, content, URI, and 768-float embedding.
            defaults={  # WHY: Opens KB chunk `defaults` dict. | DOES: Defines SOP chunk metadata & vector. | HOW: Dict literal. | NEXT: Populate fields.
                "domain": "insurance",  # WHY: Matches RAG domain filter `"insurance"`. | DOES: Sets `domain`. | HOW: String literal. | NEXT: Set title and content.
                "title": "Cyber Telecom Outage SLA & Deductible Clause 4.2",  # WHY: Human-readable citation heading. | DOES: Sets `title`. | HOW: String literal. | NEXT: Set policy rule text for FTS matching.
                "content": "CYBER_TELECOM policies cover verified 5G SLA breaches after applying the $2,500 deductible; firmware unpatched >90 days is excluded.",  # WHY: Exact rule text matched by PostgreSQL FTS and cited by Gemini RAG. | DOES: Sets `content`. | HOW: String literal. | NEXT: Set source URI and 768-d vector.
                "source_uri": "s3://telcosure-kb/insurance/cyber-sla-v4.md",  # WHY: Links back to canonical SOP document. | DOES: Sets `source_uri`. | HOW: String literal. | NEXT: Provide normalized 768-d embedding list matching `VectorField(dimensions=768)`.
                "embedding": [0.036] * 768,  # WHY: `VectorField(768)` requires exactly 768 floats (`sqrt(768 * 0.036^2) ≈ 1.0`). | DOES: Sets baseline unit-ish 768-dim float vector. | HOW: List repetition `[0.036] * 768`. | NEXT: Close `defaults`.
            },  # WHY: Closes KB `defaults`. | DOES: Ends dict. | HOW: Ends dict literal. | NEXT: Close `DomainKnowledgeChunk.objects.update_or_create(...)`.
        )  # WHY: Closes KB seed call. | DOES: Saves `kb-cyber-sla-01`. | HOW: ORM upsert. | NEXT: Seed one idempotent Aurora MySQL `BillingLedgerEntry`.

        BillingLedgerEntry.objects.get_or_create(  # WHY: Routed via `PolyglotReplicaRouter` automatically to `"billing_mysql"`. | DOES: Idempotently creates initial double-entry MySQL row. | HOW: Keyed on unique `idempotency_key`. | NEXT: Pass `idempotency_key` and `defaults`.
            idempotency_key="payout:CLM-SEED1001",  # WHY: Prevents duplicate financial ledger rows across re-runs. | DOES: Sets unique `idempotency_key`. | HOW: String literal. | NEXT: Populate ledger defaults.
            defaults={  # WHY: Opens ledger `defaults` dict. | DOES: Defines double-entry fields. | HOW: Dict literal. | NEXT: Populate accounts, cents, currency, and domain.
                "reference_id": "CLM-SEED1001",  # WHY: Links ledger entry back to `CLM-SEED1001`. | DOES: Sets `reference_id`. | HOW: String literal. | NEXT: Set debit & credit GL accounts.
                "debit_account": "CLAIMS_RESERVE_GL",  # WHY: Debits claims reserve ledger account. | DOES: Sets `debit_account`. | HOW: String literal. | NEXT: Set credit account.
                "credit_account": "POLICYHOLDER_DISBURSEMENT",  # WHY: Credits policyholder disbursement payable account. | DOES: Sets `credit_account`. | HOW: String literal. | NEXT: Set amount in exact integer cents ($16,000.00 = 1,600,000 cents).
                "amount_cents": 1_600_000,  # WHY: Integer cents avoid float rounding issues. | DOES: Sets `1600000` cents. | HOW: Int literal. | NEXT: Set currency and domain.
                "currency": "USD",  # WHY: ISO currency code. | DOES: Sets `"USD"`. | HOW: String literal. | NEXT: Set `"INSURANCE_PAYOUT"` domain.
                "domain": "INSURANCE_PAYOUT",  # WHY: Matches MySQL ENUM `INSURANCE_PAYOUT`. | DOES: Sets `domain`. | HOW: String literal. | NEXT: Close `defaults`.
            },  # WHY: Closes ledger `defaults`. | DOES: Ends dict. | HOW: Ends dict literal. | NEXT: Close `BillingLedgerEntry.objects.get_or_create(...)`.
        )  # WHY: Closes MySQL ledger seed call. | DOES: Saves MySQL ledger entry if absent. | HOW: ORM `get_or_create`. | NEXT: Print green CLI success confirmation via `self.stdout.write`.

        self.stdout.write(self.style.SUCCESS("Seeded TelcoSure Postgres & MySQL baseline records cleanly."))  # WHY: Uses Django's colorized stdout wrapper so `--verbosity 0` works properly. | DOES: Prints green completion message. | HOW: Calls `self.stdout.write(self.style.SUCCESS(...))`. | NEXT: Implement `apps/billing_ledger/` serializers, views, admin, and migrations next.
