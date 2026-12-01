from __future__ import annotations  # WHY: Keeps type annotations lazy across Django app config. | DOES: Defers annotation parsing. | HOW: PEP 563 compiler directive. | NEXT: Import Django `AppConfig`.

from django.apps import AppConfig  # WHY: Standard Django AppConfig registers app metadata cleanly. | DOES: Imports `AppConfig` base class. | HOW: Loaded from `django.apps`. | NEXT: Subclass `AppConfig` for `apps.core`.


class CoreConfig(AppConfig):  # WHY: Declares explicit app name and default PK field type for `apps.core`. | DOES: Configures `apps.core` Django application. | HOW: Discovered via `INSTALLED_APPS = [..., "apps.core", ...]`. | NEXT: Set `default_auto_field` and `name`.
    default_auto_field = "django.db.models.BigAutoField"  # WHY: Uses 64-bit integer PKs by default. | DOES: Sets `default_auto_field`. | HOW: String class path. | NEXT: Match `INSTALLED_APPS` dotted path.
    name = "apps.core"  # WHY: Must match dotted path `"apps.core"` in `settings.INSTALLED_APPS`. | DOES: Binds app config to `"apps.core"`. | HOW: String attribute. | NEXT: Implement DRF RBAC permission classes in `apps/core/permissions.py`.
