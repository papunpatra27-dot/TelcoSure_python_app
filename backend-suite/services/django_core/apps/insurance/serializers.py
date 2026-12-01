"""
DRF Serializers for Insurance Policies and Claims with RBAC field filtering.
"""  # WHY: Separates policy/claim validation from ViewSets and masks `internal_reserve_usd` for non-underwriters! | DOES: Defines `InsurancePolicySerializer` and `InsuranceClaimSerializer`. | HOW: DRF `ModelSerializer` classes with `to_representation` RBAC masking. | NEXT: Enable postponed annotations and import DRF + permissions + models.
from __future__ import annotations  # WHY: Keep type annotations lazy across module. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import `serializers`, `extract_request_role`, `InsuranceClaim`, and `InsurancePolicy`.

from rest_framework import serializers  # WHY: Converts Insurance models cleanly to/from validated JSON. | DOES: Imports DRF `serializers`. | HOW: Standard DRF import. | NEXT: Import `extract_request_role` from `apps.core.permissions`.

from apps.core.permissions import extract_request_role  # WHY: Lets `to_representation` redact `internal_reserve_usd` based on caller RBAC role! | DOES: Imports role extraction helper. | HOW: Package import from `apps.core`. | NEXT: Import sibling `InsuranceClaim` and `InsurancePolicy`.

from .models import InsuranceClaim, InsurancePolicy  # WHY: Binds serializers directly to ORM models. | DOES: Imports `InsuranceClaim` and `InsurancePolicy`. | HOW: Relative import. | NEXT: Define `InsurancePolicySerializer`.


class InsurancePolicySerializer(serializers.ModelSerializer):  # WHY: Validates underwriting dates, coverage ceilings, and `POL-` format before DB saves. | DOES: Serializes `InsurancePolicy` records and validates effective date ordering + positive limits. | HOW: Subclasses `ModelSerializer`. | NEXT: Configure `Meta` and validation hooks.
    class Meta:  # WHY: Explicit allowlist of underwriting columns. | DOES: Maps `InsurancePolicy` fields. | HOW: DRF `Meta`. | NEXT: Bind model and fields.
        model = InsurancePolicy  # WHY: Binds `InsurancePolicy` ORM model. | DOES: Introspects table schema. | HOW: Class reference. | NEXT: List all 8 fields.
        fields = [  # WHY: Exposes full policy underwriting contract fields cleanly. | DOES: Opens `fields` list. | HOW: List literal. | NEXT: Enumerate fields.
            "policy_id",  # WHY: Domain PK (`POL-...`). | DOES: Includes `policy_id`. | HOW: Field name. | NEXT: Include `subscriber_id`.
            "subscriber_id",  # WHY: Links policy to subscriber (`SUB-...`). | DOES: Includes `subscriber_id`. | HOW: Field name. | NEXT: Include `product_line`.
            "product_line",  # WHY: Product category (`AUTO`, `HEALTH`, `CYBER_TELECOM`, `PROPERTY`). | DOES: Includes `product_line`. | HOW: Field name. | NEXT: Include `coverage_limit_usd`, `deductible_usd`, `active`, `effective_from`, `effective_until`.
            "coverage_limit_usd",  # WHY: Coverage cap in USD. | DOES: Includes `coverage_limit_usd`. | HOW: Field name. | NEXT: Include `deductible_usd`.
            "deductible_usd",  # WHY: Policyholder deductible in USD. | DOES: Includes `deductible_usd`. | HOW: Field name. | NEXT: Include `active`.
            "active",  # WHY: Active policy toggle. | DOES: Includes `active`. | HOW: Field name. | NEXT: Include effective dates.
            "effective_from",  # WHY: Policy start date. | DOES: Includes `effective_from`. | HOW: Field name. | NEXT: Include `effective_until`.
            "effective_until",  # WHY: Policy expiry date. | DOES: Includes `effective_until`. | HOW: Field name. | NEXT: Close `fields`.
        ]  # WHY: Closes `fields`. | DOES: Ends policy fields list. | HOW: Ends list literal. | NEXT: Validate `POL-` ID prefix and date ranges.

    def validate_policy_id(self, value: str) -> str:  # WHY: Aligns with FastAPI regex `^POL-[A-Z0-9]{6,20}$` and gRPC `is_active` prefix check! | DOES: Ensures `policy_id` starts with `"POL-"`. | HOW: DRF field validator. | NEXT: Check prefix.
        if not value.startswith("POL-"):  # WHY: Prevents inconsistent policy identifiers across microservices. | DOES: Rejects unprefixed policy IDs. | HOW: String prefix check. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("policy_id must begin with 'POL-'.")  # WHY: Clear 400 validation error. | DOES: Aborts validation. | HOW: DRF `ValidationError`. | NEXT: Return `value`.
        return value  # WHY: Passes validated `policy_id` forward. | DOES: Returns `value`. | HOW: Return statement. | NEXT: Validate `effective_until > effective_from` and `deductible <= coverage_limit`.

    def validate(self, attrs: dict) -> dict:  # WHY: Cross-field invariants catch bad underwriting contracts (`effective_until < effective_from` or `deductible > coverage_limit`). | DOES: Enforces date ordering and deductible ceiling checks. | HOW: DRF object-level `validate(attrs)`. | NEXT: Resolve merged effective dates & limits (supporting `PATCH` partial updates cleanly!).
        start = attrs.get("effective_from", getattr(self.instance, "effective_from", None))  # WHY: On `PATCH`, unchanged fields live on `self.instance` rather than `attrs`! | DOES: Resolves effective start date across create & partial update. | HOW: `attrs.get(..., getattr(self.instance, ...))`. | NEXT: Resolve `effective_until`.
        end = attrs.get("effective_until", getattr(self.instance, "effective_until", None))  # WHY: Supports partial `PATCH` updates cleanly. | DOES: Resolves effective end date. | HOW: Safe lookup. | NEXT: Verify `end > start`.
        if start and end and end <= start:  # WHY: A policy cannot expire before or on the day it starts. | DOES: Rejects invalid coverage window. | HOW: Date comparison. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("effective_until must be after effective_from.")  # WHY: Returns clean HTTP 400 error. | DOES: Fails validation. | HOW: DRF `ValidationError`. | NEXT: Check `deductible_usd <= coverage_limit_usd`.
        limit = attrs.get("coverage_limit_usd", getattr(self.instance, "coverage_limit_usd", None))  # WHY: Resolves coverage ceiling across create/patch. | DOES: Gets coverage limit. | HOW: Safe lookup. | NEXT: Resolve deductible.
        deductible = attrs.get("deductible_usd", getattr(self.instance, "deductible_usd", None))  # WHY: Resolves deductible across create/patch. | DOES: Gets deductible. | HOW: Safe lookup. | NEXT: Ensure deductible never exceeds coverage limit.
        if limit is not None and deductible is not None and deductible > limit:  # WHY: A $50,000 deductible on a $10,000 policy is nonsensical! | DOES: Rejects deductible exceeding coverage limit. | HOW: Numeric comparison. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("deductible_usd cannot exceed coverage_limit_usd.")  # WHY: Clean HTTP 400 error. | DOES: Aborts validation. | HOW: DRF `ValidationError`. | NEXT: Return validated `attrs`.
        return attrs  # WHY: Hands validated payload to `.create()`/`.update()`. | DOES: Returns `attrs`. | HOW: Return statement. | NEXT: Define `InsuranceClaimSerializer` with RBAC field masking.


class InsuranceClaimSerializer(serializers.ModelSerializer):  # WHY: Exposes claims CRUD cleanly while enforcing `internal_reserve_usd` & `fraud_risk_score` RBAC masking! | DOES: Serializes claims with joined policy metadata and role-redacted confidential fields. | HOW: Overrides `to_representation` using `extract_request_role(request)`. | NEXT: Map nested policy fields and `policy_id` write support.
    policy_product_line = serializers.CharField(source="policy.product_line", read_only=True)  # WHY: Flattens policy product line into claim payload. | DOES: Reads `claim.policy.product_line`. | HOW: Dotted `source=`. | NEXT: Map `coverage_limit_usd`.
    coverage_limit_usd = serializers.DecimalField(  # WHY: Surfaces policy coverage ceiling directly on claim detail/list rows. | DOES: Maps `policy.coverage_limit_usd` read-only. | HOW: DRF `DecimalField`. | NEXT: Pass `source`, precision, and `read_only=True`.
        source="policy.coverage_limit_usd", max_digits=12, decimal_places=2, read_only=True  # WHY: Aligns `(12,2)` precision with model field. | DOES: Reads joined policy ceiling. | HOW: Dotted `source=`. | NEXT: Close `coverage_limit_usd` field and add writable `policy_id` FK input.
    )  # WHY: Closes `coverage_limit_usd` field. | DOES: Completes nested decimal field. | HOW: Ends constructor. | NEXT: Declare `policy_id` `PrimaryKeyRelatedField` so callers send `"policy_id": "POL-..."`.
    policy_id = serializers.PrimaryKeyRelatedField(  # WHY: Matching `"policy_id"` in FastAPI/GraphQL avoids confusing clients with `"policy"` vs `"policy_id"`! | DOES: Accepts `"policy_id"` FK string on create and outputs `"policy_id"` on read. | HOW: Maps `source="policy"` onto `InsurancePolicy.objects.all()`. | NEXT: Set `source="policy"` and queryset.
        source="policy", queryset=InsurancePolicy.objects.all()  # WHY: Validates FK existence cleanly (`400` if `POL-...` doesn't exist!). | DOES: Binds `"policy_id"` to `claim.policy`. | HOW: `PrimaryKeyRelatedField`. | NEXT: Close `policy_id` and declare `Meta`.
    )  # WHY: Closes `policy_id` field. | DOES: Completes writable FK mapping. | HOW: Ends constructor. | NEXT: Declare `Meta` listing all claim fields.

    class Meta:  # WHY: Explicit allowlist guarantees schema stability. | DOES: Configures `InsuranceClaimSerializer`. | HOW: DRF `Meta`. | NEXT: Bind model, fields, and `read_only_fields`.
        model = InsuranceClaim  # WHY: Binds `InsuranceClaim` model. | DOES: Introspects columns & choices. | HOW: Class reference. | NEXT: Enumerate exposed fields.
        fields = [  # WHY: Lists every claim field cleanly; sensitive fields (`internal_reserve_usd`) are masked dynamically in `to_representation`! | DOES: Opens `fields` list. | HOW: List literal. | NEXT: List fields.
            "claim_id",  # WHY: Domain PK (`CLM-...`). | DOES: Includes `claim_id`. | HOW: Field name. | NEXT: Include `policy_id`, nested policy fields, financials, status, workflow pointers, and timestamps.
            "policy_id",  # WHY: FK ID to `InsurancePolicy`. | DOES: Includes `policy_id`. | HOW: Custom `PrimaryKeyRelatedField`. | NEXT: Include `policy_product_line`.
            "policy_product_line",  # WHY: Joined product line. | DOES: Includes `policy_product_line`. | HOW: Serializer field. | NEXT: Include `coverage_limit_usd`.
            "coverage_limit_usd",  # WHY: Joined policy limit. | DOES: Includes `coverage_limit_usd`. | HOW: Serializer field. | NEXT: Include `claim_type`.
            "claim_type",  # WHY: Claim category. | DOES: Includes `claim_type`. | HOW: Field name. | NEXT: Include `claimed_amount_usd`.
            "claimed_amount_usd",  # WHY: Requested USD amount. | DOES: Includes `claimed_amount_usd`. | HOW: Field name. | NEXT: Include `internal_reserve_usd`.
            "internal_reserve_usd",  # WHY: Actuarial reserve (masked unless `platform_admin` or `underwriter_lead`!). | DOES: Includes `internal_reserve_usd`. | HOW: Field name. | NEXT: Include `fraud_risk_score`.
            "fraud_risk_score",  # WHY: Fraud probability (masked for `customer_readonly`). | DOES: Includes `fraud_risk_score`. | HOW: Field name. | NEXT: Include `status`, evidence/workflow pointers, summary, and timestamp.
            "status",  # WHY: Adjudication status enum. | DOES: Includes `status`. | HOW: Field name. | NEXT: Include `mongo_evidence_bundle_id`.
            "mongo_evidence_bundle_id",  # WHY: MongoDB evidence doc ID pointer. | DOES: Includes `mongo_evidence_bundle_id`. | HOW: Field name. | NEXT: Include `temporal_workflow_id`.
            "temporal_workflow_id",  # WHY: Temporal workflow ID correlation. | DOES: Includes `temporal_workflow_id`. | HOW: Field name. | NEXT: Include `incident_summary` & `created_at`.
            "incident_summary",  # WHY: Incident description used by adjusters & RAG agents. | DOES: Includes `incident_summary`. | HOW: Field name. | NEXT: Include `created_at`.
            "created_at",  # WHY: Cursor pagination & audit timestamp. | DOES: Includes `created_at`. | HOW: Field name. | NEXT: Close `fields`.
        ]  # WHY: Closes `fields`. | DOES: Completes `Meta.fields`. | HOW: Ends list literal. | NEXT: Lock `created_at` read-only.
        read_only_fields = ["created_at"]  # WHY: Prevents forging creation timestamps. | DOES: Locks `created_at`. | HOW: List literal. | NEXT: Validate `claimed_amount_usd > 0` and enforce RBAC masking in `to_representation`.

    def validate_claimed_amount_usd(self, value):  # WHY: Prevents zero or negative fraudulent claim submissions. | DOES: Ensures `claimed_amount_usd > 0`. | HOW: DRF field validator. | NEXT: Check `value <= 0`.
        if value <= 0:  # WHY: Claims must request a positive payout. | DOES: Checks numeric positivity. | HOW: Comparison. | NEXT: Raise `ValidationError`.
            raise serializers.ValidationError("claimed_amount_usd must be > 0.")  # WHY: Crisp HTTP 400 error. | DOES: Fails validation. | HOW: DRF `ValidationError`. | NEXT: Return `value`.
        return value  # WHY: Returns positive decimal amount. | DOES: Passes validation. | HOW: Return statement. | NEXT: Implement RBAC field masking in `to_representation`.

    def to_representation(self, instance) -> dict:  # WHY: Enforces exact parity with FastAPI/GraphQL field-level RBAC redaction across roles! | DOES: Serializes claim dict, then redacts `internal_reserve_usd` and `fraud_risk_score` for unprivileged roles. | HOW: Reads `request` from `self.context` and calls `extract_request_role(request)`. | NEXT: Render base dict via `super().to_representation(instance)`.
        data = super().to_representation(instance)  # WHY: Builds standard serialized dict first. | DOES: Converts `instance` to JSON-ready dict. | HOW: Calls parent `to_representation`. | NEXT: Inspect caller RBAC role from request context if available.
        request = self.context.get("request")  # WHY: ViewSets pass `{"request": request}` in serializer context automatically; unit tests might pass `context={}`! | DOES: Fetches `request` safely. | HOW: `.get("request")`. | NEXT: If `request` exists, apply role-based redaction.
        if request is not None:  # WHY: Keeps standalone serializer unit calls clean while enforcing RBAC on all HTTP requests! | DOES: Guards RBAC redaction check. | HOW: Identity check against `None`. | NEXT: Resolve caller role via `extract_request_role`.
            role = extract_request_role(request)  # WHY: Uses the single source-of-truth fail-closed role parser. | DOES: Resolves RBAC role string. | HOW: Calls `extract_request_role`. | NEXT: Redact `internal_reserve_usd` unless `platform_admin` or `underwriter_lead`.
            if role not in ("platform_admin", "underwriter_lead"):  # WHY: Adjusters and customers must never inspect internal actuarial reserves! | DOES: Redacts `internal_reserve_usd`. | HOW: Tuple membership check. | NEXT: Replace field value with `"[REDACTED_BY_RBAC]"`.
                data["internal_reserve_usd"] = "[REDACTED_BY_RBAC]"  # WHY: Preserves stable JSON keys while hiding sensitive financial figures! | DOES: Masks reserve field. | HOW: Dict write. | NEXT: Also redact `fraud_risk_score` from `customer_readonly`.
            if role == "customer_readonly":  # WHY: Policyholders shouldn't see internal fraud model scores on their portal! | DOES: Redacts `fraud_risk_score` for customers. | HOW: Equality check. | NEXT: Replace `fraud_risk_score` with `"[REDACTED_BY_RBAC]"`.
                data["fraud_risk_score"] = "[REDACTED_BY_RBAC]"  # WHY: Prevents fraudsters from probing exact threshold cutoffs (`0.35`, `0.70`)! | DOES: Masks fraud score. | HOW: Dict write. | NEXT: Return masked `data` dict.
        return data  # WHY: Completes RBAC-filtered JSON serialization. | DOES: Returns `data` dict. | HOW: Return statement. | NEXT: Upgrade `apps/insurance/views.py` next to use full CRUD + Celery + `@action` workflows!
