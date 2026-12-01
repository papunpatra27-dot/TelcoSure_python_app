from __future__ import annotations  # WHY: Keeps type hints lazy. | DOES: Defers annotation evaluation. | HOW: PEP 563 directive. | NEXT: Import Django `admin` and `BillingLedgerEntry`.

from django.contrib import admin  # WHY: Registers `BillingLedgerEntry` into `/admin/` for finance/ops auditing. | DOES: Imports `django.contrib.admin`. | HOW: Django admin framework. | NEXT: Import `BillingLedgerEntry`.

from .models import BillingLedgerEntry  # WHY: Binds admin configuration to the MySQL ledger model. | DOES: Imports `BillingLedgerEntry`. | HOW: Relative import. | NEXT: Register read-only `BillingLedgerEntryAdmin`.


@admin.register(BillingLedgerEntry)  # WHY: Automatically mounts this model in Django Admin on startup. | DOES: Registers `BillingLedgerEntryAdmin` with `admin.site`. | HOW: Class decorator. | NEXT: Configure columns, filters, search, and immutability overrides.
class BillingLedgerEntryAdmin(admin.ModelAdmin):  # WHY: Auditors inspect financial ledger entries in `/admin/`, but must NEVER edit or delete posted accounting rows! | DOES: Configures read-only searchable admin view for double-entry rows. | HOW: Overrides `has_change_permission` and `has_delete_permission` to return `False`. | NEXT: Define list columns, filters, and search fields.
    list_display = ("ledger_id", "reference_id", "debit_account", "credit_account", "amount_cents", "currency", "domain", "created_at")  # WHY: Shows key accounting audit columns at a glance. | DOES: Sets visible columns in admin change list. | HOW: Tuple of field names. | NEXT: Add sidebar filters for `domain` and `currency`.
    list_filter = ("domain", "currency")  # WHY: Lets auditors slice ledger entries quickly by domain or currency. | DOES: Adds right-hand filter sidebar. | HOW: Tuple of low-cardinality fields. | NEXT: Enable fast indexed search on `reference_id` and `idempotency_key`.
    search_fields = ("reference_id", "idempotency_key", "debit_account", "credit_account")  # WHY: Search box maps directly to indexed columns (`reference_id`, `idempotency_key`). | DOES: Enables admin search bar queries. | HOW: Tuple of searchable fields. | NEXT: Mark all fields read-only and forbid edits/deletes.
    readonly_fields = ("ledger_id", "idempotency_key", "reference_id", "debit_account", "credit_account", "amount_cents", "currency", "domain", "created_at")  # WHY: Preserves immutable double-entry audit guarantees in admin UI. | DOES: Renders all fields read-only. | HOW: Tuple of field names. | NEXT: Override permissions to disable edits/deletes cleanly.

    def has_change_permission(self, request, obj=None) -> bool:  # WHY: Double-entry accounting prohibits mutating historical entries—adjust via new reversing entries instead! | DOES: Disables editing existing ledger rows in Django admin. | HOW: Returns `False`. | NEXT: Return `False`.
        return False  # WHY: Enforces immutable ledger policy. | DOES: Denies change permission. | HOW: Constant boolean return. | NEXT: Override `has_delete_permission`.

    def has_delete_permission(self, request, obj=None) -> bool:  # WHY: Prevents accidental deletion of financial audit history. | DOES: Disables deleting ledger rows in Django admin. | HOW: Returns `False`. | NEXT: Return `False`.
        return False  # WHY: Protects SOX/financial audit integrity. | DOES: Denies delete permission. | HOW: Constant boolean return. | NEXT: Add `migrations/__init__.py` and `migrations/0001_initial.py`.
