"""
DRF ViewSets for Telecom Subscribers, 5G Cell Towers, CDR Events, and RAG Knowledge Chunks.
Implements select_related/only() projection, Redis cache-aside invalidation, and Telecom RBAC.
"""  # WHY: Provides complete CRUD + anomaly filtering + Redis caching for the Telecom domain in Django. | DOES: Defines 4 DRF `ModelViewSet` classes mounted under `/api/v1/telecom/`. | HOW: Uses `TelecomRBACPermission`, `cache.get/set/delete`, and `select_related` projections. | NEXT: Enable postponed annotations and import Django cache + DRF ViewSets + Telecom models/serializers.
from __future__ import annotations  # WHY: Keeps type annotations lazy across module. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import `cache`, DRF `viewsets`, `Response`, `@action`, `TelecomRBACPermission`, models, and serializers.

from django.core.cache import cache  # WHY: Caches hot subscriber & cell tower lookups in Redis DB `/1`. | DOES: Imports Django's Redis cache facade. | HOW: Uses `ts_core:` key prefix configured in settings. | NEXT: Import `viewsets`, `@action`, `Response`, and `TelecomRBACPermission`.
from rest_framework import viewsets  # WHY: `ModelViewSet` provides complete `GET/POST/PUT/PATCH/DELETE` REST actions cleanly. | DOES: Imports DRF `viewsets`. | HOW: Standard DRF import. | NEXT: Import `@action` and `Response`.
from rest_framework.decorators import action  # WHY: Adds domain sub-endpoints like `/cdrs/anomalies/` cleanly onto ViewSets. | DOES: Imports `@action` decorator. | HOW: Registered automatically by `DefaultRouter`. | NEXT: Import `Response`.
from rest_framework.response import Response  # WHY: Returns cached JSON dicts and custom action payloads cleanly. | DOES: Imports DRF `Response`. | HOW: Auto-rendered via `JSONRenderer`. | NEXT: Import `TelecomRBACPermission`, models, and serializers.

from apps.core.permissions import TelecomRBACPermission  # WHY: Enforces `telecom_noc` / `platform_admin` / `underwriter_lead` RBAC consistently. | DOES: Imports `TelecomRBACPermission`. | HOW: Bound to `permission_classes`. | NEXT: Import sibling Telecom models and serializers.

from .models import CallDetailRecord, CellTower, DomainKnowledgeChunk, Subscriber  # WHY: Queries PostgreSQL Telecom tables via `PolyglotReplicaRouter`. | DOES: Imports all 4 Telecom models. | HOW: Relative import. | NEXT: Import sibling serializers.
from .serializers import (  # WHY: Validates input and serializes JSON responses for all 4 Telecom endpoints. | DOES: Opens multi-line serializer import. | HOW: Relative import. | NEXT: Import all 4 serializer classes.
    CallDetailRecordSerializer,  # WHY: Serializer for CDR events. | DOES: Imports `CallDetailRecordSerializer`. | HOW: Named import. | NEXT: Import `CellTowerSerializer`.
    CellTowerSerializer,  # WHY: Serializer for 5G towers. | DOES: Imports `CellTowerSerializer`. | HOW: Named import. | NEXT: Import `DomainKnowledgeChunkSerializer`.
    DomainKnowledgeChunkSerializer,  # WHY: Serializer for RAG chunks. | DOES: Imports `DomainKnowledgeChunkSerializer`. | HOW: Named import. | NEXT: Import `SubscriberSerializer`.
    SubscriberSerializer,  # WHY: Serializer for subscribers. | DOES: Imports `SubscriberSerializer`. | HOW: Named import. | NEXT: Close import and define `SubscriberViewSet`.
)  # WHY: Closes serializer imports. | DOES: Completes imports. | HOW: Ends multi-line import. | NEXT: Implement `SubscriberViewSet`.


class SubscriberViewSet(viewsets.ModelViewSet):  # WHY: Enables full CRUD on `/api/v1/telecom/subscribers/` with Redis cache-aside on detail reads. | DOES: Lists, creates, retrieves, updates, and deletes `Subscriber` records. | HOW: Subclasses `ModelViewSet`, sorts by `-created_at`, and invalidates Redis on mutation. | NEXT: Set `serializer_class`, `permission_classes`, `ordering`, `get_queryset`, and cache hooks.
    serializer_class = SubscriberSerializer  # WHY: Binds `SubscriberSerializer`. | DOES: Handles JSON validation/output. | HOW: Class attribute. | NEXT: Apply `TelecomRBACPermission`.
    permission_classes = [TelecomRBACPermission]  # WHY: Restricts subscriber data to authorized NOC/admin/underwriter roles. | DOES: Enforces RBAC. | HOW: Permission list. | NEXT: Set deterministic `CursorPagination` ordering.
    ordering = "-created_at"  # WHY: Required by DRF `CursorPagination`. | DOES: Orders subscribers newest-first. | HOW: Ordering field string. | NEXT: Implement `get_queryset` with optional `?home_region=` and `?plan_tier=` filters.

    def get_queryset(self):  # WHY: Uses composite index `idx_sub_region_tier` when operators filter by region/plan. | DOES: Returns filtered `Subscriber` queryset. | HOW: Chains safe ORM `.filter()` calls. | NEXT: Start ordered queryset.
        qs = Subscriber.objects.order_by("-created_at")  # WHY: Deterministic newest-first ordering. | DOES: Builds base queryset. | HOW: ORM `.order_by`. | NEXT: Filter by optional `home_region` query param.
        region = self.request.query_params.get("home_region")  # WHY: Allows regional subscriber lookups. | DOES: Reads `home_region` query param. | HOW: `.query_params.get()`. | NEXT: Apply filter if provided.
        if region:  # WHY: Avoids extra SQL predicate when unfiltered. | DOES: Filters by `home_region`. | HOW: ORM `.filter()`. | NEXT: Check optional `plan_tier` filter.
            qs = qs.filter(home_region=region)  # WHY: Uses leading index column `home_region`. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Check `plan_tier`.
        plan_tier = self.request.query_params.get("plan_tier")  # WHY: Filters subscribers by SLA plan tier. | DOES: Reads `plan_tier` query param. | HOW: `.query_params.get()`. | NEXT: Apply filter if provided.
        if plan_tier:  # WHY: Optional tier filtering. | DOES: Filters by `plan_tier`. | HOW: ORM `.filter()`. | NEXT: Return queryset.
            qs = qs.filter(plan_tier=plan_tier)  # WHY: Parameterized SQL equality filter. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
        return qs  # WHY: Returns filtered queryset to DRF pagination/detail pipeline. | DOES: Returns `QuerySet`. | HOW: Return statement. | NEXT: Add Redis cache-aside in `retrieve()` and invalidation in `perform_update()` / `perform_destroy()`.

    def retrieve(self, request, *args, **kwargs):  # WHY: Hot subscriber lookups shouldn't repeatedly hit Postgres. | DOES: Serves `GET /subscribers/{pk}/` from Redis cache (`60s` TTL) on cache hit. | HOW: Cache-aside `cache.get` -> `super().retrieve` -> `cache.set`. | NEXT: Build deterministic cache key and check Redis.
        cache_key = f"telecom:sub:{kwargs['pk']}"  # WHY: Namespaced key allows targeted invalidation on updates. | DOES: Builds cache key string. | HOW: f-string with PK. | NEXT: Probe Redis cache.
        cached = cache.get(cache_key)  # WHY: Checks Redis before querying Postgres. | DOES: Returns cached dict or `None`. | HOW: `cache.get`. | NEXT: Return immediately on cache hit.
        if cached is not None:  # WHY: Explicit `is not None` guard. | DOES: Fast-paths cached response. | HOW: Identity comparison. | NEXT: Return DRF `Response(cached)`.
            return Response(cached)  # WHY: Sends cached JSON payload immediately. | DOES: Returns HTTP 200 JSON. | HOW: DRF `Response`. | NEXT: Fetch from DB on miss, populate Redis (`60s`), and return.
        response = super().retrieve(request, *args, **kwargs)  # WHY: Delegates 404/serialization to DRF on cache miss. | DOES: Queries DB and serializes subscriber. | HOW: `super().retrieve`. | NEXT: Store response in Redis.
        cache.set(cache_key, response.data, timeout=60)  # WHY: Caches serialized subscriber for 60 seconds. | DOES: Writes JSON into Redis. | HOW: `cache.set`. | NEXT: Return response.
        return response  # WHY: Returns freshly serialized HTTP 200 response. | DOES: Completes retrieve. | HOW: Return statement. | NEXT: Invalidate Redis cache cleanly on update/delete.

    def perform_update(self, serializer):  # WHY: Updates must evict stale Redis entries immediately so clients see fresh quotas/roaming toggles! | DOES: Saves model changes then deletes cached Redis key. | HOW: Overrides DRF hook `perform_update`. | NEXT: Save instance and delete cache key.
        instance = serializer.save()  # WHY: Commits update to PostgreSQL primary. | DOES: Saves `Subscriber` and returns instance. | HOW: `serializer.save()`. | NEXT: Evict Redis key.
        cache.delete(f"telecom:sub:{instance.subscriber_id}")  # WHY: Prevents serving stale roaming flags after NOC updates! | DOES: Deletes Redis cache entry. | HOW: `cache.delete`. | NEXT: Also evict cache on delete.

    def perform_destroy(self, instance):  # WHY: Deleted subscribers must immediately disappear from cache. | DOES: Captures PK, deletes row, and evicts Redis key. | HOW: Overrides DRF `perform_destroy`. | NEXT: Save PK, delete instance, and delete cache key.
        sub_id = instance.subscriber_id  # WHY: Grab PK before deletion clears it. | DOES: Stores `subscriber_id`. | HOW: Attribute read. | NEXT: Delete DB row.
        instance.delete()  # WHY: Removes row from PostgreSQL primary. | DOES: Deletes `Subscriber`. | HOW: ORM `.delete()`. | NEXT: Evict Redis cache key.
        cache.delete(f"telecom:sub:{sub_id}")  # WHY: Clears stale cache entry. | DOES: Deletes Redis key. | HOW: `cache.delete`. | NEXT: Implement `CellTowerViewSet`.


class CellTowerViewSet(viewsets.ModelViewSet):  # WHY: Manages 5G radio towers (`/api/v1/telecom/towers/`) and slice capability filtering via GIN index. | DOES: Full CRUD + optional `?region_code=` & `?slice=` JSONB containment query. | HOW: Uses Postgres `slice_capabilities__contains=[slice_name]` hitting `idx_tower_slices_gin`! | NEXT: Configure serializer, RBAC, ordering, and `get_queryset`.
    serializer_class = CellTowerSerializer  # WHY: Binds `CellTowerSerializer`. | DOES: Validates `TWR-` IDs & slices. | HOW: Class attribute. | NEXT: Apply `TelecomRBACPermission`.
    permission_classes = [TelecomRBACPermission]  # WHY: Locks tower management to NOC/admin/underwriters. | DOES: Enforces RBAC. | HOW: Permission list. | NEXT: Order deterministically by `tower_id`.
    ordering = "tower_id"  # WHY: Deterministic ordering for `CursorPagination`. | DOES: Orders ascending by `tower_id`. | HOW: Ordering attribute. | NEXT: Implement `get_queryset` using GIN JSONB containment when `?slice=` is passed.

    def get_queryset(self):  # WHY: Lets NOC filter towers by `region_code`, `status`, or supported 5G slice (`?slice=URLLC`). | DOES: Returns filtered `CellTower` queryset. | HOW: Uses Django JSONField `__contains` mapped to PostgreSQL `@>` GIN operator! | NEXT: Build ordered queryset.
        qs = CellTower.objects.order_by("tower_id")  # WHY: Matches `CursorPagination` ordering. | DOES: Starts queryset. | HOW: ORM `.order_by`. | NEXT: Filter by optional `region_code`.
        region = self.request.query_params.get("region_code")  # WHY: Filters towers in a specific cloud/radio region. | DOES: Reads `region_code` param. | HOW: `.query_params.get()`. | NEXT: Apply filter if provided.
        if region:  # WHY: Optional region predicate. | DOES: Filters by `region_code`. | HOW: ORM `.filter()`. | NEXT: Check `status` param.
            qs = qs.filter(region_code=region)  # WHY: Uses `db_index=True` on `region_code`. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Check `slice` param.
        slice_name = self.request.query_params.get("slice")  # WHY: Finds all towers supporting e.g. `URLLC` slices via GIN index! | DOES: Reads `slice` query param. | HOW: `.query_params.get()`. | NEXT: Apply JSONB `@>` containment filter.
        if slice_name:  # WHY: Triggers `idx_tower_slices_gin` instead of full table scan! | DOES: Filters towers whose JSON array contains `[slice_name]`. | HOW: Django `__contains` lookup. | NEXT: Return filtered queryset.
            qs = qs.filter(slice_capabilities__contains=[slice_name])  # WHY: Compiles to SQL `slice_capabilities @> '["URLLC"]'::jsonb`! | DOES: Filters JSONB capability array. | HOW: ORM JSON containment lookup. | NEXT: Return `qs`.
        return qs  # WHY: Returns filtered queryset to DRF. | DOES: Completes `get_queryset`. | HOW: Return statement. | NEXT: Implement `CallDetailRecordViewSet`.


class CallDetailRecordViewSet(viewsets.ModelViewSet):  # WHY: Serves CDR history & high-speed anomaly triage (`/api/v1/telecom/cdrs/`). | DOES: Full CRUD + `GET /api/v1/telecom/cdrs/anomalies/` backed by partial index `idx_cdr_anomaly_partial`. | HOW: Uses `select_related("tower")` + `.only(...)` projection and auto-flags roaming > 2.5GB on create! | NEXT: Configure serializer, RBAC, ordering, queryset, create flagger, and `@action anomalies`.
    serializer_class = CallDetailRecordSerializer  # WHY: Binds `CallDetailRecordSerializer`. | DOES: Validates CDR metrics & formats `tower_region`. | HOW: Class attribute. | NEXT: Apply `TelecomRBACPermission`.
    permission_classes = [TelecomRBACPermission]  # WHY: Restricts CDRs to NOC/admin/underwriters. | DOES: Enforces RBAC. | HOW: Permission list. | NEXT: Order newest-first matching BRIN & partial index.
    ordering = "-recorded_at"  # WHY: Aligns `CursorPagination` with `idx_cdr_anomaly_partial` (`subscriber`, `-recorded_at`). | DOES: Orders descending by `recorded_at`. | HOW: Ordering attribute. | NEXT: Implement projected `get_queryset`.

    def get_queryset(self):  # WHY: Prevents N+1 queries on `tower.region_code` and filters cleanly by subscriber or anomaly flag. | DOES: Returns JOIN-projected CDR queryset. | HOW: Chains `select_related("tower")` + `.only(...)` + optional filters. | NEXT: Build base queryset.
        qs = (  # WHY: Multi-line chain stays readable. | DOES: Initializes projected `CallDetailRecord` queryset. | HOW: Lazy ORM query builder. | NEXT: Eager-join `tower` and project columns.
            CallDetailRecord.objects.select_related("tower")  # WHY: Fetches `tower.region_code` in 1 JOIN instead of N+1 extra SQL queries! | DOES: Adds SQL JOIN on `telecom_cell_towers`. | HOW: `select_related`. | NEXT: Project exact needed columns via `.only(...)`.
            .only(  # WHY: Keeps wire payload compact on high-volume CDR tables. | DOES: Restricts SQL `SELECT` columns. | HOW: `.only(...)` projection. | NEXT: Match serializer fields + `tower__region_code`.
                "event_id",  # WHY: Primary key. | DOES: Projects `event_id`. | HOW: Column name. | NEXT: Project FK columns & `tower__region_code`.
                "subscriber_id",  # WHY: Subscriber FK ID. | DOES: Projects `subscriber_id`. | HOW: Column name. | NEXT: Project `tower_id`.
                "tower_id",  # WHY: Tower FK ID. | DOES: Projects `tower_id`. | HOW: Column name. | NEXT: Project joined `tower__region_code`.
                "tower__region_code",  # WHY: Used by `CallDetailRecordSerializer.tower_region`. | DOES: Projects `region_code` from joined tower. | HOW: Double-underscore lookup. | NEXT: Project metrics & timestamps.
                "slice_type",  # WHY: 5G slice label. | DOES: Projects `slice_type`. | HOW: Column name. | NEXT: Project `duration_ms`.
                "duration_ms",  # WHY: Session duration. | DOES: Projects `duration_ms`. | HOW: Column name. | NEXT: Project `bytes_transferred`.
                "bytes_transferred",  # WHY: Data volume. | DOES: Projects `bytes_transferred`. | HOW: Column name. | NEXT: Project `is_roaming`, `anomaly_flag`, `recorded_at`.
                "is_roaming",  # WHY: Roaming boolean. | DOES: Projects `is_roaming`. | HOW: Column name. | NEXT: Project `anomaly_flag`.
                "anomaly_flag",  # WHY: Anomaly boolean. | DOES: Projects `anomaly_flag`. | HOW: Column name. | NEXT: Project `recorded_at`.
                "recorded_at",  # WHY: Timestamp & cursor sort key. | DOES: Projects `recorded_at`. | HOW: Column name. | NEXT: Order newest-first.
            )  # WHY: Closes `.only(...)`. | DOES: Completes column projection. | HOW: Ends method call. | NEXT: Apply descending sort.
            .order_by("-recorded_at")  # WHY: Required by `CursorPagination`. | DOES: Sorts newest CDRs first. | HOW: ORM `.order_by`. | NEXT: Close parenthesized queryset.
        )  # WHY: Closes `qs = (...)`. | DOES: Stores base queryset. | HOW: Ends expression. | NEXT: Apply optional `subscriber_id` and `anomaly_flag` query filters.
        subscriber_id = self.request.query_params.get("subscriber_id")  # WHY: Lets UI/agents query CDRs for one subscriber. | DOES: Reads `subscriber_id` param. | HOW: `.query_params.get()`. | NEXT: Filter if provided.
        if subscriber_id:  # WHY: Combines cleanly with `idx_cdr_anomaly_partial` when `anomaly_flag=true` is also set! | DOES: Filters `subscriber_id`. | HOW: ORM `.filter()`. | NEXT: Check optional `anomaly_flag` param.
            qs = qs.filter(subscriber_id=subscriber_id)  # WHY: Narrows query to one subscriber. | DOES: Applies `subscriber_id` filter. | HOW: ORM `.filter()`. | NEXT: Check `anomaly_flag` param.
        if self.request.query_params.get("anomaly_flag") == "true":  # WHY: Lets NOC hit the tiny `WHERE anomaly_flag = true` partial index directly! | DOES: Filters only anomalous CDR rows. | HOW: ORM `.filter(anomaly_flag=True)`. | NEXT: Return `qs`.
            qs = qs.filter(anomaly_flag=True)  # WHY: Matches partial index predicate cleanly. | DOES: Sets `anomaly_flag=True` filter. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
        return qs  # WHY: Hands optimized queryset to DRF. | DOES: Returns `QuerySet`. | HOW: Return statement. | NEXT: Automatically compute roaming anomaly flag in `perform_create`.

    def perform_create(self, serializer):  # WHY: Automatically flags roaming bill-shock anomalies (`> 2.5 GB`) even if caller omitted `anomaly_flag`! | DOES: Enforces server-side anomaly rule when saving new CDRs. | HOW: Overrides DRF `perform_create`. | NEXT: Check `is_roaming` and `bytes_transferred > 2_500_000_000`.
        data = serializer.validated_data  # WHY: Inspects validated fields cleanly prior to DB write. | DOES: Reads validated dict. | HOW: Attribute access. | NEXT: Flag anomaly if roaming session exceeds 2.5 GB.
        is_anomaly = bool(data.get("anomaly_flag")) or (bool(data.get("is_roaming")) and int(data.get("bytes_transferred", 0)) > 2_500_000_000)  # WHY: Matches Node gateway & Kafka enrichment threshold (`2.5 GB` roaming cap)! | DOES: Computes boolean `is_anomaly`. | HOW: Logical `or` + numeric check. | NEXT: Save CDR with computed `anomaly_flag`.
        serializer.save(anomaly_flag=is_anomaly)  # WHY: Persists enriched anomaly flag directly in PostgreSQL. | DOES: Inserts `CallDetailRecord`. | HOW: `serializer.save(anomaly_flag=...)`. | NEXT: Expose `/anomalies/` dedicated action.

    @action(detail=False, methods=["get"], url_path="anomalies")  # WHY: Gives NOC dashboards a dedicated fast endpoint hitting `idx_cdr_anomaly_partial`. | DOES: Exposes `GET /api/v1/telecom/cdrs/anomalies/`. | HOW: DRF `@action`. | NEXT: Query `anomaly_flag=True` and paginate cleanly.
    def anomalies(self, request):  # WHY: Returns anomalous CDRs using the configured `CursorPagination`. | DOES: Filters `anomaly_flag=True` and delegates to DRF pagination. | HOW: Calls `self.paginate_queryset` + `get_paginated_response`. | NEXT: Filter base queryset to `anomaly_flag=True`.
        qs = self.get_queryset().filter(anomaly_flag=True)  # WHY: Triggers Postgres partial index `idx_cdr_anomaly_partial`! | DOES: Queries only anomalous CDRs. | HOW: Chained `.filter(anomaly_flag=True)`. | NEXT: Paginate and return JSON.
        page = self.paginate_queryset(qs)  # WHY: Prevents loading huge anomaly bursts into memory at once. | DOES: Slices current cursor page. | HOW: `self.paginate_queryset(qs)`. | NEXT: Return paginated response when pagination active.
        if page is not None:  # WHY: Standard DRF pattern supporting both paginated and non-paginated settings. | DOES: Checks paginated slice. | HOW: `is not None`. | NEXT: Serialize page and wrap in cursor response.
            return self.get_paginated_response(self.get_serializer(page, many=True).data)  # WHY: Returns `next`, `previous`, and `results` keys cleanly. | DOES: Sends cursor-paginated anomaly JSON. | HOW: `get_paginated_response`. | NEXT: Unpaginated fallback return.
        return Response(self.get_serializer(qs, many=True).data)  # WHY: Clean fallback if pagination is disabled in tests. | DOES: Returns JSON list of anomalies. | HOW: DRF `Response`. | NEXT: Implement `DomainKnowledgeChunkViewSet`.


class DomainKnowledgeChunkViewSet(viewsets.ModelViewSet):  # WHY: Lets ops/AI admins create, update, or inspect SOP chunks stored in `rag_knowledge_chunks`. | DOES: Full CRUD on `/api/v1/telecom/knowledge-chunks/` with `?domain=` filter. | HOW: Subclasses `ModelViewSet` and filters by optional `domain`. | NEXT: Configure serializer, RBAC, ordering, and `get_queryset`.
    serializer_class = DomainKnowledgeChunkSerializer  # WHY: Validates 768-dim vectors on writes while keeping GET payloads light. | DOES: Binds `DomainKnowledgeChunkSerializer`. | HOW: Class attribute. | NEXT: Apply `TelecomRBACPermission`.
    permission_classes = [TelecomRBACPermission]  # WHY: Protects RAG KB from unauthorized tampering (prompt injection via KB poisoning!). | DOES: Enforces `TelecomRBACPermission`. | HOW: Permission list. | NEXT: Sort newest-updated first.
    ordering = "-updated_at"  # WHY: Required by `CursorPagination`. | DOES: Orders by `-updated_at`. | HOW: Ordering attribute. | NEXT: Implement `get_queryset` with `.defer("embedding")`.

    def get_queryset(self):  # WHY: Never load 768-float vector arrays from Postgres on HTTP list/detail reads! | DOES: Defers `embedding` column cleanly and filters by optional `?domain=`. | HOW: Uses `.defer("embedding")` + optional `.filter(domain=...)`. | NEXT: Build base queryset with `.defer("embedding")`.
        qs = DomainKnowledgeChunk.objects.defer("embedding").order_by("-updated_at")  # WHY: `.defer("embedding")` keeps SQL I/O & Python memory tiny since `embedding` is `write_only=True` anyway! | DOES: Excludes heavy 768-d vector column from `SELECT`. | HOW: ORM `.defer()`. | NEXT: Apply optional `?domain=` filter.
        domain = self.request.query_params.get("domain")  # WHY: Lets UI filter telecom vs insurance SOPs cleanly. | DOES: Reads `domain` query param. | HOW: `.query_params.get()`. | NEXT: Filter if present.
        if domain:  # WHY: Uses `db_index=True` on `domain`. | DOES: Filters by `domain`. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
            qs = qs.filter(domain=domain)  # WHY: Parameterized SQL equality filter. | DOES: Narrows queryset. | HOW: ORM `.filter()`. | NEXT: Return `qs`.
        return qs  # WHY: Hands lightweight queryset to DRF. | DOES: Returns `QuerySet`. | HOW: Return statement. | NEXT: Create `apps/telecom/admin.py` and `migrations/0001_initial.py`.
