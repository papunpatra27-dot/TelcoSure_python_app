from __future__ import annotations  # WHY: Keep annotations lazy cleanly. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import Django `admin` and Insurance models.

from django.contrib import admin  # WHY: Registers Insurance models into `/admin/`. | DOES: Imports `django.contrib.admin`. | HOW: Django admin framework. | NEXT: Import `InsuranceClaim` and `InsurancePolicy`.

from .models import InsuranceClaim, InsurancePolicy  # WHY: Binds admin panels to sibling ORM models. | DOES: Imports Insurance models. | HOW: Relative import. | NEXT: Register `InsurancePolicyAdmin` and `InsuranceClaimAdmin`.


@admin.register(InsurancePolicy)  # WHY: Mounts `InsurancePolicy` management UI in `/admin/`. | DOES: Registers `InsurancePolicyAdmin`. | HOW: Class decorator. | NEXT: Configure columns, filters, and search.
class InsurancePolicyAdmin(admin.ModelAdmin):  # WHY: Gives underwriters a searchable back-office view of policy limits & dates. | DOES: Configures `InsurancePolicy` admin panel. | HOW: Subclasses `admin.ModelAdmin`. | NEXT: Set `list_display`, `list_filter`, and `search_fields`.
    list_display = ("policy_id", "subscriber_id", "product_line", "coverage_limit_usd", "deductible_usd", "active", "effective_until")  # WHY: Displays key contract terms cleanly. | DOES: Sets visible columns. | HOW: Tuple of fields. | NEXT: Filter by `product_line` and `active` hitting `idx_policy_line_active`.
    list_filter = ("product_line", "active")  # WHY: Adds right-hand filter sidebar. | DOES: Filters policies. | HOW: Tuple of fields. | NEXT: Search by `policy_id` and `subscriber_id`.
    search_fields = ("policy_id", "subscriber_id")  # WHY: Fast indexed lookup by ID. | DOES: Configures admin search bar. | HOW: Tuple of fields. | NEXT: Register `InsuranceClaimAdmin`.


@admin.register(InsuranceClaim)  # WHY: Mounts `InsuranceClaim` triage panel in `/admin/`. | DOES: Registers `InsuranceClaimAdmin`. | HOW: Class decorator. | NEXT: Configure `list_select_related` & `raw_id_fields` for scalable claim queues.
class InsuranceClaimAdmin(admin.ModelAdmin):  # WHY: Lets adjusters/SIU inspect claims, Temporal IDs, and Mongo evidence pointers cleanly. | DOES: Configures `InsuranceClaim` admin panel. | HOW: Uses `list_select_related` and `raw_id_fields`. | NEXT: Set display columns, filters, search, and read-only audit fields.
    list_display = ("claim_id", "policy_id", "claim_type", "claimed_amount_usd", "fraud_risk_score", "status", "temporal_workflow_id", "created_at")  # WHY: Shows queue state and risk score at a glance. | DOES: Sets visible columns. | HOW: Tuple of field names. | NEXT: Filter by `status` and `claim_type`.
    list_filter = ("status", "claim_type")  # WHY: Maps straight onto `idx_claim_status_created`. | DOES: Adds sidebar filters. | HOW: Tuple of fields. | NEXT: Enable search across IDs & summaries.
    search_fields = ("claim_id", "policy__policy_id", "temporal_workflow_id", "incident_summary")  # WHY: Fast lookup by claim, policy, or Temporal workflow ID. | DOES: Configures search bar. | HOW: Tuple of lookups. | NEXT: Use `raw_id_fields` and `list_select_related` to avoid slow policy dropdowns.
    raw_id_fields = ("policy",)  # WHY: Scales cleanly when hundreds of thousands of policies exist. | DOES: Replaces FK dropdown with ID input. | HOW: Single-element tuple. | NEXT: Join `policy` in list queries.
    list_select_related = ("policy",)  # WHY: Eliminates N+1 queries on admin claim list. | DOES: Pre-joins `policy`. | HOW: Single-element tuple. | NEXT: Lock `created_at` read-only.
    readonly_fields = ("created_at",)  # WHY: Audit timestamp stays immutable. | DOES: Renders `created_at` read-only. | HOW: Single-element tuple. | NEXT: Create `apps/insurance/migrations/__init__.py` and `0001_initial.py`.
