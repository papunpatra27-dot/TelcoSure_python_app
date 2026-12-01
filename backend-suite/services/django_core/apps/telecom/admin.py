from __future__ import annotations  # WHY: Keep annotations lazy cleanly. | DOES: Defers annotation parsing. | HOW: PEP 563 directive. | NEXT: Import Django `admin` and all 4 Telecom models.

from django.contrib import admin  # WHY: Exposes Telecom models in Django's `/admin/` back-office console. | DOES: Imports `django.contrib.admin`. | HOW: Django admin framework. | NEXT: Import `CallDetailRecord`, `CellTower`, `DomainKnowledgeChunk`, and `Subscriber`.

from .models import CallDetailRecord, CellTower, DomainKnowledgeChunk, Subscriber  # WHY: Registers admin panels for all 4 sibling models. | DOES: Imports Telecom models. | HOW: Relative import. | NEXT: Register `SubscriberAdmin`.


@admin.register(Subscriber)  # WHY: Mounts `Subscriber` management page in `/admin/`. | DOES: Registers `SubscriberAdmin`. | HOW: Class decorator. | NEXT: Configure columns, filters, and search.
class SubscriberAdmin(admin.ModelAdmin):  # WHY: Lets support/NOC teams inspect subscriber plans, regions, and roaming toggles safely. | DOES: Configures `Subscriber` admin panel. | HOW: Subclasses `admin.ModelAdmin`. | NEXT: Set `list_display`, `list_filter`, `search_fields`, and `readonly_fields`.
    list_display = ("subscriber_id", "msisdn_masked", "plan_tier", "home_region", "roaming_enabled", "monthly_quota_gb")  # WHY: Surfaces key subscriber diagnostics in admin table. | DOES: Sets displayed columns. | HOW: Tuple of field names. | NEXT: Add region/plan/roaming sidebar filters.
    list_filter = ("home_region", "plan_tier", "roaming_enabled")  # WHY: Filters subscribers using indexed fields (`idx_sub_region_tier`). | DOES: Adds admin filter sidebar. | HOW: Tuple of fields. | NEXT: Enable prefix search on IDs.
    search_fields = ("subscriber_id", "msisdn_masked")  # WHY: Never search raw PII; search by ID or masked display phone. | DOES: Configures admin search bar. | HOW: Tuple of fields. | NEXT: Lock `imsi_hash` & `created_at` read-only.
    readonly_fields = ("imsi_hash", "created_at")  # WHY: Preserves hashed SIM integrity and creation timestamp. | DOES: Renders read-only fields. | HOW: Tuple of field names. | NEXT: Register `CellTowerAdmin`.


@admin.register(CellTower)  # WHY: Mounts `CellTower` admin panel. | DOES: Registers `CellTowerAdmin`. | HOW: Class decorator. | NEXT: Configure tower display, filters, and search.
class CellTowerAdmin(admin.ModelAdmin):  # WHY: Gives NOC operators a UI to inspect/quarantine degraded cell towers. | DOES: Configures `CellTower` admin panel. | HOW: Subclasses `admin.ModelAdmin`. | NEXT: Set `list_display`, `list_filter`, `search_fields`.
    list_display = ("tower_id", "region_code", "max_capacity_gbps", "status")  # WHY: Highlights capacity & SLA status per tower. | DOES: Sets visible table columns. | HOW: Tuple of fields. | NEXT: Filter by `region_code` and `status`.
    list_filter = ("region_code", "status")  # WHY: Quickly isolates degraded towers per region. | DOES: Adds sidebar filters. | HOW: Tuple of fields. | NEXT: Search by `tower_id`.
    search_fields = ("tower_id", "region_code")  # WHY: Fast lookup by `TWR-...` ID. | DOES: Enables search bar. | HOW: Tuple of fields. | NEXT: Register `CallDetailRecordAdmin`.


@admin.register(CallDetailRecord)  # WHY: Mounts `CallDetailRecord` admin panel. | DOES: Registers `CallDetailRecordAdmin`. | HOW: Class decorator. | NEXT: Use `raw_id_fields` so ForeignKey dropdowns never load millions of subscribers!
class CallDetailRecordAdmin(admin.ModelAdmin):  # WHY: Viewing millions of CDRs without `list_select_related` & `raw_id_fields` hangs Django Admin! | DOES: Configures scalable read-optimized CDR admin view. | HOW: Uses `list_select_related`, `raw_id_fields`, and `readonly_fields`. | NEXT: Set columns, filters, and FK optimizations.
    list_display = ("event_id", "subscriber_id", "tower_id", "slice_type", "bytes_transferred", "is_roaming", "anomaly_flag", "recorded_at")  # WHY: Shows CDR metrics and anomaly indicators cleanly. | DOES: Sets visible columns. | HOW: Tuple of field/column names. | NEXT: Filter by slice, roaming, and anomaly flags.
    list_filter = ("slice_type", "is_roaming", "anomaly_flag")  # WHY: Lets operators jump straight to `anomaly_flag=True` records. | DOES: Adds sidebar filters. | HOW: Tuple of fields. | NEXT: Enable search on `event_id` and `subscriber_id`.
    search_fields = ("event_id", "subscriber__subscriber_id", "tower__tower_id")  # WHY: Traverses indexed PKs cleanly. | DOES: Configures search bar. | HOW: Tuple of lookups. | NEXT: Use `raw_id_fields` and `list_select_related` to avoid huge HTML `<select>` boxes.
    raw_id_fields = ("subscriber", "tower")  # WHY: Prevents Django Admin from rendering 100k `<option>` tags in edit forms! | DOES: Replaces dropdowns with numeric/string ID inputs. | HOW: Tuple of FK field names. | NEXT: Enable `list_select_related`.
    list_select_related = ("subscriber", "tower")  # WHY: Eliminates N+1 queries on admin list page. | DOES: Joins related tables in list query. | HOW: Tuple of FK names. | NEXT: Register `DomainKnowledgeChunkAdmin`.


@admin.register(DomainKnowledgeChunk)  # WHY: Mounts RAG knowledge base manager in `/admin/`. | DOES: Registers `DomainKnowledgeChunkAdmin`. | HOW: Class decorator. | NEXT: Configure columns, filters, and hide raw 768-float vectors on edits.
class DomainKnowledgeChunkAdmin(admin.ModelAdmin):  # WHY: Allows AI/Policy SMEs to audit SOP text chunks while excluding unreadable 768-float embeddings from forms. | DOES: Configures `DomainKnowledgeChunk` admin view. | HOW: Excludes `embedding` from form fields so admin loads instantaneously. | NEXT: Set `list_display`, `list_filter`, `search_fields`, and `exclude`.
    list_display = ("chunk_id", "domain", "title", "source_uri", "updated_at")  # WHY: Displays SOP title, domain, and freshness timestamp. | DOES: Sets visible columns. | HOW: Tuple of field names. | NEXT: Filter by `domain`.
    list_filter = ("domain",)  # WHY: Filters telecom vs insurance vs architecture chunks. | DOES: Adds sidebar filter. | HOW: Single-element tuple. | NEXT: Search by title/content/ID.
    search_fields = ("chunk_id", "title", "content")  # WHY: Lets policy editors find specific SOP clauses rapidly. | DOES: Configures admin search bar. | HOW: Tuple of fields. | NEXT: Exclude raw 768-float vector array from admin form.
    exclude = ("embedding",)  # WHY: Editing 768 floats by hand in an HTML `<input>` isn't useful and slows page load. | DOES: Hides `embedding` vector field in admin forms. | HOW: Tuple of excluded fields. | NEXT: Create `apps/telecom/migrations/__init__.py` and `0001_initial.py`.
