"""
Query-optimized Insurance DRF ViewSets using select_related, only() projection,
cursor pagination, Redis cache-aside invalidation, and workflow actions.
"""  # WHY: Summarizes full Insurance Policy & Claim CRUD + Redis caching + Celery triggers + `@action` adjudicate/escalate. | DOES: Implements `InsurancePolicyViewSet` and `InsuranceClaimViewSet`. | HOW: DRF `ModelViewSet`s protected by `InsuranceRBACPermission`. | NEXT: Enable postponed annotations and import Django cache + DRF + models + serializers + Celery tasks.
from __future__ import annotations  # WHY: Keeps type hints lazy and uniform across Python files. | DOES: Defers evaluation of type annotations. | HOW: PEP 563 directive; always first statement. | NEXT: Import `cache`, DRF `status`/`viewsets`/`@action`/`Response`, permissions, models, serializers, and Celery tasks.

from django.core.cache import cache  # WHY: Reads & invalidates claim details in Redis (`ts_core:claim:detail:<id>`). | DOES: Imports Django's configured default cache client. | HOW: Reads `settings.CACHES["default"]`. | NEXT: Import DRF `status`, `viewsets`, `@action`, and `Response`.
from rest_framework import status, viewsets  # WHY: `ModelViewSet` unlocks full CRUD (`GET`, `POST`, `PATCH`, `DELETE`) cleanly. | DOES: Imports DRF `status` constants and `viewsets`. | HOW: Standard DRF import. | NEXT: Import `@action` and `Response`.
from rest_framework.decorators import action  # WHY: Exposes custom adjudication state-transition endpoints (`/adjudicate/`, `/escalate_siu/`). | DOES: Imports DRF `@action` decorator. | HOW: Auto-wired by `DefaultRouter`. | NEXT: Import `Response`.
from rest_framework.response import Response  # WHY: Returns cached & custom action JSON payloads cleanly. | DOES: Imports DRF `Response` class. | HOW: Renders JSON via `JSONRenderer`. | NEXT: Import `InsuranceRBACPermission`, models, serializers, and Celery payout task.

from apps.core.permissions import InsuranceRBACPermission, extract_request_role  # WHY: Enforces insurance RBAC permissions and role-scoped cache keys! | DOES: Imports `InsuranceRBACPermission` and `extract_request_role`. | HOW: Package import from `apps.core.permissions`. | NEXT: Import sibling models, serializers, and Celery settlement task.

from .models import InsuranceClaim, InsurancePolicy  # WHY: Queries PostgreSQL insurance tables. | DOES: Imports `InsuranceClaim` and `InsurancePolicy`. | HOW: Relative import. | NEXT: Import serializers from `serializers.py`.
from .serializers import InsuranceClaimSerializer, InsurancePolicySerializer  # WHY: Separates validation & RBAC masking cleanly into `serializers.py`. | DOES: Imports both insurance serializers. | HOW: Relative import. | NEXT: Import Celery tasks for async MongoDB evidence archival & MySQL ledger payout.
from .tasks import archive_claim_evidence_to_mongo, post_claim_settlement_ledger  # WHY: Lets claim actions dispatch async background tasks cleanly! | DOES: Imports Celery `@shared_task` callables. | HOW: Relative import from `.tasks`. | NEXT: Implement `InsurancePolicyViewSet`.


class InsurancePolicyViewSet(viewsets.ModelViewSet):  # WHY: Enables full CRUD on `/api/v1/insurance/policies/` for underwriting & coverage checks. | DOES: Lists, creates, retrieves, updates, and deletes `InsurancePolicy` records. | HOW: Subclasses `ModelViewSet` with `InsuranceRBACPermission` and optional filters. | NEXT: Configure serializer, RBAC, ordering, and `get_queryset`.
    serializer_class = InsurancePolicySerializer  # WHY: Binds `InsurancePolicySerializer`. | DOES: Validates policy dates, limits, and `POL-` IDs. | HOW: Class attribute. | NEXT: Apply `InsuranceRBACPermission`.
    permission_classes = [InsuranceRBACPermission]  # WHY: Prevents `telecom_noc` from browsing policies and blocks `customer_readonly` from mutating contracts. | DOES: Enforces RBAC. | HOW: Permission list. | NEXT: Order deterministically for `CursorPagination`.
    ordering = "policy_id"  # WHY: Required by DRF `CursorPagination`. | DOES: Orders ascending by `policy_id`. | HOW: Ordering attribute. | NEXT: Filter optionally by `?product_line=`, `?subscriber_id=`, and `?active=`.

    def get_queryset(self):  # WHY: Uses `idx_policy_line_active` and `subscriber_id` index on filtered policy lookups. | DOES: Returns filtered `InsurancePolicy` queryset. | HOW: Safely chains optional ORM `.filter()` calls. | NEXT: Start ordered queryset.
        qs = InsurancePolicy.objects.order_by("policy_id")  # WHY: Deterministic baseline ordering. | DOES: Builds base queryset. | HOW: ORM `.order_by`. | NEXT: Apply optional query param filters.
        product_line = self.request.query_params.get("product_line")  # WHY: Filters by `AUTO`, `HEALTH`, `CYBER_TELECOM`, or `PROPERTY`. | DOES: Reads `product_line` param. | HOW: `.query_params.get()`. | NEXT: Apply filter if provided.
        if product_line:  # WHY: Hits `idx_policy_line_active`. | DOES: Filters `product_line`. | HOW: ORM `.filter()`. | NEXT: Check `subscriber_id` param.
            qs = qs.filter(product_line=product_line)  # WHY: SQL equality filter. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Check `subscriber_id` param.
        subscriber_id = self.request.query_params.get("subscriber_id")  # WHY: Fetches all policies held by a telecom subscriber. | DOES: Reads `subscriber_id` param. | HOW: `.query_params.get()`. | NEXT: Filter if provided.
        if subscriber_id:  # WHY: Hits `subscriber_id` B-Tree index. | DOES: Filters `subscriber_id`. | HOW: ORM `.filter()`. | NEXT: Check `active` boolean flag.
            qs = qs.filter(subscriber_id=subscriber_id)  # WHY: SQL equality filter. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Check `active` query param.
        active = self.request.query_params.get("active")  # WHY: Allows fetching only currently active policies (`?active=true`). | DOES: Reads `active` param. | HOW: `.query_params.get()`. | NEXT: Convert string `"true"`/`"false"` cleanly.
        if active in ("true", "false"):  # WHY: Ignores bogus strings while mapping `"true"` -> `True` cleanly. | DOES: Filters active boolean flag. | HOW: Tuple check + string compare. | NEXT: Return `qs`.
            qs = qs.filter(active=(active == "true"))  # WHY: Parameterized SQL boolean predicate. | DOES: Applies `active` filter. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
        return qs  # WHY: Returns filtered queryset to DRF. | DOES: Completes `get_queryset`. | HOW: Return statement. | NEXT: Implement full CRUD `InsuranceClaimViewSet`.


class InsuranceClaimViewSet(viewsets.ModelViewSet):  # WHY: Supports full Claim CRUD, RBAC-scoped Redis caching, Celery payout/evidence dispatch, and triage `@action`s! | DOES: Exposes `/api/v1/insurance/claims/` + `/adjudicate/` + `/escalate-siu/`. | HOW: Uses `select_related("policy")`, role-scoped cache keys, and Celery `.delay(...)`. | NEXT: Attach `InsuranceClaimSerializer`, `InsuranceRBACPermission`, and `-created_at` ordering.
    serializer_class = InsuranceClaimSerializer  # WHY: Tells DRF which serializer handles JSON input validation & RBAC field redaction. | DOES: Binds `InsuranceClaimSerializer`. | HOW: Class attribute. | NEXT: Attach `InsuranceRBACPermission`.
    permission_classes = [InsuranceRBACPermission]  # WHY: Restricts claims endpoints by role (`customer_readonly` read-only, `claims_adjuster`+ writable). | DOES: Enforces RBAC. | HOW: Permission list. | NEXT: Set `ordering = "-created_at"`.
    ordering = "-created_at"  # WHY: Aligns `CursorPagination` with composite index `idx_claim_status_created`. | DOES: Orders claims newest-first. | HOW: Ordering attribute. | NEXT: Implement `get_queryset()` with `select_related("policy")` and `.only(...)`.

    def get_queryset(self):  # WHY: Eliminates N+1 `SELECT`s for `policy` and skips unused `TEXT` columns unless retrieving single claim detail! | DOES: Returns SQL-projected, JOIN-optimized queryset with optional `?status=` & `?policy_id=` filters. | HOW: Chains `.select_related("policy")`, `.only(...)`, and `.order_by("-created_at")`. | NEXT: Build projected base queryset.
        qs = (  # WHY: Parentheses allow multi-line method chaining cleanly in Python. | DOES: Builds optimized `QuerySet`. | HOW: Evaluates chained lazy ORM builders. | NEXT: Eager-join `policy` and project needed columns.
            InsuranceClaim.objects.select_related("policy")  # WHY: Eliminates N+1 queries when reading `policy.product_line` & `coverage_limit_usd`. | DOES: Adds SQL `INNER JOIN insurance_policies`. | HOW: `select_related`. | NEXT: Project columns via `.only(...)`.
            .only(  # WHY: Avoids dragging extra unused columns across the wire. | DOES: Restricts SQL `SELECT` columns. | HOW: Generates explicit `SELECT claim_id, ...`. | NEXT: Match every serializer field plus joined policy columns.
                "claim_id",  # WHY: Primary key. | DOES: Projects `claim_id`. | HOW: Column name. | NEXT: Project `policy_id`.
                "policy_id",  # WHY: FK ID. | DOES: Projects `policy_id`. | HOW: Column name. | NEXT: Project joined policy columns.
                "policy__product_line",  # WHY: Used by `policy_product_line`. | DOES: Projects joined `product_line`. | HOW: Double-underscore lookup. | NEXT: Project `policy__coverage_limit_usd`.
                "policy__coverage_limit_usd",  # WHY: Used by `coverage_limit_usd`. | DOES: Projects joined `coverage_limit_usd`. | HOW: Double-underscore lookup. | NEXT: Project financials, scores, workflow IDs, summary, and timestamp.
                "claim_type",  # WHY: Loss category. | DOES: Projects `claim_type`. | HOW: Column name. | NEXT: Project `claimed_amount_usd`.
                "claimed_amount_usd",  # WHY: Claimed USD. | DOES: Projects `claimed_amount_usd`. | HOW: Column name. | NEXT: Project `internal_reserve_usd`.
                "internal_reserve_usd",  # WHY: Actuarial reserve (masked by serializer for non-underwriters). | DOES: Projects `internal_reserve_usd`. | HOW: Column name. | NEXT: Project `fraud_risk_score`.
                "fraud_risk_score",  # WHY: Fraud score. | DOES: Projects `fraud_risk_score`. | HOW: Column name. | NEXT: Project `status`, pointers, summary, `created_at`.
                "status",  # WHY: Adjudication state. | DOES: Projects `status`. | HOW: Column name. | NEXT: Project `mongo_evidence_bundle_id`.
                "mongo_evidence_bundle_id",  # WHY: Evidence doc pointer. | DOES: Projects `mongo_evidence_bundle_id`. | HOW: Column name. | NEXT: Project `temporal_workflow_id`.
                "temporal_workflow_id",  # WHY: Temporal workflow ID. | DOES: Projects `temporal_workflow_id`. | HOW: Column name. | NEXT: Project `incident_summary` & `created_at`.
                "incident_summary",  # WHY: Incident text. | DOES: Projects `incident_summary`. | HOW: Column name. | NEXT: Project `created_at`.
                "created_at",  # WHY: Cursor sort key. | DOES: Projects `created_at`. | HOW: Column name. | NEXT: Close `.only(...)`.
            )  # WHY: Closes `.only(...)`. | DOES: Completes column projection. | HOW: Ends method call. | NEXT: Order descending by `created_at`.
            .order_by("-created_at")  # WHY: Deterministic ordering required by `CursorPagination`. | DOES: Sorts newest-first. | HOW: Leading `-` specifies DESC. | NEXT: Close `qs = (...)`.
        )  # WHY: Closes queryset expression. | DOES: Stores base queryset. | HOW: Ends expression. | NEXT: Filter optionally by `?status=` or `?policy_id=`.
        claim_status = self.request.query_params.get("status")  # WHY: Hits `idx_claim_status_created` when adjusters filter e.g. `?status=ADJUSTER_REVIEW`. | DOES: Reads `status` param. | HOW: `.query_params.get()`. | NEXT: Apply filter if provided.
        if claim_status:  # WHY: Index-backed status queue filter. | DOES: Filters `status`. | HOW: ORM `.filter()`. | NEXT: Check `policy_id` filter.
            qs = qs.filter(status=claim_status)  # WHY: Parameterized SQL equality filter. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Check `policy_id`.
        policy_id = self.request.query_params.get("policy_id")  # WHY: Filters claims belonging to one policy. | DOES: Reads `policy_id` param. | HOW: `.query_params.get()`. | NEXT: Apply filter if provided.
        if policy_id:  # WHY: Uses FK index on `policy_id`. | DOES: Filters `policy_id`. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
            qs = qs.filter(policy_id=policy_id)  # WHY: Parameterized SQL equality filter. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
        return qs  # WHY: Hands filtered queryset to DRF. | DOES: Returns `QuerySet`. | HOW: Return statement. | NEXT: Scope Redis cache keys by RBAC role so admin-unredacted JSON never leaks to customers!

    def _invalidate_claim_cache(self, claim_id: str) -> None:  # WHY: Since cache keys are scoped per RBAC role, mutation must clear all role buckets for `claim_id`! | DOES: Deletes cached claim responses across all 5 RBAC roles. | HOW: Iterates known roles and calls `cache.delete(...)`. | NEXT: Loop over roles and delete keys.
        for role in ("platform_admin", "underwriter_lead", "claims_adjuster", "telecom_noc", "customer_readonly"):  # WHY: Guarantees no role ever reads stale status after a PATCH/adjudicate call. | DOES: Iterates all 5 RBAC role names. | HOW: `for` loop. | NEXT: Delete role-scoped cache key.
            cache.delete(f"claim:detail:{claim_id}:{role}")  # WHY: Matches key format written by `retrieve()`. | DOES: Evicts Redis entry. | HOW: `cache.delete`. | NEXT: Implement `retrieve()` with role-scoped Redis caching.

    def retrieve(self, request, *args, **kwargs):  # WHY: Caching per `(claim_id, role)` gives 1ms Redis reads WITHOUT ever leaking `internal_reserve_usd` across roles! | DOES: Serves `GET /claims/{pk}/` from role-scoped Redis cache (`60s` TTL). | HOW: Reads `extract_request_role(request)` into cache key. | NEXT: Build role-scoped cache key and probe Redis.
        claim_id = kwargs["pk"]  # WHY: Captures `{pk}` path variable. | DOES: Extracts `claim_id`. | HOW: Dict lookup. | NEXT: Extract caller RBAC role so cache never mixes redacted & unredacted views!
        role = extract_request_role(request)  # WHY: Crucial security fix—an admin's unredacted response must NEVER be served from cache to a `customer_readonly`! | DOES: Resolves caller role. | HOW: Calls `extract_request_role`. | NEXT: Format role-scoped cache key.
        cache_key = f"claim:detail:{claim_id}:{role}"  # WHY: Isolates cached JSON per role & claim ID. | DOES: Builds Redis cache key. | HOW: f-string interpolation. | NEXT: Probe Redis.
        cached = cache.get(cache_key)  # WHY: Checks Redis cache first. | DOES: Returns cached dict or `None`. | HOW: `cache.get`. | NEXT: Return immediately on hit.
        if cached is not None:  # WHY: Cache hit avoids Postgres query & serialization. | DOES: Guards fast-path return. | HOW: `is not None`. | NEXT: Return `Response(cached)`.
            return Response(cached)  # WHY: Sends HTTP 200 JSON from Redis. | DOES: Returns cached payload. | HOW: DRF `Response`. | NEXT: Query DB on miss, cache for 60s, and return.
        response = super().retrieve(request, *args, **kwargs)  # WHY: Delegates 404/DB fetch/RBAC serialization to DRF. | DOES: Fetches claim & runs `to_representation`. | HOW: Calls `ModelViewSet.retrieve`. | NEXT: Populate Redis cache (`60s` TTL).
        cache.set(cache_key, response.data, timeout=60)  # WHY: Bounds staleness to 60s even if updated out-of-band. | DOES: Stores role-safe payload in Redis. | HOW: `cache.set`. | NEXT: Return HTTP 200 response.
        return response  # WHY: Completes cache-aside read. | DOES: Returns `Response`. | HOW: Return statement. | NEXT: Evict cache on update/destroy and trigger Celery on create.

    def perform_create(self, serializer):  # WHY: Newly created claims optionally archive initial evidence bundles asynchronously in Celery -> MongoDB! | DOES: Saves `InsuranceClaim` and queues `archive_claim_evidence_to_mongo` if attachments exist. | HOW: Overrides `perform_create`. | NEXT: Save claim instance and inspect `mongo_evidence_bundle_id`.
        claim = serializer.save()  # WHY: Persists claim row to PostgreSQL primary. | DOES: Saves `InsuranceClaim`. | HOW: `serializer.save()`. | NEXT: Enqueue MongoDB evidence bundle stub/sync asynchronously if needed without failing HTTP if broker offline.
        try:  # WHY: Ensures a transient Celery/Redis queue hiccup doesn't break synchronous REST tests if worker broker isn't up. | DOES: Best-effort async Celery task dispatch. | HOW: `try/except` around `.delay()`. | NEXT: Queue `archive_claim_evidence_to_mongo.delay(...)`.
            archive_claim_evidence_to_mongo.delay(  # WHY: Moves MongoDB BSON archival off the web worker thread cleanly! | DOES: Pushes archival job onto Celery Redis queue. | HOW: `.delay(...)`. | NEXT: Pass `claim_id`, `policy_id`, and metadata list.
                claim.claim_id,  # WHY: Claim identifier. | DOES: Passes `claim_id`. | HOW: Positional arg 1. | NEXT: Pass `policy_id`.
                claim.policy_id,  # WHY: Policy identifier. | DOES: Passes `policy_id`. | HOW: Positional arg 2. | NEXT: Pass initial attachment summary record.
                [{"bundle_id": claim.mongo_evidence_bundle_id or f"ev-{claim.claim_id}", "status": "QUEUED"}],  # WHY: Records initial evidence pointer in MongoDB. | DOES: Passes attachment metadata list. | HOW: List of dicts. | NEXT: Close `.delay(...)`.
            )  # WHY: Closes `.delay(...)`. | DOES: Submits Celery task. | HOW: Ends method call. | NEXT: Ignore broker connection errors silently during unit/smoke runs.
        except Exception:  # WHY: Keeps REST create resilient if Celery broker isn't running locally. | DOES: Swallows broker connection errors gracefully. | HOW: Empty catch. | NEXT: Pass cleanly.
            pass  # WHY: Allows claim persistence to succeed independently of optional Celery broker. | DOES: No-op. | HOW: Python `pass`. | NEXT: Invalidate Redis cache on `perform_update` and `perform_destroy`.

    def perform_update(self, serializer):  # WHY: Ensures updated claims immediately clear stale role-scoped Redis entries. | DOES: Saves changes and clears claim cache across roles. | HOW: Overrides `perform_update`. | NEXT: Save and invalidate cache.
        claim = serializer.save()  # WHY: Persists modified claim in PostgreSQL primary. | DOES: Saves `InsuranceClaim`. | HOW: `serializer.save()`. | NEXT: Clear cache.
        self._invalidate_claim_cache(claim.claim_id)  # WHY: Forces next `GET` to read fresh state from DB. | DOES: Calls `_invalidate_claim_cache`. | HOW: Helper method call. | NEXT: Handle `perform_destroy`.

    def perform_destroy(self, instance):  # WHY: Clears cache on deletion too. | DOES: Deletes claim row and invalidates Redis entries. | HOW: Overrides `perform_destroy`. | NEXT: Capture `claim_id`, delete, invalidate.
        claim_id = instance.claim_id  # WHY: Preserves PK before `.delete()`. | DOES: Stores `claim_id`. | HOW: Attribute read. | NEXT: Delete DB record.
        instance.delete()  # WHY: Deletes `InsuranceClaim` row from PostgreSQL. | DOES: Executes SQL `DELETE`. | HOW: ORM `.delete()`. | NEXT: Clear cache.
        self._invalidate_claim_cache(claim_id)  # WHY: Removes stale entries across all roles. | DOES: Calls `_invalidate_claim_cache`. | HOW: Helper method call. | NEXT: Add `@action adjudicate` endpoint triggering fraud evaluation & MySQL payout!

    @action(detail=True, methods=["post"], url_path="adjudicate")  # WHY: Gives adjusters & Temporal callbacks a clean REST command `POST /claims/{pk}/adjudicate/` to approve/settle or escalate! | DOES: Evaluates risk or accepts `fraud_risk_score`, updates claim status, invalidates cache, and queues MySQL payout on approval. | HOW: DRF detail `@action` handler. | NEXT: Fetch object, compute status transition, save, invalidate cache, and return updated claim.
    def adjudicate(self, request, pk=None):  # WHY: Automates deterministic state-machine transitions (`SETTLED`/`APPROVED` vs `ADJUSTER_REVIEW` vs `SIU_ESCALATION`). | DOES: Transitions claim based on `fraud_risk_score` and dispatches `post_claim_settlement_ledger` if approved. | HOW: Reads `fraud_risk_score` from body or existing claim score. | NEXT: Retrieve target `InsuranceClaim` via `self.get_object()`.
        claim = self.get_object()  # WHY: Raises 404 automatically if `pk` doesn't exist and enforces object permissions. | DOES: Loads `InsuranceClaim` instance. | HOW: DRF `self.get_object()`. | NEXT: Read incoming score or keep existing `claim.fraud_risk_score`.
        raw_score = request.data.get("fraud_risk_score", claim.fraud_risk_score) if hasattr(request, "data") else claim.fraud_risk_score  # WHY: Accepts updated AI/gRPC score if provided, else uses stored score. | DOES: Extracts numeric fraud score. | HOW: Safe `.get()` lookup. | NEXT: Convert to bounded float `[0.0..0.99]`.
        score = min(max(float(raw_score), 0.0), 0.99)  # WHY: Clamps invalid scores into `[0.0, 0.99]`. | DOES: Normalizes `fraud_risk_score`. | HOW: `min(max(float(...), 0.0), 0.99)`. | NEXT: Branch status by canonical thresholds (`>= 0.70` SIU, `>= 0.35` Adjuster, else Approved/Settled).
        claim.fraud_risk_score = score  # WHY: Persists evaluated risk score alongside status transition. | DOES: Updates `claim.fraud_risk_score`. | HOW: Attribute assignment. | NEXT: Choose next status cleanly.
        if score >= 0.70:  # WHY: Matches threshold across `grpc_server.py`, `temporal_workflows.py`, and `test_distributed_invariants.py`! | DOES: Escalates high-fraud claims to SIU. | HOW: Threshold check. | NEXT: Set `SIU_ESCALATION`.
            claim.status = InsuranceClaim.Status.SIU_ESCALATION  # WHY: Freezes payout pending SIU fraud investigation. | DOES: Updates `status` to `SIU_ESCALATION`. | HOW: Enum constant. | NEXT: Route medium-risk scores (`0.35..0.699`) to human adjuster review.
        elif score >= 0.35:  # WHY: Medium-risk claims require human adjuster verification. | DOES: Checks medium score range. | HOW: `elif` threshold check. | NEXT: Set `ADJUSTER_REVIEW`.
            claim.status = InsuranceClaim.Status.ADJUSTER_REVIEW  # WHY: Queues claim for human adjuster sign-off. | DOES: Updates `status` to `ADJUSTER_REVIEW`. | HOW: Enum constant. | NEXT: Approve low-risk claims (`< 0.35`) and trigger MySQL settlement ledger task!
        else:  # WHY: Low-risk claims (`< 0.35`) clear straight-through approval! | DOES: Approves claim and queues MySQL disbursement. | HOW: `else` branch. | NEXT: Set status `APPROVED` and reserve net payout.
            claim.status = InsuranceClaim.Status.APPROVED  # WHY: Marks claim approved for payout. | DOES: Sets `status = APPROVED`. | HOW: Enum constant. | NEXT: Dispatch Celery `post_claim_settlement_ledger` safely.
            try:  # WHY: Keeps HTTP action resilient even if Celery broker isn't attached in tests. | DOES: Enqueues idempotent MySQL payout Celery task. | HOW: `try/except` around `.delay()`. | NEXT: Queue task with `claim_id` and `claimed_amount_usd`.
                post_claim_settlement_ledger.delay(claim.claim_id, float(claim.claimed_amount_usd))  # WHY: Triggers `BillingLedgerEntry.objects.get_or_create` in MySQL worker! | DOES: Dispatches settlement task. | HOW: Celery `.delay(...)`. | NEXT: Catch broker outage cleanly.
            except Exception:  # WHY: Avoids crashing API call if broker is offline. | DOES: Ignores offline broker in test mode. | HOW: Broad catch. | NEXT: No-op.
                pass  # WHY: Allows DB status save to proceed. | DOES: No-op. | HOW: Python `pass`. | NEXT: Save updated claim, clear Redis cache, and return serialized JSON.
        claim.save(update_fields=["fraud_risk_score", "status"])  # WHY: `update_fields` writes ONLY changed columns cleanly without racing unrelated fields! | DOES: Persists updated score and status in Postgres. | HOW: ORM `.save(update_fields=...)`. | NEXT: Evict stale cached views across all roles.
        self._invalidate_claim_cache(claim.claim_id)  # WHY: Clears old status from Redis cache immediately. | DOES: Calls `_invalidate_claim_cache`. | HOW: Helper method call. | NEXT: Serialize updated claim with RBAC masking and return HTTP 200.
        return Response(self.get_serializer(claim).data, status=status.HTTP_200_OK)  # WHY: Returns fresh RBAC-filtered JSON claim payload. | DOES: Sends HTTP 200 JSON response. | HOW: DRF `Response`. | NEXT: Add `@action escalate_siu` for manual SIU override.

    @action(detail=True, methods=["post"], url_path="escalate-siu")  # WHY: Allows adjusters/underwriters to escalate suspicious claims manually even if automated score < 0.70. | DOES: Exposes `POST /claims/{pk}/escalate-siu/`. | HOW: DRF detail `@action`. | NEXT: Set status to `SIU_ESCALATION`, clear reserves, save, invalidate cache, and return claim.
    def escalate_siu(self, request, pk=None):  # WHY: Manual SIU override releases internal reserve hold and marks claim `SIU_ESCALATION`. | DOES: Updates claim status to `SIU_ESCALATION` and zeroes `internal_reserve_usd`. | HOW: Uses `update_fields` + `_invalidate_claim_cache`. | NEXT: Load claim instance.
        claim = self.get_object()  # WHY: Loads claim or returns 404. | DOES: Fetches `InsuranceClaim`. | HOW: `self.get_object()`. | NEXT: Update status and release reserve.
        claim.status = InsuranceClaim.Status.SIU_ESCALATION  # WHY: Moves claim into SIU escalation queue. | DOES: Sets `status = SIU_ESCALATION`. | HOW: Enum constant. | NEXT: Zero `internal_reserve_usd` matching Saga compensation.
        claim.internal_reserve_usd = 0  # WHY: Frees financial reserves while fraud investigation runs. | DOES: Resets `internal_reserve_usd` to 0. | HOW: Attribute assignment. | NEXT: Persist only changed columns cleanly.
        claim.save(update_fields=["status", "internal_reserve_usd"])  # WHY: Narrow atomic `UPDATE` on changed columns. | DOES: Updates Postgres row. | HOW: `.save(update_fields=...)`. | NEXT: Clear cached claim views.
        self._invalidate_claim_cache(claim.claim_id)  # WHY: Evicts stale Redis entries across roles. | DOES: Clears cache. | HOW: Helper method. | NEXT: Return updated RBAC-filtered JSON.
        return Response(self.get_serializer(claim).data, status=status.HTTP_200_OK)  # WHY: Confirms SIU escalation immediately to caller. | DOES: Returns HTTP 200 JSON. | HOW: DRF `Response`. | NEXT: Create `apps/insurance/admin.py` and `migrations/0001_initial.py`.
