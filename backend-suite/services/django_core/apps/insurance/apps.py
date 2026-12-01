from __future__ import annotations  # WHY: Keep annotations lazy across Django app config. | DOES: Defers type hint parsing. | HOW: PEP 563 directive. | NEXT: Import `AppConfig`.

from django.apps import AppConfig  # WHY: Registers `apps.insurance` cleanly in Django's app registry. | DOES: Imports `AppConfig`. | HOW: Django framework import. | NEXT: Define `InsuranceConfig`.


class InsuranceConfig(AppConfig):  # WHY: Configures `apps.insurance` metadata explicitly. | DOES: Binds app name `"apps.insurance"` and 64-bit PK default. | HOW: Subclasses `AppConfig`. | NEXT: Set `default_auto_field` and `name`.
    default_auto_field = "django.db.models.BigAutoField"  # WHY: Uses 64-bit PKs by default. | DOES: Sets `default_auto_field`. | HOW: String class path. | NEXT: Set `name = "apps.insurance"`.
    name = "apps.insurance"  # WHY: Matches `"apps.insurance"` in `settings.INSTALLED_APPS`. | DOES: Registers dotted app path. | HOW: Class attribute. | NEXT: Create `apps/insurance/serializers.py`.
