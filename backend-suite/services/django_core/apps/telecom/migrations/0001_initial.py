from __future__ import annotations  # WHY: Keep annotations lazy cleanly. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import Postgres indexes, Django migrations/models, and pgvector extension & VectorField/HnswIndex.

import django.contrib.postgres.indexes  # WHY: References `BrinIndex` and `GinIndex` cleanly inside migrations. | DOES: Imports `contrib.postgres.indexes`. | HOW: Standard Django migration import. | NEXT: Import `migrations`, `models`, `Deletion` helper, and `pgvector.django`.
from django.db import migrations, models  # WHY: Provides `CreateModel`, `AddIndex`, and ORM field classes. | DOES: Imports `migrations` and `models`. | HOW: Standard Django imports. | NEXT: Import `django.db.models.deletion` for `on_delete=PROTECT`.
import django.db.models.deletion  # WHY: Preserves `on_delete=models.deletion.PROTECT` cleanly in serialized migration ops. | DOES: Imports `deletion` module. | HOW: Standard Django import. | NEXT: Import `HnswIndex`, `VectorExtension`, and `VectorField` from `pgvector.django`.
from pgvector.django import HnswIndex, VectorExtension, VectorField  # WHY: `VectorExtension()` ensures `CREATE EXTENSION IF NOT EXISTS vector;` runs before creating `vector(768)` columns! | DOES: Imports pgvector migration operation, vector field, and HNSW index. | HOW: `pgvector.django` integration. | NEXT: Define `Migration` creating all 4 Telecom tables and specialized indexes.


class Migration(migrations.Migration):  # WHY: Creates `telecom_subscribers`, `telecom_cell_towers`, `telecom_cdr_events`, and `rag_knowledge_chunks` in Postgres. | DOES: Defines initial migration for `apps.telecom`. | HOW: Subclasses `migrations.Migration`. | NEXT: Mark `initial = True`, empty `dependencies`, and ordered `operations`.
    initial = True  # WHY: Root schema migration for `apps.telecom`. | DOES: Marks initial migration. | HOW: Boolean attribute. | NEXT: Declare `dependencies = []`.
    dependencies = []  # WHY: No prior Django migrations required (`VectorExtension()` installs `pgvector` right below). | DOES: Sets empty dependency list. | HOW: Empty list. | NEXT: Define ordered DDL `operations`.

    operations = [  # WHY: `VectorExtension()` MUST precede `CreateModel("DomainKnowledgeChunk")` so `vector(768)` type exists! | DOES: Opens migration operations list. | HOW: Executed top-to-bottom by Django Migrate. | NEXT: Enable `pgvector` extension, create 4 tables, and attach B-Tree/GIN/BRIN/Partial/HNSW indexes.
        VectorExtension(),  # WHY: Idempotently runs `CREATE EXTENSION IF NOT EXISTS vector;` on PostgreSQL primary. | DOES: Enables `pgvector` extension cleanly in fresh databases. | HOW: Built-in `pgvector.django.VectorExtension` operation. | NEXT: Create `Subscriber` table.
        migrations.CreateModel(  # WHY: Creates `telecom_subscribers` table before FK dependents (`CallDetailRecord`). | DOES: Creates `Subscriber` model schema. | HOW: `migrations.CreateModel`. | NEXT: Define `Subscriber` columns matching `models.py`.
            name="Subscriber",  # WHY: Matches class name in `apps/telecom/models.py`. | DOES: Names model `"Subscriber"`. | HOW: String arg. | NEXT: Declare fields list.
            fields=[  # WHY: Matches `Subscriber` fields identically. | DOES: Opens fields list. | HOW: List of `(name, field)` tuples. | NEXT: List all 8 columns.
                ("subscriber_id", models.CharField(max_length=64, primary_key=True, serialize=False)),  # WHY: String PK (`SUB-...`). | DOES: Adds `subscriber_id`. | HOW: `CharField`. | NEXT: Add `imsi_hash`.
                ("imsi_hash", models.CharField(max_length=128, unique=True)),  # WHY: Unique SHA-256 IMSI hash. | DOES: Adds `imsi_hash`. | HOW: `CharField(unique=True)`. | NEXT: Add `msisdn_masked`.
                ("msisdn_masked", models.CharField(max_length=32)),  # WHY: Masked display phone string. | DOES: Adds `msisdn_masked`. | HOW: `CharField`. | NEXT: Add `plan_tier`.
                ("plan_tier", models.CharField(db_index=True, max_length=48)),  # WHY: Indexed SLA tier string. | DOES: Adds `plan_tier`. | HOW: `CharField(db_index=True)`. | NEXT: Add `home_region`.
                ("home_region", models.CharField(max_length=24)),  # WHY: Home region string. | DOES: Adds `home_region`. | HOW: `CharField`. | NEXT: Add `roaming_enabled`.
                ("roaming_enabled", models.BooleanField(default=True)),  # WHY: Roaming toggle. | DOES: Adds `roaming_enabled`. | HOW: `BooleanField`. | NEXT: Add `monthly_quota_gb`.
                ("monthly_quota_gb", models.PositiveIntegerField(default=100)),  # WHY: Monthly GB quota. | DOES: Adds `monthly_quota_gb`. | HOW: `PositiveIntegerField`. | NEXT: Add `created_at`.
                ("created_at", models.DateTimeField(auto_now_add=True)),  # WHY: Onboarding timestamp. | DOES: Adds `created_at`. | HOW: `DateTimeField`. | NEXT: Close `fields`.
            ],  # WHY: Closes `Subscriber` fields. | DOES: Completes field list. | HOW: Ends list literal. | NEXT: Set `db_table = "telecom_subscribers"`.
            options={"db_table": "telecom_subscribers"},  # WHY: Matches `Subscriber.Meta.db_table`. | DOES: Names SQL table. | HOW: Dict literal. | NEXT: Create `CellTower` model.
        ),  # WHY: Closes `CreateModel("Subscriber")`. | DOES: Completes subscriber table op. | HOW: Ends op call. | NEXT: Create `CellTower` table.
        migrations.CreateModel(  # WHY: Creates `telecom_cell_towers` table. | DOES: Creates `CellTower` model schema. | HOW: `migrations.CreateModel`. | NEXT: Declare fields matching `models.py`.
            name="CellTower",  # WHY: Matches class name. | DOES: Names model `"CellTower"`. | HOW: String arg. | NEXT: List all 5 fields.
            fields=[  # WHY: Matches `CellTower` columns identically. | DOES: Opens fields list. | HOW: List of tuples. | NEXT: Add tower columns.
                ("tower_id", models.CharField(max_length=32, primary_key=True, serialize=False)),  # WHY: String PK (`TWR-...`). | DOES: Adds `tower_id`. | HOW: `CharField`. | NEXT: Add `region_code`.
                ("region_code", models.CharField(db_index=True, max_length=24)),  # WHY: Indexed region column. | DOES: Adds `region_code`. | HOW: `CharField(db_index=True)`. | NEXT: Add `slice_capabilities`.
                ("slice_capabilities", models.JSONField(default=list)),  # WHY: JSONB array of 5G slices. | DOES: Adds `slice_capabilities`. | HOW: `JSONField`. | NEXT: Add `max_capacity_gbps`.
                ("max_capacity_gbps", models.DecimalField(decimal_places=2, max_digits=8)),  # WHY: Decimal capacity limit. | DOES: Adds `max_capacity_gbps`. | HOW: `DecimalField`. | NEXT: Add `status`.
                ("status", models.CharField(default="NOMINAL", max_length=24)),  # WHY: Operational health tag. | DOES: Adds `status`. | HOW: `CharField`. | NEXT: Close `fields`.
            ],  # WHY: Closes `CellTower` fields. | DOES: Ends list. | HOW: Ends list literal. | NEXT: Set `db_table = "telecom_cell_towers"`.
            options={"db_table": "telecom_cell_towers"},  # WHY: Matches `CellTower.Meta.db_table`. | DOES: Names SQL table. | HOW: Dict literal. | NEXT: Create `CallDetailRecord` model.
        ),  # WHY: Closes `CreateModel("CellTower")`. | DOES: Completes tower table op. | HOW: Ends op call. | NEXT: Create `CallDetailRecord` table.
        migrations.CreateModel(  # WHY: Creates `telecom_cdr_events` referencing `Subscriber` and `CellTower`. | DOES: Creates `CallDetailRecord` model schema. | HOW: `migrations.CreateModel`. | NEXT: List fields including `PROTECT` FKs.
            name="CallDetailRecord",  # WHY: Matches class name. | DOES: Names model `"CallDetailRecord"`. | HOW: String arg. | NEXT: Define fields list.
            fields=[  # WHY: Matches `CallDetailRecord` columns identically. | DOES: Opens fields list. | HOW: List of tuples. | NEXT: Add CDR columns.
                ("event_id", models.CharField(max_length=64, primary_key=True, serialize=False)),  # WHY: String PK (`cdr-...`). | DOES: Adds `event_id`. | HOW: `CharField`. | NEXT: Add `slice_type`, metrics, flags, timestamp, and FKs.
                ("slice_type", models.CharField(max_length=16)),  # WHY: 5G slice label. | DOES: Adds `slice_type`. | HOW: `CharField`. | NEXT: Add `duration_ms`.
                ("duration_ms", models.BigIntegerField()),  # WHY: 64-bit millisecond duration. | DOES: Adds `duration_ms`. | HOW: `BigIntegerField`. | NEXT: Add `bytes_transferred`.
                ("bytes_transferred", models.BigIntegerField()),  # WHY: 64-bit byte payload counter. | DOES: Adds `bytes_transferred`. | HOW: `BigIntegerField`. | NEXT: Add `is_roaming`.
                ("is_roaming", models.BooleanField(default=False)),  # WHY: Roaming indicator. | DOES: Adds `is_roaming`. | HOW: `BooleanField`. | NEXT: Add `anomaly_flag`.
                ("anomaly_flag", models.BooleanField(default=False)),  # WHY: Anomaly indicator. | DOES: Adds `anomaly_flag`. | HOW: `BooleanField`. | NEXT: Add `recorded_at`.
                ("recorded_at", models.DateTimeField(db_index=True)),  # WHY: Indexed time-series timestamp. | DOES: Adds `recorded_at`. | HOW: `DateTimeField`. | NEXT: Add protected FKs to `subscriber` and `tower`.
                ("subscriber", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cdrs", to="telecom.subscriber")),  # WHY: FK to `Subscriber` with deletion protection. | DOES: Adds `subscriber` FK. | HOW: `ForeignKey`. | NEXT: Add `tower` FK.
                ("tower", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="cdrs", to="telecom.celltower")),  # WHY: FK to `CellTower` with deletion protection. | DOES: Adds `tower` FK. | HOW: `ForeignKey`. | NEXT: Close `fields`.
            ],  # WHY: Closes `CallDetailRecord` fields. | DOES: Ends list. | HOW: Ends list literal. | NEXT: Set `db_table = "telecom_cdr_events"`.
            options={"db_table": "telecom_cdr_events"},  # WHY: Matches `CallDetailRecord.Meta.db_table`. | DOES: Names SQL table. | HOW: Dict literal. | NEXT: Create `DomainKnowledgeChunk` model.
        ),  # WHY: Closes `CreateModel("CallDetailRecord")`. | DOES: Completes CDR table op. | HOW: Ends op call. | NEXT: Create `DomainKnowledgeChunk` table.
        migrations.CreateModel(  # WHY: Creates `rag_knowledge_chunks` holding SOP text + 768-d vectors. | DOES: Creates `DomainKnowledgeChunk` model schema. | HOW: `migrations.CreateModel`. | NEXT: List fields including `VectorField(dimensions=768)`.
            name="DomainKnowledgeChunk",  # WHY: Matches class name. | DOES: Names model `"DomainKnowledgeChunk"`. | HOW: String arg. | NEXT: List columns.
            fields=[  # WHY: Matches `DomainKnowledgeChunk` columns identically. | DOES: Opens fields list. | HOW: List of tuples. | NEXT: Add chunk columns.
                ("chunk_id", models.CharField(max_length=64, primary_key=True, serialize=False)),  # WHY: Deterministic KB PK. | DOES: Adds `chunk_id`. | HOW: `CharField`. | NEXT: Add `domain`, `title`, `content`, `source_uri`, `embedding`, `updated_at`.
                ("domain", models.CharField(db_index=True, max_length=24)),  # WHY: Indexed domain filter. | DOES: Adds `domain`. | HOW: `CharField(db_index=True)`. | NEXT: Add `title`.
                ("title", models.CharField(max_length=255)),  # WHY: SOP citation heading. | DOES: Adds `title`. | HOW: `CharField`. | NEXT: Add `content`.
                ("content", models.TextField()),  # WHY: SOP full paragraph text. | DOES: Adds `content`. | HOW: `TextField`. | NEXT: Add `source_uri`.
                ("source_uri", models.CharField(max_length=255)),  # WHY: Document URI. | DOES: Adds `source_uri`. | HOW: `CharField`. | NEXT: Add 768-dim `VectorField`.
                ("embedding", VectorField(dimensions=768)),  # WHY: Stores 768-d Gemini embeddings. | DOES: Adds `embedding` vector column. | HOW: `pgvector.django.VectorField`. | NEXT: Add `updated_at`.
                ("updated_at", models.DateTimeField(auto_now=True)),  # WHY: Freshness timestamp. | DOES: Adds `updated_at`. | HOW: `DateTimeField(auto_now=True)`. | NEXT: Close `fields`.
            ],  # WHY: Closes `DomainKnowledgeChunk` fields. | DOES: Ends list. | HOW: Ends list literal. | NEXT: Set `db_table = "rag_knowledge_chunks"`.
            options={"db_table": "rag_knowledge_chunks"},  # WHY: Matches `DomainKnowledgeChunk.Meta.db_table`. | DOES: Names SQL table. | HOW: Dict literal. | NEXT: Add all 5 specialized indexes (`idx_sub_region_tier`, `idx_tower_slices_gin`, `idx_cdr_recorded_brin`, `idx_cdr_anomaly_partial`, `idx_rag_embedding_hnsw`).
        ),  # WHY: Closes `CreateModel("DomainKnowledgeChunk")`. | DOES: Completes KB table op. | HOW: Ends op call. | NEXT: Add B-Tree composite index on `Subscriber`.
        migrations.AddIndex(  # WHY: Adds composite index `(home_region, plan_tier)` matching `Subscriber.Meta`. | DOES: Emits `idx_sub_region_tier` DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `subscriber` model.
            model_name="subscriber",  # WHY: Lowercased model name. | DOES: Targets `Subscriber`. | HOW: String arg. | NEXT: Pass `models.Index`.
            index=models.Index(fields=["home_region", "plan_tier"], name="idx_sub_region_tier"),  # WHY: Matches `Subscriber.Meta.indexes`. | DOES: Creates `idx_sub_region_tier`. | HOW: `models.Index`. | NEXT: Add GIN index on `CellTower`.
        ),  # WHY: Closes `AddIndex("subscriber")`. | DOES: Completes subscriber index op. | HOW: Ends op call. | NEXT: Add GIN index on `CellTower.slice_capabilities`.
        migrations.AddIndex(  # WHY: Adds JSONB GIN index matching `CellTower.Meta`. | DOES: Emits `idx_tower_slices_gin` DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `celltower` and pass `GinIndex`.
            model_name="celltower",  # WHY: Lowercased model name. | DOES: Targets `CellTower`. | HOW: String arg. | NEXT: Pass `GinIndex`.
            index=django.contrib.postgres.indexes.GinIndex(fields=["slice_capabilities"], name="idx_tower_slices_gin"),  # WHY: Speeds JSONB `@>` queries. | DOES: Creates `idx_tower_slices_gin`. | HOW: `GinIndex`. | NEXT: Add BRIN index on `CallDetailRecord.recorded_at`.
        ),  # WHY: Closes `AddIndex("celltower")`. | DOES: Completes tower index op. | HOW: Ends op call. | NEXT: Add BRIN index on `CallDetailRecord`.
        migrations.AddIndex(  # WHY: Adds compact time-series BRIN index matching `CallDetailRecord.Meta`. | DOES: Emits `idx_cdr_recorded_brin` DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `calldetailrecord` and pass `BrinIndex`.
            model_name="calldetailrecord",  # WHY: Lowercased model name. | DOES: Targets `CallDetailRecord`. | HOW: String arg. | NEXT: Pass `BrinIndex`.
            index=django.contrib.postgres.indexes.BrinIndex(fields=["recorded_at"], name="idx_cdr_recorded_brin"),  # WHY: Tiny block-range index for time-series scans. | DOES: Creates `idx_cdr_recorded_brin`. | HOW: `BrinIndex`. | NEXT: Add partial index on `CallDetailRecord` for anomalies.
        ),  # WHY: Closes BRIN `AddIndex`. | DOES: Completes BRIN index op. | HOW: Ends op call. | NEXT: Add conditional partial index `idx_cdr_anomaly_partial`.
        migrations.AddIndex(  # WHY: Adds filtered anomaly index matching `CallDetailRecord.Meta`. | DOES: Emits partial index DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `calldetailrecord` and pass `condition=models.Q(anomaly_flag=True)`.
            model_name="calldetailrecord",  # WHY: Lowercased model name. | DOES: Targets `CallDetailRecord`. | HOW: String arg. | NEXT: Pass partial `models.Index`.
            index=models.Index(condition=models.Q(anomaly_flag=True), fields=["subscriber", "-recorded_at"], name="idx_cdr_anomaly_partial"),  # WHY: Indexes only anomalous rows cleanly. | DOES: Creates `idx_cdr_anomaly_partial`. | HOW: Partial `models.Index`. | NEXT: Add HNSW cosine index on `DomainKnowledgeChunk.embedding`.
        ),  # WHY: Closes partial `AddIndex`. | DOES: Completes partial index op. | HOW: Ends op call. | NEXT: Add HNSW vector index on `DomainKnowledgeChunk`.
        migrations.AddIndex(  # WHY: Adds pgvector cosine HNSW index matching `DomainKnowledgeChunk.Meta`. | DOES: Emits `USING hnsw` DDL. | HOW: `migrations.AddIndex`. | NEXT: Target `domainknowledgechunk` and pass `HnswIndex`.
            model_name="domainknowledgechunk",  # WHY: Lowercased model name. | DOES: Targets `DomainKnowledgeChunk`. | HOW: String arg. | NEXT: Pass `HnswIndex`.
            index=HnswIndex(ef_construction=64, fields=["embedding"], m=16, name="idx_rag_embedding_hnsw", opclasses=["vector_cosine_ops"]),  # WHY: Sub-10ms approximate nearest-neighbor search in Postgres. | DOES: Creates `idx_rag_embedding_hnsw`. | HOW: `HnswIndex`. | NEXT: Close `operations` and move to `apps/insurance/`.
        ),  # WHY: Closes HNSW `AddIndex`. | DOES: Completes `telecom/migrations/0001_initial.py`. | HOW: Ends op call. | NEXT: Complete `apps/insurance/` package files.
    ]  # WHY: Closes `operations`. | DOES: Completes migration class. | HOW: Ends list literal. | NEXT: Build `apps/insurance/` serializers, full CRUD views, admin, and migrations.
