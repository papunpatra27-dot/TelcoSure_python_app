from __future__ import annotations  # WHY: Keep annotations lazy cleanly. | DOES: Enables PEP 563 type annotations. | HOW: Compiler directive. | NEXT: Import `AppConfig`.

from django.apps import AppConfig  # WHY: Needed to register `apps.billing_ledger` cleanly in `INSTALLED_APPS`. | DOES: Imports `AppConfig`. | HOW: Django apps framework. | NEXT: Define `BillingLedgerConfig`.


class BillingLedgerConfig(AppConfig):  # WHY: Explicitly declares app label `"billing_ledger"` matching `PolyglotReplicaRouter.MYSQL_LABELS`. | DOES: Configures `apps.billing_ledger` Django application. | HOW: Subclasses `AppConfig`. | NEXT: Set `default_auto_field` and `name`.
    default_auto_field = "django.db.models.BigAutoField"  # WHY: Uses 64-bit PKs if any future model omits an explicit PK. | DOES: Sets default PK type. | HOW: String class path. | NEXT: Set dotted app path.
    name = "apps.billing_ledger"  # WHY: Matches `"apps.billing_ledger"` in `settings.INSTALLED_APPS` while keeping `label = "billing_ledger"`. | DOES: Binds AppConfig to `apps.billing_ledger`. | HOW: String attribute. | NEXT: Create `serializers.py` for double-entry validation.
