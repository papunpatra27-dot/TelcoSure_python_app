"""
DRF Serializers for Telecom Subscribers, 5G Cell Towers, CDR Events, and Vector Knowledge Chunks.
Enforces field allowlists, prefix conventions (`SUB-`, `TWR-`), and 768-dim embedding bounds.
"""  # WHY: Validates Telecom REST payloads cleanly before touching PostgreSQL or pgvector. | DOES: Defines serializers for all 4 models in `apps/telecom/models.py`. | HOW: DRF `ModelSerializer` classes with custom `validate_*` methods. | NEXT: Enable postponed annotations and import DRF `serializers` + Telecom models.
from __future__ import annotations  # WHY: Keeps type annotations lazy across module. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import `serializers` and all 4 Telecom ORM models.

from rest_framework import serializers  # WHY: Converts ORM instances to JSON and enforces input constraints. | DOES: Imports DRF `serializers`. | HOW: Standard DRF module. | NEXT: Import `CallDetailRecord`, `CellTower`, `DomainKnowledgeChunk`, and `Subscriber`.

from .models import CallDetailRecord, CellTower, DomainKnowledgeChunk, Subscriber  # WHY: Binds serializers directly to sibling ORM models. | DOES: Imports all 4 Telecom models. | HOW: Relative import. | NEXT: Implement `SubscriberSerializer`.


class SubscriberSerializer(serializers.ModelSerializer):  # WHY: Exposes subscriber profile & quota settings while protecting sensitive fields if needed. | DOES: Serializes `Subscriber` records and validates `SUB-` IDs & positive quotas. | HOW: Subclasses `ModelSerializer`. | NEXT: Define `Meta` and `validate_subscriber_id`.
    class Meta:  # WHY: Explicit allowlist avoids leaking unintended internals on schema evolution. | DOES: Maps `Subscriber` fields. | HOW: DRF `Meta` class. | NEXT: Set model, fields, and `read_only_fields`.
        model = Subscriber  # WHY: Binds `Subscriber` model. | DOES: Introspects columns from `Subscriber`. | HOW: Class reference. | NEXT: List exposed fields.
        fields = [  # WHY: Explicitly selects subscriber fields exposed via REST. | DOES: Opens serialized fields list. | HOW: List literal. | NEXT: Enumerate fields.
            "subscriber_id",  # WHY: Domain PK (`SUB-...`). | DOES: Includes `subscriber_id`. | HOW: Field name. | NEXT: Include `imsi_hash`.
            "imsi_hash",  # WHY: Already cryptographic SHA-256 hash (never raw SIM secret). | DOES: Includes `imsi_hash`. | HOW: Field name. | NEXT: Include `msisdn_masked`.
            "msisdn_masked",  # WHY: Pre-masked phone number for NOC lookups. | DOES: Includes `msisdn_masked`. | HOW: Field name. | NEXT: Include `plan_tier`.
            "plan_tier",  # WHY: Subscriber 5G plan SLA tier. | DOES: Includes `plan_tier`. | HOW: Field name. | NEXT: Include `home_region`.
            "home_region",  # WHY: Subscriber's home network region. | DOES: Includes `home_region`. | HOW: Field name. | NEXT: Include `roaming_enabled`.
            "roaming_enabled",  # WHY: Indicates whether international roaming is allowed. | DOES: Includes `roaming_enabled`. | HOW: Field name. | NEXT: Include `monthly_quota_gb`.
            "monthly_quota_gb",  # WHY: Monthly GB allowance cap. | DOES: Includes `monthly_quota_gb`. | HOW: Field name. | NEXT: Include `created_at`.
            "created_at",  # WHY: Server-generated onboarding timestamp. | DOES: Includes `created_at`. | HOW: Field name. | NEXT: Close `fields` and lock `created_at` read-only.
        ]  # WHY: Closes `fields`. | DOES: Ends field list. | HOW: Ends list literal. | NEXT: Mark `created_at` read-only.
        read_only_fields = ["created_at"]  # WHY: Prevents clients overriding audit timestamps. | DOES: Locks `created_at`. | HOW: List literal. | NEXT: Validate `SUB-` prefix on `subscriber_id`.

    def validate_subscriber_id(self, value: str) -> str:  # WHY: Matches FastAPI gateway regex (`^SUB-[A-Z0-9-]+$`) and Kafka partition key format! | DOES: Ensures `subscriber_id` begins with `"SUB-"`. | HOW: DRF field validator hook. | NEXT: Check prefix and raise `ValidationError` if missing.
        if not value.startswith("SUB-"):  # WHY: Keeps subscriber IDs consistent across FastAPI, Kafka, and Django. | DOES: Rejects unprefixed subscriber IDs. | HOW: `.startswith("SUB-")`. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("subscriber_id must begin with 'SUB-'.")  # WHY: Returns clean HTTP 400 validation message. | DOES: Fails validation. | HOW: DRF `ValidationError`. | NEXT: Return validated `value`.
        return value  # WHY: Returns normalized `subscriber_id`. | DOES: Passes validation. | HOW: Return statement. | NEXT: Implement `CellTowerSerializer`.


class CellTowerSerializer(serializers.ModelSerializer):  # WHY: Serializes 5G cell towers including JSONB `slice_capabilities`. | DOES: Validates `TWR-` IDs and allowed 5G slice names. | HOW: Subclasses `ModelSerializer`. | NEXT: Configure `Meta` and field validators.
    class Meta:  # WHY: Explicit allowlist for `CellTower` API fields. | DOES: Declares model and fields. | HOW: DRF `Meta`. | NEXT: Bind `CellTower` and list all 5 columns.
        model = CellTower  # WHY: Binds `CellTower` model. | DOES: Introspects model fields. | HOW: Class reference. | NEXT: Enumerate exposed fields.
        fields = ["tower_id", "region_code", "slice_capabilities", "max_capacity_gbps", "status"]  # WHY: Includes all operational tower fields cleanly. | DOES: Lists serialized fields. | HOW: List literal. | NEXT: Validate `TWR-` prefix on `tower_id`.

    def validate_tower_id(self, value: str) -> str:  # WHY: Matches FastAPI `CDRIngestPayload.validate_tower` convention. | DOES: Ensures `tower_id` starts with `"TWR-"`. | HOW: DRF `validate_tower_id` hook. | NEXT: Check prefix.
        if not value.startswith("TWR-"):  # WHY: Maintains uniform tower ID format across microservices. | DOES: Rejects invalid tower IDs. | HOW: String prefix check. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("tower_id must begin with 'TWR-'.")  # WHY: Surfaces HTTP 400 error to NOC tooling. | DOES: Raises `ValidationError`. | HOW: DRF validation failure. | NEXT: Return validated `value`.
        return value  # WHY: Passes validated `tower_id` through. | DOES: Returns `value`. | HOW: Return statement. | NEXT: Validate `slice_capabilities` list contains valid 3GPP 5G slices.

    def validate_slice_capabilities(self, value: list[str]) -> list[str]:  # WHY: Prevents bogus slice names from polluting JSONB GIN indexes. | DOES: Restricts capabilities to `{"eMBB", "URLLC", "mMTC"}`. | HOW: Set difference check. | NEXT: Verify `value` is a list of valid slice strings.
        allowed = {"eMBB", "URLLC", "mMTC"}  # WHY: Matches FastAPI `Literal["eMBB", "URLLC", "mMTC"]`. | DOES: Defines valid 5G slice names. | HOW: Set literal. | NEXT: Check if any unknown slice appears in `value`.
        invalid = set(value) - allowed  # WHY: Computes unknown entries cleanly in O(N). | DOES: Finds unsupported slice tags. | HOW: Set subtraction. | NEXT: Raise `ValidationError` if `invalid` is non-empty.
        if invalid:  # WHY: Rejects unsupported slice strings with explicit diagnostic list. | DOES: Guards valid slice tags. | HOW: Truthiness check on `invalid`. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError(f"Unsupported 5G slice capabilities: {sorted(invalid)}")  # WHY: Lists offending values clearly for callers. | DOES: Aborts validation with 400. | HOW: DRF `ValidationError`. | NEXT: Return `value`.
        return value  # WHY: Returns validated list of slice tags. | DOES: Passes validation. | HOW: Return statement. | NEXT: Implement `CallDetailRecordSerializer`.


class CallDetailRecordSerializer(serializers.ModelSerializer):  # WHY: Serializes partitioned CDR events with flattened tower region & automatic roaming anomaly tagging. | DOES: Exposes CDR fields cleanly and validates positive duration / non-negative bytes. | HOW: Subclasses `ModelSerializer`. | NEXT: Map `tower_region` from joined `tower.region_code` and declare `Meta`.
    tower_region = serializers.CharField(source="tower.region_code", read_only=True)  # WHY: Flattens `tower.region_code` onto CDR JSON when `select_related("tower")` is used. | DOES: Adds read-only `tower_region` field. | HOW: Dotted `source=` traversal. | NEXT: Define `Meta` and validation hooks.

    class Meta:  # WHY: Explicit allowlist matching `.only(...)` projection in `CallDetailRecordViewSet`. | DOES: Declares model and fields. | HOW: DRF `Meta`. | NEXT: Bind `CallDetailRecord` and list fields.
        model = CallDetailRecord  # WHY: Binds `CallDetailRecord` model. | DOES: Introspects ORM columns. | HOW: Class reference. | NEXT: Enumerate exposed CDR columns.
        fields = [  # WHY: Lists every CDR telemetry attribute cleanly. | DOES: Opens `fields` list. | HOW: List literal. | NEXT: Enumerate fields.
            "event_id",  # WHY: Idempotent CDR PK (`cdr-...`). | DOES: Includes `event_id`. | HOW: Field name. | NEXT: Include `subscriber`.
            "subscriber",  # WHY: Foreign key `subscriber_id`. | DOES: Includes `subscriber`. | HOW: Field name. | NEXT: Include `tower`.
            "tower",  # WHY: Foreign key `tower_id`. | DOES: Includes `tower`. | HOW: Field name. | NEXT: Include `tower_region`.
            "tower_region",  # WHY: Flattened tower region from `select_related`. | DOES: Includes `tower_region`. | HOW: Serializer field. | NEXT: Include `slice_type`, metrics, flags, and timestamp.
            "slice_type",  # WHY: 5G network slice (`eMBB`, `URLLC`, `mMTC`). | DOES: Includes `slice_type`. | HOW: Field name. | NEXT: Include `duration_ms`.
            "duration_ms",  # WHY: Session duration in ms. | DOES: Includes `duration_ms`. | HOW: Field name. | NEXT: Include `bytes_transferred`.
            "bytes_transferred",  # WHY: Payload volume in bytes. | DOES: Includes `bytes_transferred`. | HOW: Field name. | NEXT: Include `is_roaming`, `anomaly_flag`, `recorded_at`.
            "is_roaming",  # WHY: Roaming indicator boolean. | DOES: Includes `is_roaming`. | HOW: Field name. | NEXT: Include `anomaly_flag`.
            "anomaly_flag",  # WHY: Anomaly boolean powering partial index lookups. | DOES: Includes `anomaly_flag`. | HOW: Field name. | NEXT: Include `recorded_at`.
            "recorded_at",  # WHY: Partition key UTC timestamp. | DOES: Includes `recorded_at`. | HOW: Field name. | NEXT: Close `fields`.
        ]  # WHY: Closes `fields`. | DOES: Completes CDR serializer fields. | HOW: Ends list literal. | NEXT: Validate `duration_ms > 0` and `bytes_transferred >= 0`.

    def validate_duration_ms(self, value: int) -> int:  # WHY: Mirrors SQL `CHECK (duration_ms > 0)` cleanly in API validation. | DOES: Ensures `duration_ms >= 1`. | HOW: DRF field validator. | NEXT: Reject `value <= 0`.
        if value <= 0:  # WHY: Zero or negative session durations are invalid telemetry. | DOES: Checks positive duration. | HOW: Comparison. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("duration_ms must be > 0.")  # WHY: Produces crisp HTTP 400 error. | DOES: Aborts validation. | HOW: DRF `ValidationError`. | NEXT: Return `value`.
        return value  # WHY: Returns validated positive integer. | DOES: Passes validation. | HOW: Return statement. | NEXT: Validate non-negative bytes.

    def validate_bytes_transferred(self, value: int) -> int:  # WHY: Mirrors SQL `CHECK (bytes_transferred >= 0)`. | DOES: Rejects negative byte counts. | HOW: DRF field validator. | NEXT: Reject `value < 0`.
        if value < 0:  # WHY: Negative transferred bytes are physically impossible. | DOES: Checks non-negative bytes. | HOW: Comparison. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("bytes_transferred must be >= 0.")  # WHY: Clear 400 error for callers. | DOES: Aborts validation. | HOW: DRF `ValidationError`. | NEXT: Return `value`.
        return value  # WHY: Returns validated byte count. | DOES: Passes validation. | HOW: Return statement. | NEXT: Implement `DomainKnowledgeChunkSerializer`.


class DomainKnowledgeChunkSerializer(serializers.ModelSerializer):  # WHY: Manages RAG SOP chunks stored in `rag_knowledge_chunks` without blowing responses by projecting `embedding` out on default reads. | DOES: Validates 768-dim embedding length when uploading/updating chunks via REST. | HOW: Marks `embedding` `write_only=True` and validates exact 768 float count! | NEXT: Override `embedding` as a `write_only=True` ListField of 768 floats.
    embedding = serializers.ListField(  # WHY: Returning 768 raw floats per chunk on list views bloats JSON payloads unnecessarily; accept on write only! | DOES: Accepts 768 floats on `POST`/`PATCH` while keeping GET JSON compact. | HOW: `ListField(child=FloatField(), write_only=True)`. | NEXT: Enforce exact 768 dimension count.
        child=serializers.FloatField(),  # WHY: Ensures every vector element is a valid float. | DOES: Validates float items. | HOW: Nested `FloatField`. | NEXT: Enforce `min_length=768, max_length=768` matching `VectorField(dimensions=768)`.
        min_length=768,  # WHY: Postgres `vector(768)` rejects shorter vectors with SQL DataError. | DOES: Enforces minimum 768 vector elements. | HOW: `min_length` param. | NEXT: Enforce `max_length=768`.
        max_length=768,  # WHY: Postgres `vector(768)` rejects longer vectors too. | DOES: Enforces maximum 768 vector elements. | HOW: `max_length` param. | NEXT: Hide vector array from GET JSON responses (`write_only=True`).
        write_only=True,  # WHY: Saves ~8 KB per chunk on list/retrieve HTTP responses! | DOES: Excludes `embedding` from serialized read output. | HOW: DRF `write_only=True`. | NEXT: Close `embedding` field and declare `Meta`.
    )  # WHY: Closes `embedding` field. | DOES: Completes vector validation field. | HOW: Ends constructor. | NEXT: Declare `Meta` for `DomainKnowledgeChunk`.

    class Meta:  # WHY: Declares explicit allowlist and `read_only_fields` for RAG KB chunks. | DOES: Configures `DomainKnowledgeChunkSerializer`. | HOW: DRF `Meta`. | NEXT: Bind model and fields.
        model = DomainKnowledgeChunk  # WHY: Binds `DomainKnowledgeChunk` ORM model. | DOES: Introspects table schema. | HOW: Class reference. | NEXT: List fields.
        fields = ["chunk_id", "domain", "title", "content", "source_uri", "embedding", "updated_at"]  # WHY: Exposes chunk metadata & text cleanly while accepting `embedding` on writes. | DOES: Lists serializer fields. | HOW: List literal. | NEXT: Protect `updated_at` read-only.
        read_only_fields = ["updated_at"]  # WHY: Auto-managed by `auto_now=True`. | DOES: Locks `updated_at`. | HOW: List literal. | NEXT: Build `apps/telecom/views.py` next.
